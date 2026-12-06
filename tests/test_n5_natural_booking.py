"""N5 regression tests: actual ORM writes on isolated SQLite, no network."""
import os
os.environ['GRANDSTAY_TEST_MODE'] = '1'
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
from datetime import date, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from hotel.controllers.desktop_controller import DesktopController
from hotel.models.database import Base
from hotel.models.entities import Booking, Customer, Room, RoomType, User
from hotel.models.chat import ChatSession, ChatToolCall, ChatMessage
from hotel.services.chatbot_engine import booking_fields
from hotel.services.security import hash_password
from hotel.services.gemini_client import GeminiError

@pytest.mark.parametrize('message,start,end,guests', [
 ('tôi muốn đặt phòng cho 3 người, 2 ngày 1 đêm, vào ngày 8 tháng 12','2026-12-08','2026-12-09',3),
 ('từ ngày 8 đến ngày 10 tháng 12 cho ba người','2026-12-08','2026-12-10',3),
 ('8-10/12, hai khách','2026-12-08','2026-12-10',2),
 ('8/12 3 ngày 2 đêm 2 khách','2026-12-08','2026-12-10',2),
 ('ngày mai ở 2 đêm, 3 người','2026-12-07','2026-12-09',3),
 ('ngày kia ở một đêm, hai người','2026-12-08','2026-12-09',2),
 ('30/12 đến 2/1, 2 người','2026-12-30','2027-01-02',2),
 ('ngày 8 tháng 12 năm 2027 ở 1 đêm, 3 khách','2027-12-08','2027-12-09',3),
 ('2026-12-08 đến 09/12/2026, 2 khách','2026-12-08','2026-12-09',2),
])
def test_natural_dates(message,start,end,guests):
    s=booking_fields(message,today=date(2026,12,6))
    assert (s['checkin'],s['checkout'],s['guests']) == (start,end,guests)

def test_keep_context_and_edit():
    today=date(2026,12,6)
    s=booking_fields('3 người, 2 ngày 1 đêm',today=today)
    s=booking_fields('ngày 8 tháng 12',s,today=today)
    s=booking_fields('ngày 8 tháng 12 đó',s,today=today)
    assert s['checkout']=='2026-12-09' and s['guests']==3
    s=booking_fields('đổi sang ngày 10 nhé',s,today=today)
    assert s['checkin']=='2026-12-10' and s['checkout']=='2026-12-11'
    s=booking_fields('ở thêm một đêm',s,today=today)
    assert s['checkout']=='2026-12-12'
    assert booking_fields('201',s,today=today)['room_number']=='201'

def test_invalid_and_contradictory_date():
    today=date(2026,12,6)
    assert booking_fields('31 tháng 2',today=today)['date_error']
    assert booking_fields('8/12 đến 10/12, 1 đêm',today=today)['date_error']

@pytest.fixture
def hotel(monkeypatch):
    def unavailable(*a,**kw): raise GeminiError('offline')
    monkeypatch.setattr('hotel.controllers.chat_controller.plan_message',unavailable)
    engine=create_engine('sqlite:///:memory:',connect_args={'check_same_thread':False},poolclass=StaticPool)
    factory=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
    Base.metadata.create_all(engine)
    with factory() as db:
        rt=RoomType(name='Deluxe',capacity=3,nightly_price=Decimal('600000'))
        db.add(rt); db.flush()
        db.add(Room(number='201',room_type_id=rt.id,floor=2))
        db.add_all([User(username='customer',full_name='Khách Kiểm Thử',role='customer',phone='0912345678',email='customer@example.com',password_hash=hash_password('StrongTest123')),
                    User(username='other',full_name='Khách Khác',role='customer',phone='0912345679',password_hash=hash_password('StrongTest123')),
                    User(username='staff',full_name='Lễ tân',role='receptionist',password_hash=hash_password('StrongTest123'))])
        db.commit()
    c=DesktopController(factory)
    yield c,factory
    engine.dispose()

def draft(c):
    d=date.today()+timedelta(days=3)
    r=c.chat_send(f'Tôi muốn đặt phòng cho 3 người, 2 ngày 1 đêm vào ngày {d.day} tháng {d.month}')
    assert '201' in r['reply'] and '600,000' in r['reply']
    r=c.chat_send('201',r['session_id'])
    assert r['confirmation']['booking']['checkout']==(d+timedelta(days=1)).isoformat()
    return r

