import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import date,timedelta,datetime
from decimal import Decimal
import pytest
from sqlalchemy import select
from hotel.models.entities import Room,RoomType,User,Customer,Booking,BookingDeposit,Refund,Invoice,Payment,HotelService,ServiceUsage
from hotel.services.admin_intents import admin_report_plan
from hotel.services.security import hash_password
from test_n5_natural_booking import hotel

@pytest.mark.parametrize('q,expected',[
 ('hiện đang có bao nhiêu phòng','room_count'),('khách sạn có mấy phòng','room_count'),('còn bao nhiêu phòng','room_available'),('tỷ lệ phòng trống hôm nay','occupancy'),('dịch vụ được sử dụng nhiều nhất','top_services_quantity'),('dịch vụ có giá trị phát sinh cao nhất','top_services'),('tháng này có bao nhiêu đơn đặt phòng','booking_count'),('tổng tiền cọc tháng này','revenue'),('có bao nhiêu loại phòng','room_types_count'),('khách nhận phòng ngày mai','arrivals'),('thực thu 6 tháng gần đây','revenue_trend')])
def test_route(q,expected):assert admin_report_plan(q,date(2026,12,6))['action']==expected

def test_ranges():
    today=date(2026,12,6)
    assert admin_report_plan('doanh thu từ ngày 1 đến 5 tháng 12',today)['args']['date_from']=='2026-12-01'
    prev=admin_report_plan('doanh thu tháng này',today)
    assert admin_report_plan('còn tháng trước thì sao?',today,prev)['args']['date_to']=='2026-11-30'
    assert admin_report_plan('vẽ biểu đồ nhé',today,prev)==prev
    assert admin_report_plan('doanh thu 31/2/2026',today)['action']=='reply'

def seeded(hotel):
    c,f=hotel; today=date.today()
    with f() as db:
        rt=db.scalar(select(RoomType)); room=db.scalar(select(Room));
        db.add_all([Room(number='202',room_type_id=rt.id),Room(number='203',room_type_id=rt.id,active=False)])
        admin=User(username='manager',full_name='Quản lý',role='admin',password_hash=hash_password('StrongTest123'));cust=Customer(full_name='Test',phone='0987654321');db.add_all([admin,cust]);db.flush()
        b=Booking(code='BK-TEST2026',customer_id=cust.id,room_id=room.id,checkin_date=today-timedelta(days=1),checkout_date=today+timedelta(days=1),nightly_price=Decimal('600000'),status='checked_in');db.add(b);db.flush()
        inv=Invoice(booking_id=b.id,room_amount=1200000,services_amount=0,total_amount=1200000);dep=BookingDeposit(booking_id=b.id,amount=500000,status='refunded',recorded_by=admin.id);db.add_all([inv,dep]);db.flush()
        db.add_all([Payment(invoice_id=inv.id,amount=700000,method='cash',recorded_by=admin.id),Refund(booking_id=b.id,deposit_id=dep.id,amount=100000,recorded_by=admin.id)])
        a=HotelService(name='Giặt ủi',price=10000);z=HotelService(name='Spa',price=300000);db.add_all([a,z]);db.flush();db.add_all([ServiceUsage(booking_id=b.id,service_id=a.id,quantity=4,unit_price=10000),ServiceUsage(booking_id=b.id,service_id=z.id,quantity=1,unit_price=300000)]);db.commit()
    c.login('manager','StrongTest123');return c,f

def test_real_reports_and_history(hotel):
    c,f=seeded(hotel)
    r=c.chat_send('hiện đang có bao nhiêu phòng');sid=r['session_id'];assert '3 phòng' in r['reply'] and '2 phòng đang kinh doanh' in r['reply'];assert r['chart']['values']==[1,1,1]
    r=c.chat_send('tỷ lệ lấp đầy hôm nay',sid);assert '50.0%' in r['reply'] and r['chart']['values']==[1,1]
    r=c.chat_send('còn bao nhiêu phòng',sid);assert '1/2' in r['reply']
    r=c.chat_send('doanh thu hôm nay',sid);assert r['chart']['values']==[700000,500000,-100000,1100000]
    r=c.chat_send('dịch vụ nào có giá trị phát sinh cao nhất',sid);assert r['chart']['labels'][0]=='Spa'
    r=c.chat_send('dịch vụ nào được sử dụng nhiều nhất',sid);assert r['chart']['labels'][0]=='Giặt ủi'
    r=c.chat_send('vẽ biểu đồ nhé',sid);assert r['chart']['labels'][0]=='Giặt ủi'
    history=c.chat_history(sid);assert len([m for m in history if m.get('chart')])==7
    assert all('MySQL' not in m['content'] for m in history if m['sender']=='assistant')
    c.login('staff','StrongTest123')
    with pytest.raises(PermissionError):c.chat_history(sid)

def test_canvas(hotel):
    import tkinter as tk
    from hotel.views.components.chat_panel import ChatPanel
    from hotel.views.components.report_chart import ReportChart
    c,_=seeded(hotel)
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('No display')
    try:
        root.geometry('1000x800');panel=ChatPanel(root,c,role='admin');panel.pack(fill='both',expand=True);root.update()
        for question in ('doanh thu hôm nay','tỷ lệ lấp đầy hôm nay','thực thu 3 tháng gần đây'):
            result=c.chat_send(question);panel._append('bot',result['reply'],result['chart']);root.update()
        widgets=[w for w in panel.output.winfo_children() if isinstance(w,ReportChart)]
        assert len(widgets)==3 and all(w.find_all() for w in widgets)
        panel.new_chat();root.update();assert not panel.output.window_names()
    finally:root.destroy()
