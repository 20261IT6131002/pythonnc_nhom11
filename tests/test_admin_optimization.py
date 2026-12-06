"""Admin regression tests against isolated test database, never live MySQL."""
import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import date, timedelta
from decimal import Decimal
import json
import pytest
from sqlalchemy import select
from hotel.models.entities import User, Booking, Room, RoomType
from hotel.models.chat import ChatSession
from hotel.services.security import hash_password
from hotel.services.admin_intents import admin_report_plan
from hotel.controllers.desktop_controller import DesktopController
from test_n5_natural_booking import hotel

@pytest.mark.parametrize('question,action', [
 ('Tỷ lệ phòng đang có khách hôm nay','occupancy'),('Doanh thu tháng này','revenue'),('Doanh thu 30 ngày gần đây','revenue'),('So sánh doanh thu tháng trước','revenue_compare'),('Dịch vụ có giá trị phát sinh cao nhất','top_services'),('Phòng nào được thuê nhiều nhất','popular_rooms'),('Khách nhận phòng hôm nay','arrivals'),('Khách trả phòng hôm nay','departures'),('Có bao nhiêu đơn chờ xác nhận','pending_bookings')])
def test_intents(question,action):
    assert admin_report_plan(question,date(2026,12,6))['action']==action

def test_date_ranges():
    today=date(2026,12,6)
    assert admin_report_plan('doanh thu 30 ngày gần đây',today)['args']['date_from']=='2026-11-07'
    assert admin_report_plan('doanh thu tháng này',today)['args']['date_from']=='2026-12-01'
    assert admin_report_plan('Tỷ lệ phòng đang có khách hôm qua',today)['action']=='reply'
    assert admin_report_plan('hủy đơn BK-00001',today) is None

def admin_controller(hotel):
    c,f=hotel
    with f() as db:
        db.add(User(username='manager',full_name='Quản lý',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    c.login('manager','StrongTest123')
    return c,f

def test_admin_report_with_stale_booking_context(hotel):
    c,f=admin_controller(hotel)
    r=c.chat_send('Tỷ lệ phòng đang có khách hôm nay')
    assert '0/1' in r['reply'] and not r['confirmation']
    with f() as db:
        session=db.scalar(select(ChatSession));session.context_json=json.dumps({'search_flow':{'checkin':str(date.today())},'staff_booking_flow':{'guests':2}});db.commit()
    r=c.chat_send('Tỷ lệ phòng đang có khách hôm nay',r['session_id'])
    assert '0/1' in r['reply'] and not r['confirmation']
    with f() as db:
        session=db.scalar(select(ChatSession));assert not json.loads(session.context_json).get('search_flow')
    r=c.chat_send('Doanh thu tháng này',r['session_id']);assert 'Thực thu thuần' in r['reply']
    assert c.admin_overview()['rooms']==1 and c.admin_overview()['occupied']==0 and c.admin_overview()['payment_queue']==0
    c.login('staff','StrongTest123')
    with pytest.raises(PermissionError):c.admin_overview()

def test_real_tk_admin_navigation(hotel):
    import tkinter as tk
    from hotel.views.staff import StaffView
    from hotel.views.components.sidebar import build_sidebar
    from hotel.views.pages import TAB_NAMES
    from types import SimpleNamespace
    c,f=admin_controller(hotel)
    try: root=tk.Tk()
    except tk.TclError: pytest.skip('No display')
    root.geometry('1380x860')
    app=SimpleNamespace(show_login=lambda:None,account_menu=lambda:None,show_guest=lambda:None)
    errors=[]
    import hotel.views.staff as staff
    old=staff.error;staff.error=lambda _,exc: errors.append(str(exc))
    try:
        view=StaffView(root,c,app);view.pack(fill='both',expand=True);root.update()
        assert set(view.nav_buttons)==set(TAB_NAMES)
        for key in ('bookings','dashboard','rooms','types','calendar','invoices','deposits','refunds','reports','chat','users','settings','links','logs','services','service_orders','promotions','customers','staying'):
            view._on_nav(key);root.update()
        assert not errors,errors
    finally:staff.error=old;root.destroy()