def test_customer_form_and_database_lookup(hotel):
    c,f=hotel; c.login('customer','StrongTest123'); r=draft(c)
    sid,t=r['session_id'],r['confirmation']['token']
    with f() as db: assert db.scalar(select(func.count(Booking.id)))==0
    with pytest.raises(ValueError,match='form'): c.chat_confirm(sid,t)
    result=c.chat_confirm(sid,t,None,{'notes':'Yêu cầu yên tĩnh','name':'fake','room_id':999,'guests':99})
    code=result['booking_code']; assert code in result['reply']
    assert c.lookup(code,'0912345678')['room']=='201'
    with f() as db:
        b=db.scalar(select(Booking)); assert b.guests==3 and b.nightly_price==Decimal('600000') and b.customer.full_name=='Khách Kiểm Thử'
        assert b.status=='pending' and 'Yêu cầu yên tĩnh' in b.notes
        assert db.scalar(select(ChatToolCall).where(ChatToolCall.idempotency_key==t)).status=='completed'
        assert any(code in m.content for m in db.scalars(select(ChatMessage)).all())
    assert c.chat_confirm(sid,t,None,{})['booking_code']==code
    with f() as db: assert db.scalar(select(func.count(Booking.id)))==1
    assert code in c.chat_send('Đặt phòng của tôi',sid)['reply']

def test_guest_login_handoff_and_permission(hotel):
    c,f=hotel; d=date.today()+timedelta(days=2)
    r=c.chat_send(f'đặt phòng 201 cho 3 người ngày {d.day} tháng {d.month} 1 đêm')
    assert r['login_required'] and not r['confirmation']
    c.login('customer','StrongTest123'); r=c.chat_resume_booking(); assert r['confirmation']
    c.login('other','StrongTest123')
    with pytest.raises(PermissionError): c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{})
    with f() as db: assert db.scalar(select(func.count(Booking.id)))==0

def test_staff_form_and_cancel(hotel):
    c,f=hotel; c.login('staff','StrongTest123'); r=draft(c)
    t=r['confirmation']['token']; sid=r['session_id']
    c.chat_cancel(sid,t)
    with pytest.raises(ValueError): c.chat_confirm(sid,t,None,{'name':'Khách A','phone':'0912345670'})
    r=draft(c)
    result=c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{'name':'Khách A','phone':'0912345670'})
    assert c.lookup(result['booking_code'],'0912345670')['status']=='confirmed'

def test_unavailable_after_quote(hotel):
    c,f=hotel; c.login('customer','StrongTest123'); r=draft(c)
    quote=r['confirmation']['booking']; staff=DesktopController(f); staff.login('staff','StrongTest123')
    staff.book({'room_id':1,'name':'Khách A','phone':'0912345670','checkin':quote['checkin'],'checkout':quote['checkout'],'guests':2})
    result=c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{})
    assert not result['booking_code'] and 'trùng' in result['reply']
    with f() as db: assert db.scalar(select(func.count(Booking.id)))==1

def test_tkinter_form_and_code_buttons(hotel):
    """Click the real Tk form and wait for the actual controller/database write."""
    import tkinter as tk
    import time
    from hotel.views.components.chat_panel import ChatPanel
    try:
        root=tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    c,f=hotel; c.login('customer','StrongTest123'); r=draft(c)
    root.geometry('650x730')
    lookup_calls=[]
    panel=ChatPanel(root,c,role='customer',lookup_callback=lookup_calls.append)
    panel.pack(fill='both',expand=True)
    panel.session_id=r['session_id']; panel.pending=r['confirmation']; panel._show_confirmation()
    root.update()
    def descendants(w):
        for child in w.winfo_children():
            yield child
            yield from descendants(child)
    def click_save():
        buttons=[w for w in descendants(root) if isinstance(w,tk.Button) and w.cget('text')=='Xác nhận và đặt phòng']
        if buttons:
            buttons[0].invoke()
        else:
            root.after(50,click_save)
    try:
        root.after(100,click_save)
        panel.confirm()
        limit=time.monotonic()+5
        while panel._busy and time.monotonic()<limit:
            root.update(); time.sleep(0.03)
        assert panel.booking_code and panel.booking_code in panel.output.get('1.0','end')
        panel._copy_booking_code(); assert root.clipboard_get()==panel.booking_code
        panel._lookup_booking(); assert lookup_calls==[panel.booking_code]
        assert c.lookup(panel.booking_code,'0912345678')['room']=='201'
    finally:
        root.destroy()
