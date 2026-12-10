from datetime import timedelta,datetime,time
from decimal import Decimal
import pytest
from sqlalchemy import select,func
from test_n5_natural_booking import hotel
from test_integration_v6 import add_room
from test_n5_online_payment import setup, complete_vnpay
from hotel.controllers.desktop_controller import DesktopController
from hotel.models.entities import Booking, BookingDeposit, BookingPaymentRequest, BookingFee, Room, RoomType, SystemSetting, Invoice, BookingCancellation
from hotel.models.common import hotel_today,utc_now
from hotel.services import business, finance


def test_multi_room_chat(hotel):
    c,f=hotel; rid=add_room(f);c.login('customer','StrongTest123')
    start=hotel_today()+timedelta(days=3)
    r=c.chat_send(f'Tôi muốn đặt 2 phòng cho 4 người ngày {start.isoformat()} ở 1 đêm')
    assert '201' in r['reply'] and '202' in r['reply'],r
    r=c.chat_send('Chọn phòng 201 và 202',r['session_id'])
    assert r['confirmation'],r
    assert r['confirmation']['booking']['room_number']=='201, 202'
    r=c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{})
    assert r['booking_code'],r
    with f() as db:
        b=db.scalar(select(Booking));assert business.assigned_room_ids(b)==[1,rid]
        assert business.room_charge(b)==1200000


def test_paid_reschedule_keeps_original_receipt(hotel):
    c,f,staff,code=setup(hotel,False);item=c.booking_payment_status(code); bid=item['booking_id']
    complete_vnpay(c,code,txn_no='PAID8')
    start=hotel_today()+timedelta(days=3);end=start+timedelta(days=2)
    staff.reschedule(bid,str(start),str(end))
    item=c.booking_payment_status(code)
    assert Decimal(item['amount'])==600000 and Decimal(item['current_total'])==1200000 and Decimal(item['balance_due'])==600000,item
    with f() as db: assert db.scalar(select(func.count(BookingDeposit.id)))==1
    staff.set_booking_status(bid,'checked_in');inv=staff.make_invoice(bid)
    with f() as db: assert business.invoice_due(db.get(Invoice,inv))==600000


def test_late_receipt_without_revival(hotel):
    c,f,staff,code=setup(hotel,False);bid=c.booking_payment_status(code)['booking_id']
    with f() as db:
        b=db.get(Booking,bid);b.created_at=utc_now()-timedelta(minutes=16);db.commit()
    item=complete_vnpay(c,code,txn_no='LATE8')
    assert item['state']=='late_received'
    with f() as db:
        b=db.get(Booking,bid);assert b.status=='cancelled';assert finance.booking_net_paid(b)==600000
    assert staff.suggest_refund(bid)['suggested_amount']==0
    with pytest.raises(ValueError):
        staff.record_refund(bid,600000,'bank_transfer','Đã chuyển hoàn',send_email=False)


def test_transfer_adjusts_remaining_nights(hotel):
    c,f=hotel;c.login('staff','StrongTest123');start=hotel_today();end=start+timedelta(days=2)
    with f() as db:
        rt=RoomType(name='Suite',capacity=4,nightly_price=Decimal('900000'));db.add(rt);db.flush();r=Room(number='303',floor=3,room_type_id=rt.id);db.add(r);db.flush();rid=r.id;db.commit()
    code=c.book(dict(room_id=1,guests=1,name='Test Guest',phone='0912345670',checkin=str(start),checkout=str(end)))
    bid=next(x['id'] for x in c.table('bookings') if x['code']==code);c.set_booking_status(bid,'checked_in')
    assert c.transfer_preview(bid,rid)['delta']==600000
    c.transfer_room(bid,rid);assert c.booking_balance(bid)['total']==1800000
    assert len(c.stay_history(bid))==2


def test_fees_and_cancel_snapshot(hotel,monkeypatch):
    c,f=hotel;c.login('staff','StrongTest123');start=hotel_today();end=start+timedelta(days=1)
    with f() as db:
        db.add_all([SystemSetting(key='early_checkin_fee',value='50000'),SystemSetting(key='late_checkout_fee',value='100000')]);db.commit()
    code=c.book(dict(room_id=1,guests=1,name='Test Guest',phone='0912345670',checkin=str(start),checkout=str(end)))
    bid=next(x['id'] for x in c.table('bookings') if x['code']==code)
    monkeypatch.setattr(business,'local_now',lambda:datetime.combine(start,time(10)))
    c.set_booking_status(bid,'checked_in',enforce_schedule=True,allow_early=True)
    monkeypatch.setattr(business,'local_now',lambda:datetime.combine(end,time(13)))
    inv=c.make_invoice(bid)
    with f() as db:
        assert db.get(Invoice,inv).total_amount==750000
        assert db.scalar(select(func.count(BookingFee.id)))==2
    assert c.make_invoice(bid)==inv
    with f() as db:assert db.scalar(select(func.count(BookingFee.id)))==2


def test_cancellation_policy_snapshot(hotel):
    c,f=hotel;c.login('staff','StrongTest123');start=hotel_today()+timedelta(days=4)
    code=c.book(dict(room_id=1,guests=1,name='Test Guest',phone='0912345670',checkin=str(start),checkout=str(start+timedelta(days=1))))
    bid=next(x['id'] for x in c.table('bookings') if x['code']==code)
    c.record_deposit(bid,300000,'cash',send_email=False);c.set_booking_status(bid,'cancelled')
    with f() as db:
        snap=db.get(BookingCancellation,bid);assert snap.refundable==0
        db.add(SystemSetting(key='cancel_full_days',value='30'));db.commit()
    assert c.suggest_refund(bid)['suggested_amount']==0
    assert c.suggest_refund(bid)['refundable_limit']==0
    with pytest.raises(ValueError):
        c.record_refund(bid,100000,'cash','Không hoàn tiền',send_email=False)


def test_early_checkout_no_refund_and_no_shorten(hotel):
    c,f=hotel;c.login('staff','StrongTest123');start=hotel_today();end=start+timedelta(days=3)
    code=c.book(dict(room_id=1,guests=1,name='Early Guest',phone='0912345671',checkin=str(start),checkout=str(end)))
    bid=next(x['id'] for x in c.table('bookings') if x['code']==code)
    c.record_deposit(bid,1800000,'bank_transfer',send_email=False)
    c.set_booking_status(bid,'checked_in')
    with pytest.raises(ValueError, match='rút ngắn'):
        c.reschedule_preview(bid,str(start),str(start+timedelta(days=1)))
    with pytest.raises(ValueError, match='rút ngắn'):
        c.reschedule(bid,str(start),str(start+timedelta(days=1)))
    inv_id=c.make_invoice(bid)
    with f() as db:
        assert db.get(Invoice,inv_id).total_amount==1800000
    c.set_booking_status(bid,'checked_out',enforce_schedule=True,allow_early=True)
    with f() as db:
        assert db.get(Booking,bid).status=='checked_out'
    assert any(r['id']==1 for r in c.available(str(start+timedelta(days=1)),str(start+timedelta(days=2)),1))
