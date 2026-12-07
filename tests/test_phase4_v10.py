import os
os.environ['GRANDSTAY_TEST_MODE']='1';os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import timedelta
from sqlalchemy import select, func
import pytest
from hotel.models.common import utc_now, hotel_today
from hotel.models.entities import Booking, Notification, EmailQueue, User
from hotel.services.notifications import deliver_one, due_reminders, enqueue
from hotel.controllers.desktop_controller import DesktopController
from hotel.services.security import hash_password
from test_n5_natural_booking import hotel
from test_n5_online_payment import setup


def test_notice_scope_and_payment_transaction(hotel):
    c,f,staff,code=setup(hotel,False)
    assert any(n['code']==code for n in c.notifications())
    own=c.notifications()[0]; c.mark_notification(own['id']); assert own['id'] not in [n['id'] for n in c.notifications(True)]
    other=DesktopController(f);other.login('other','StrongTest123');assert not other.notifications()
    with pytest.raises(PermissionError):other.mark_notification(own['id'])
    with pytest.raises(PermissionError):other.email_queue()
    c.submit_booking_payment(code,'cash')
    assert any(n['title']=='Thanh toán chờ đối soát' for n in staff.notifications())
    item=c.booking_payment_status(code)
    staff.review_booking_payment(item['booking_id'],True,600000,'V10-TEST',send_email=False)
    assert any(n['title']=='Xác nhận đặt phòng' for n in c.notifications())
    with f() as db:
        b=db.get(Booking,item['booking_id']); b.checkout_date+=timedelta(days=1); db.flush()
        before=db.scalar(select(func.count(Notification.id)));db.rollback()
        assert db.scalar(select(func.count(Notification.id)))<before
    assert not any(n['title']=='Thay đổi lịch lưu trú' for n in c.notifications())


def test_retry_lease_and_admin_scope(hotel):
    c,f=hotel
    with f() as db:enqueue(db,'test@example.com','Test','Body',b'PDF','test.pdf')
    now=utc_now()+timedelta(seconds=2)
    def fail(*a):raise RuntimeError('secret should not persist')
    for i in range(5):
        assert deliver_one(f,now,fail)
        with f() as db:
            r=db.scalar(select(EmailQueue)); assert r.attempts==i+1 and r.last_error=='RuntimeError'; now=r.next_attempt+timedelta(seconds=1)
    assert not deliver_one(f,now,fail)
    c.login('staff','StrongTest123')
    with pytest.raises(PermissionError):c.retry_email(1)
    with f() as db:db.add(User(username='admin10',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    c.login('admin10','StrongTest123'); assert c.email_queue()[0]['status']=='failed'; c.retry_email(1)
    sent=[];assert deliver_one(f,utc_now()+timedelta(seconds=1),lambda *args:sent.append(args)); assert sent[0][3]==b'PDF'
    assert c.email_queue()[0]['status']=='sent'
    with f() as db:assert db.get(EmailQueue,1).attachment is None


def test_reminder_idempotence(hotel):
    c,f,staff,code=setup(hotel,False)
    c.submit_booking_payment(code,'cash');bid=c.booking_payment_status(code)['booking_id'];staff.review_booking_payment(bid,True,600000,'REMINDER',send_email=False)
    with f() as db:day=db.get(Booking,bid).checkin_date
    due_reminders(f,day-timedelta(days=1));due_reminders(f,day-timedelta(days=1))
    assert sum(n['title']=='Nhắc lịch nhận phòng' for n in c.notifications())==1
    with f() as db:assert len(db.scalars(select(EmailQueue).where(EmailQueue.event_key.like('remind:%'))).all())==1


def test_role_chat_and_report_consistency(hotel):
    c,f,staff,code=setup(hotel,False)
    r=c.chat_send(f'Kiểm tra đơn {code}');assert code in r['reply'] and '600,000' in r['reply'] and r['confirmation'] is None
    r=c.chat_send('còn thiếu bao nhiêu tiền?',r['session_id']);assert code in r['reply'] and '600,000' in r['reply']
    other=DesktopController(f);other.login('other','StrongTest123');assert code not in other.chat_send(f'Kiểm tra đơn {code}')['reply']
    r=staff.chat_send('tìm đơn theo số điện thoại 0912345678');assert code in r['reply']
    c.submit_booking_payment(code,'cash');staff.review_booking_payment(c.booking_payment_status(code)['booking_id'],True,600000,'STATS',send_email=False)
    with f() as db:db.add(User(username='admin10',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    staff.login('admin10','StrongTest123')
    r=staff.chat_send('thực thu theo phương thức thanh toán hôm nay');assert sum(r['chart']['values'])==600000
    d=str(hotel_today());assert staff.comprehensive_financial_report(d,d)['chart_data']['net']==sum(r['chart']['values'])
    r=staff.chat_send('tỷ lệ hủy đơn hôm nay');assert r['chart']['values']==[0,1]


def test_notification_ui(hotel):
    import tkinter as tk
    from hotel.views.components.notifications import open_center
    c,f,staff,code=setup(hotel,False)
    with f() as db:db.add(User(username='admin10',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    staff.login('admin10','StrongTest123')
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('No display')
    try:
        dlg=open_center(root,staff);root.update();assert dlg.winfo_exists()
        from tkinter import ttk
        nb=next(w for w in dlg.winfo_children() if isinstance(w,ttk.Notebook));assert len(nb.tabs())==2
        dlg.destroy();dlg=open_center(root,c);root.update();nb=next(w for w in dlg.winfo_children() if isinstance(w,ttk.Notebook));assert len(nb.tabs())==1
    finally:root.destroy()


def test_excel_daily_and_skipped_reminder(hotel,tmp_path):
    from openpyxl import load_workbook
    c,f,staff,code=setup(hotel,False)
    c.submit_booking_payment(code,'cash');bid=c.booking_payment_status(code)['booking_id'];staff.review_booking_payment(bid,True,600000,'EXCEL10',send_email=False)
    with f() as db:day=db.get(Booking,bid).checkin_date
    due_reminders(f,day-timedelta(days=1));staff.set_booking_status(bid,'cancelled')
    while deliver_one(f,utc_now()+timedelta(seconds=1),lambda *args:None):pass
    with f() as db:assert db.scalar(select(EmailQueue).where(EmailQueue.event_key.like('remind:%'))).status=='skipped'
    with f() as db:db.add(User(username='admin10',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    staff.login('admin10','StrongTest123');d=str(hotel_today());file=tmp_path/'daily.xlsx';staff.export_financial_excel(d,d,file)
    wb=load_workbook(file,data_only=True);assert wb['Thực thu theo ngày']['B2'].value==600000;wb.close()
