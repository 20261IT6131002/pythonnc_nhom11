import os
os.environ["GRANDSTAY_TEST_MODE"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
from datetime import timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from hotel.models.common import hotel_today
from hotel.models.entities import Booking, BookingDeposit, BookingPaymentRequest, Invoice, Refund, Room, User
from hotel.services import business, finance
from hotel.controllers.desktop_controller import DesktopController
from test_n5_natural_booking import hotel
from test_n5_online_payment import enable_vnpay, build_vnpay_return

def values(room=1):
    d=hotel_today()+timedelta(days=1)
    return dict(room_id=room, checkin=str(d), checkout=str(d+timedelta(days=2)), guests=2, name='Khach Test', phone='0912345678', email='')

def test_counter_full_payment_checkout(hotel):
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());row=c.lookup(code,'0912345678');bid=row['id']
    assert row['status']=='pending' and c.suggested_deposit(bid)==1200000
    with pytest.raises(ValueError,match='100%'):c.set_booking_status(bid,'confirmed')
    with pytest.raises(ValueError):c.record_deposit(bid,360000,'cash',send_email=False)
    with pytest.raises(ValueError):c.record_deposit(bid,1200001,'cash',send_email=False)
    c.record_deposit(bid,1200000,'cash',send_email=False)
    assert c.lookup(code,'0912345678')['status']=='confirmed'
    with pytest.raises(ValueError):c.record_deposit(bid,1200000,'cash',send_email=False)
    c.set_booking_status(bid,'checked_in');c.prepare_early_checkout(bid)
    inv=c.make_invoice(bid)
    with f() as db:
        assert business.invoice_due(db.get(Invoice,inv))==0
        assert db.get(Invoice,inv).total_amount==1200000
    c.set_booking_status(bid,'checked_out')

def test_legacy_confirmed_partial_cannot_checkin(hotel):
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());bid=c.lookup(code,'0912345678')['id']
    with f() as db:
        b=db.get(Booking,bid);b.status='confirmed';db.add(BookingDeposit(booking_id=bid,amount=300000,method='cash',recorded_by=c.user['id'],status='paid'));db.commit()
    with pytest.raises(ValueError,match='100%'):c.set_booking_status(bid,'checked_in')
    assert c.suggested_deposit(bid)==900000
    c.record_deposit(bid,900000,'cash',send_email=False);c.set_booking_status(bid,'checked_in')

def test_customer_online_even_without_flag(hotel,monkeypatch):
    enable_vnpay(monkeypatch);c,f=hotel;c.login('customer','StrongTest123');code=c.book(values());s=c.booking_payment_status(code);bid=s['booking_id']
    staff=DesktopController(f);staff.login('staff','StrongTest123')
    assert s['state']=='awaiting' and Decimal(s['amount'])==1200000
    with pytest.raises(ValueError):staff.record_deposit(bid,1200000,'cash',send_email=False)
    prep=c.start_vnpay_payment(code,'http://127.0.0.1:8765/vnpay_return');assert 'vnp_BankCode=VNBANK' in prep['url']
    with pytest.raises(ValueError):c.complete_vnpay_payment(code,build_vnpay_return(code,1000,txn_ref=prep['txn_ref']),send_email=False)
    params=build_vnpay_return(code,1200000,txn_ref=prep['txn_ref']);assert c.complete_vnpay_payment(code,params,send_email=False)['state']=='verified'
    c.complete_vnpay_payment(code,params,send_email=False)
    with f() as db:assert len(db.scalars(select(BookingDeposit)).all())==1
    staff.set_booking_status(bid,'checked_in')

def test_no_refund_and_release_room(hotel):
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());bid=c.lookup(code,'0912345678')['id'];c.record_deposit(bid,1200000,'cash',send_email=False)
    c.set_booking_status(bid,'cancelled')
    assert c.suggest_refund(bid)['suggested_amount']==0
    with pytest.raises(ValueError):c.record_refund(bid,1200000,'cash',send_email=False)
    with f() as db:
        b=db.get(Booking,bid);assert finance.booking_net_paid(b)==1200000
        assert finance.suggest_cancellation_refund(b)['refundable_limit']==0
        assert not db.scalars(select(Refund)).all()
    assert c.book(values()) != code

def test_bank_reference_required(hotel):
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());bid=c.lookup(code,'0912345678')['id']
    with pytest.raises(ValueError,match='mã giao dịch'):c.record_deposit(bid,1200000,'bank_transfer',send_email=False)
    c.record_deposit(bid,1200000,'bank_transfer','TX123',send_email=False)

