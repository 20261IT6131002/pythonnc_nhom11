"""V17 policy regressions: isolated SQLite only."""
import os
os.environ["GRANDSTAY_TEST_MODE"]="1"
os.environ["DATABASE_URL"]="sqlite:///:memory:"
import pytest
from sqlalchemy import select, func
from hotel.models.entities import Booking, CustomerLinkRequest, Promotion, User
from hotel.models.common import hotel_today
from hotel.services.security import hash_password
from hotel.views.admin.notifications import filter_notices
from test_payment_policy_reconciled import hotel, values
from datetime import timedelta

def admin_login(c,f):
    with f.begin() as db:
        db.add(User(username='administrator',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')))
    c.login('administrator','StrongTest123')

def test_new_admin_blocked(hotel):
    c,f=hotel;admin_login(c,f)
    with pytest.raises(ValueError,match='Admin cố định'):
        c.add_user(dict(username='admin2',name='Admin 2',email='admin2@example.com',phone='0901234567',position='Admin',role='admin'))
    with f() as db: assert db.scalar(select(func.count(User.id)).where(User.role=='admin'))==1

def test_no_new_promotion(hotel):
    c,f=hotel;admin_login(c,f)
    with f.begin() as db:
        db.add(Promotion(code='SAVE20',name='20%',discount_type='percent',value=20,minimum_amount=0,starts_on=hotel_today(),ends_on=hotel_today()+timedelta(days=10),usage_limit=10,active=True))
    assert all(not hasattr(c, name) for name in ('promotions','save_promotion','apply_promotion'))
    c.login('staff','StrongTest123')
    v=values();v['promotion_code']='SAVE20'
    with pytest.raises(ValueError,match='khuyến mãi'): c.book(v)
    with f() as db:
        assert db.scalar(select(func.count(Booking.id)))==0
        assert db.scalar(select(func.count(Promotion.id)))==1
    code=c.book(values());bid=c.lookup(code,'0912345678')['id']
    assert c.suggested_deposit(bid)==1200000

def test_no_new_history_link(hotel):
    c,f=hotel;c.login('customer','StrongTest123')
    with pytest.raises(ValueError,match='không tiếp nhận'):c.request_customer_link('BK-TEST','0912345678')
    with f() as db:assert db.scalar(select(func.count(CustomerLinkRequest.id)))==0

def test_notice_filter():
    rows=[{'id':1,'read':False},{'id':2,'read':True}]
    assert filter_notices(rows,'all')==rows
    assert filter_notices(rows,'unread')==rows[:1]
    assert filter_notices(rows,'read')==rows[1:]

def test_admin_ui(hotel,monkeypatch):
    import tkinter as tk
    from tkinter import ttk
    from hotel.views.staff import StaffView
    c,f=hotel;admin_login(c,f)
    from hotel.models.entities import Notification
    with f.begin() as db:
        db.add(Notification(event_key='v17-test',audience='staff',title='Đơn mới',body='Thông báo kiểm thử',code='BK-01'))
    class App:
        show_guest=show_login=account_menu=change_password=lambda self:None
    try: root=tk.Tk()
    except tk.TclError:pytest.skip('No display')
    def walk(w):return [w]+[x for child in w.winfo_children() for x in walk(child)]
    try:
        root.geometry('1080x650');v=StaffView(root,c,App());v.pack(fill='both',expand=True);root.update()
        assert 'links' not in v.tabs and 'promotions' not in v.tabs and 'notifications' in v.tabs
        assert not any(isinstance(x,ttk.Button) and x.cget('text')=='Tài khoản của tôi' for x in walk(v))
        assert v._notice_button.cget('text')=='Thông báo (1)'
        v._on_nav('settings');root.update()
        assert not any(isinstance(x,ttk.Label) and x.cget('text')=='Số tài khoản nhận tiền' for x in walk(v))
        v._on_nav('notifications');root.update()
        next(x for x in walk(v.body) if isinstance(x,ttk.Button) and x.cget('text')=='Đánh dấu tất cả đã đọc').invoke();root.update()
        assert c.notifications()[0]['read'] is True
        assert v._notice_button.cget('text')=='Thông báo'
        v._on_nav('users');root.update()
        assert v.current_tab=='users'
    finally:root.destroy()
