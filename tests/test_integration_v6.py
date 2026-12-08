"""Integration regressions for merged multi-room/payment/occupancy workflows."""
from datetime import date, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from test_n5_natural_booking import hotel
from test_n5_online_payment import enable_vnpay, complete_vnpay
from hotel.controllers.desktop_controller import DesktopController
from hotel.models.entities import Booking, Room, RoomType, SystemSetting
from hotel.services import business, booking_payment
from hotel.services.admin_reports import execute_report
from hotel.services.frontdesk import snapshot
from hotel.models.common import hotel_today


def add_room(f):
    with f() as db:
        rt=db.scalar(select(RoomType))
        room=Room(number='202',floor=2,room_type_id=rt.id)
        db.add(room);db.flush(); rid=room.id;db.commit()
        return rid


def test_multi_room_online_full_cycle(hotel,monkeypatch):
    enable_vnpay(monkeypatch)
    c,f=hotel; rid=add_room(f); c.login('customer','StrongTest123')
    day=date.today()+timedelta(days=3)
    code=c.book(dict(room_ids=[1,rid],guests=2,name='',phone='',checkin=str(day),checkout=str(day+timedelta(days=1))),online_payment=True)
    item=c.booking_payment_status(code)
    assert Decimal(item['amount'])==1200000 and '201' in item['room'] and '202' in item['room']
    staff=DesktopController(f);staff.login('staff','StrongTest123')
    complete_vnpay(c,code,txn_no='MULTI-V6')
    staff.set_booking_status(item['booking_id'],'checked_in')
    with f() as db:
        b=db.get(Booking,item['booking_id'])
        assert len(b.room_assignments)==2 and sum(a.guests for a in b.room_assignments)==2
        assert business.occupied_room_ids(db)=={1,rid}
        assert snapshot(db)['occupied']==2
        reply,chart=execute_report(db,'occupancy',{'date_from':str(hotel_today()),'date_to':str(hotel_today())})
        assert '100.0%' in reply
    invoice=staff.make_invoice(item['booking_id'])
    from hotel.models.entities import Invoice
    with f() as db: assert business.invoice_due(db.get(Invoice,invoice))==0
    staff.set_booking_status(item['booking_id'],'checked_out')
    with f() as db: assert not business.occupied_room_ids(db)


def test_checkin_blocks_occupied_room_even_after_planned_departure(hotel):
    c,f=hotel;c.login('staff','StrongTest123');start=date.today()+timedelta(days=1)
    data=dict(room_id=1,guests=1,name='Test Guest',phone='0912345670',email='',checkin=str(start),checkout=str(start+timedelta(days=1)))
    first=c.book(data);second=c.book(dict(data,checkin=str(start+timedelta(days=1)),checkout=str(start+timedelta(days=2))))
    rows={r['code']:r for r in c.table('bookings')}
    c.set_booking_status(rows[first]['id'],'checked_in')
    with pytest.raises(ValueError,match='chưa trả'):
        c.set_booking_status(rows[second]['id'],'checked_in')
    assert next(r for r in c.table('bookings') if r['code']==second)['status']=='confirmed'


def test_reschedule_unpaid_updates_payment_amount(hotel,monkeypatch):
    enable_vnpay(monkeypatch)
    c,f=hotel;c.login('customer','StrongTest123');start=date.today()+timedelta(days=3)
    code=c.book(dict(room_id=1,guests=1,name='',phone='',checkin=str(start),checkout=str(start+timedelta(days=1))),online_payment=True)
    item=c.booking_payment_status(code);staff=DesktopController(f);staff.login('staff','StrongTest123')
    staff.reschedule(item['booking_id'],str(start),str(start+timedelta(days=2)))
    assert Decimal(c.booking_payment_status(code)['amount'])==1200000
    complete_vnpay(c,code,txn_no='RESCHED-V6')
    staff.reschedule(item['booking_id'],str(start),str(start+timedelta(days=3)))
    after=c.booking_payment_status(code)
    assert Decimal(after['amount'])==1200000 and Decimal(after['current_total'])==1800000 and Decimal(after['balance_due'])==600000


def test_exact_daily_rates_and_excel(hotel,tmp_path):
    from hotel.models.rooms import RoomRate
    from openpyxl import load_workbook
    from hotel.models.entities import User
    from hotel.services.security import hash_password
    c,f=hotel;start=date.today()+timedelta(days=3);end=start+timedelta(days=3)
    with f() as db:
        db.add(RoomRate(room_type_id=1,start_date=start,end_date=start,nightly_price=Decimal('600001'),rate_kind='holiday'))
        db.add(User(username='admin6',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    c.login('customer','StrongTest123');quote=c.quote_rooms([1],str(start),str(end),1)
    assert quote['total']==1800001
    code=c.book(dict(room_id=1,guests=1,name='',phone='',checkin=str(start),checkout=str(end),nightly_price=str(quote['average'])),online_payment=True)
    assert Decimal(c.booking_payment_status(code)['amount'])==1800001
    with f() as db:
        b=db.scalar(select(Booking).where(Booking.code==code));assert len(b.nightly_charges)==3 and business.room_charge(b)==1800001
    admin=DesktopController(f);admin.login('admin6','StrongTest123');path=tmp_path/'report.xlsx'
    admin.export_financial_excel(str(start),str(end),path)
    wb=load_workbook(path);assert wb.sheetnames==['Tổng quan','Giao dịch','Phương thức','Thực thu theo ngày'];assert wb['Tổng quan']['B7'].data_type=='n'