def test_paid_price_cannot_decrease(hotel):
    c,f=hotel;c.login('staff','StrongTest123');v=values();code=c.book(v);bid=c.lookup(code,'0912345678')['id'];c.record_deposit(bid,1200000,'cash',send_email=False)
    with pytest.raises(ValueError,match='Không giảm'):c.reschedule(bid,v['checkin'],str(hotel_today()+timedelta(days=2)))

def test_late_received_no_refund_in_app(hotel,monkeypatch):
    from hotel.models.common import utc_now
    from hotel.services.security import hash_password
    enable_vnpay(monkeypatch);c,f=hotel;c.login('customer','StrongTest123');code=c.book(values());bid=c.booking_payment_status(code)['booking_id']
    with f() as db:
        db.add(User(username='admin2',full_name='Admin Test',role='admin',password_hash=hash_password('StrongTest123')))
        db.get(Booking,bid).created_at=utc_now()-timedelta(minutes=16);db.commit()
    assert c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_no='LATE-TEST'),send_email=False)['state']=='late_received'
    staff=DesktopController(f);staff.login('staff','StrongTest123')
    assert staff.suggest_refund(bid)['suggested_amount']==0
    with pytest.raises(ValueError):staff.record_refund(bid,1200000,'bank_transfer','late',send_email=False)
    admin=DesktopController(f);admin.login('admin2','StrongTest123')
    assert admin.suggest_refund(bid)['suggested_amount']==0
    with pytest.raises(ValueError):admin.record_refund(bid,1200000,'bank_transfer','Đã đối soát chuyển trả',send_email=False)
    assert c.booking_payment_status(code)['state']=='late_received'
    with f() as db: assert not db.scalars(select(Refund)).all()

def test_discount_at_counter(hotel):
    from hotel.models.entities import Promotion
    c,f=hotel;c.login('staff','StrongTest123')
    with f() as db:
        db.add(Promotion(code='SAVE20',name='20%',discount_type='percent',value=20,minimum_amount=0,starts_on=hotel_today(),ends_on=hotel_today()+timedelta(days=10),usage_limit=10,active=True));db.commit()
    v=values();v['promotion_code']='SAVE20'
    with pytest.raises(ValueError, match='khuyến mãi'): c.book(v)
    with f() as db: assert not db.scalars(select(Booking)).all()
    code=c.book(values());bid=c.lookup(code,'0912345678')['id'];assert c.suggested_deposit(bid)==1200000
    c.record_deposit(bid,1200000,'cash',send_email=False);c.set_booking_status(bid,'checked_in');inv=c.make_invoice(bid)
    with f() as db:assert business.invoice_due(db.get(Invoice,inv))==0


def test_checkout_only_services_and_fees(hotel):
    from hotel.models.entities import HotelService
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());bid=c.lookup(code,'0912345678')['id'];c.record_deposit(bid,1200000,'cash',send_email=False);c.set_booking_status(bid,'checked_in')
    with f() as db:
        service=HotelService(name='Minibar',price=75000,active=True);db.add(service);db.commit();sid=service.id
    with pytest.raises(ValueError):c.add_usage(bid,sid,2)
    oid=c.request_service(bid,sid,2)
    with pytest.raises(ValueError):c.set_service_order_status(oid,'completed')
    c.collect_service_payment(oid,150000,'cash');c.set_service_order_status(oid,'completed');inv=c.make_invoice(bid)
    with f() as db:assert business.invoice_due(db.get(Invoice,inv))==0
    c.set_booking_status(bid,'checked_out')

def test_paid_online_extension_requires_topup(hotel,monkeypatch):
    enable_vnpay(monkeypatch);c,f=hotel;c.login('customer','StrongTest123');v=values();code=c.book(v);bid=c.booking_payment_status(code)['booking_id']
    c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_no='TOPUP1'),send_email=False)
    staff=DesktopController(f);staff.login('staff','StrongTest123')
    staff.reschedule(bid,v['checkin'],str(hotel_today()+timedelta(days=4)))
    with pytest.raises(ValueError,match='100%'):staff.set_booking_status(bid,'checked_in')
    with pytest.raises(ValueError):staff.record_deposit(bid,600000,'cash',send_email=False)
    staff.record_deposit(bid,600000,'bank_transfer','TOPUP2',send_email=False);staff.set_booking_status(bid,'checked_in')

def test_no_show_nonrefundable(hotel,monkeypatch):
    from datetime import datetime,time
    c,f=hotel;c.login('staff','StrongTest123');v=values();code=c.book(v);bid=c.lookup(code,'0912345678')['id'];c.record_deposit(bid,1200000,'cash',send_email=False)
    monkeypatch.setattr(business,'local_now',lambda:datetime.combine(hotel_today()+timedelta(days=1),time(20)))
    c.set_booking_status(bid,'no_show');assert c.suggest_refund(bid)['suggested_amount']==0
