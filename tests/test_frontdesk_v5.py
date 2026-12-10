import os
os.environ['GRANDSTAY_TEST_MODE']='1';os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from hotel.models.common import hotel_today
from hotel.models.entities import Booking,Room,RoomType,Customer,Invoice
from hotel.services.frontdesk import front_plan
from test_n5_natural_booking import hotel

@pytest.mark.parametrize('q,a',[('công việc hôm nay','desk_today'),('khách nhận phòng hôm nay','arrivals'),('khách trả phòng ngày mai','departures'),('khách đang lưu trú','desk_staying'),('thanh toán chờ đối soát','desk_payments'),('yêu cầu dịch vụ đang chờ','desk_services'),('hóa đơn chưa thanh toán','desk_due'),('hiện có bao nhiêu phòng','room_count'),('tỷ lệ lấp đầy','occupancy'),('còn bao nhiêu phòng','room_available')])
def test_intent(q,a):assert front_plan(q)['action']==a
@pytest.mark.parametrize('q',['tôi muốn đặt phòng cho 2 người ngày mai','tìm phòng trống cho 2 người ngày mai','hủy đơn BK-ABC123'])
def test_no_intercept(q):assert front_plan(q) is None

def seed(hotel):
    c,f=hotel;today=hotel_today()
    with f() as db:
        rt=db.scalar(select(RoomType));r=db.scalar(select(Room));r2=Room(number='202',room_type_id=rt.id);db.add(r2);cust=Customer(full_name='Nguyễn Văn A',phone='0987654321');db.add(cust);db.flush()
        db.add_all([Booking(code='BK-ARRIVAL',room_id=r.id,customer_id=cust.id,checkin_date=today,checkout_date=today+timedelta(days=1),nightly_price=Decimal(600000),status='confirmed'),Booking(code='BK-DEPART',room_id=r2.id,customer_id=cust.id,checkin_date=today-timedelta(days=2),checkout_date=today-timedelta(days=1),nightly_price=Decimal(600000),status='checked_in')]);db.commit()
    c.login('staff','StrongTest123');return c,f

def test_snapshot_and_chat(hotel):
    c,f=seed(hotel);s=c.frontdesk_overview();assert len(s['arrivals'])==1 and len(s['departures'])==1 and s['occupied']==1
    r=c.chat_send('công việc hôm nay');sid=r['session_id'];assert r['chart']['values']==[1,1,0,0,0]
    r=c.chat_send('khách trả phòng hôm nay',sid);assert 'BK-DEPART' in r['reply'] and 'quá hạn' in r['reply']
    r=c.chat_send('khách nhận phòng hôm nay',sid);assert 'BK-ARRIVAL' in r['reply']
    r=c.chat_send('kiểm tra ngày nhận phòng BK-ARRIVAL',sid);assert 'BK-ARRIVAL' in r['reply'] and r['confirmation'] is None
    r=c.chat_send('đã thanh toán chưa?',sid);assert 'BK-ARRIVAL' in r['reply'] and r['confirmation'] is None
    r=c.chat_send('doanh thu tháng này',sid);assert r['chart'] is None and 'quản trị' in r['reply']
    assert c.chat_history(sid)[1]['chart'] is not None
    c.login('customer','StrongTest123')
    with pytest.raises(PermissionError):c.frontdesk_overview()

def test_frontdesk_ui(hotel):
    import tkinter as tk
    from hotel.views.staff import StaffView
    from hotel.views.components.chat_panel import ChatPanel
    c,_=seed(hotel)
    class App:
        show_guest=show_login=account_menu=lambda self:None
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('No display')
    try:
        root.geometry('1280x800');v=StaffView(root,c,App());v.pack(fill='both',expand=True);root.update();assert 'reports' not in v.tabs
        v._desk_filter='arrivals';v._on_nav('bookings');root.update();assert len(v.rows)==1 and v.rows[0]['code']=='BK-ARRIVAL'
        v.tree.selection_set(str(v.rows[0]['id']));root.update()
        def widgets(w):return [w]+[item for ch in w.winfo_children() for item in widgets(ch)]
        from customtkinter import CTkButton
        x,y,width,height=v.tree.bbox(v.tree.selection()[0], '#1')
        v.tree.event_generate('<ButtonRelease-1>', x=x+width//2, y=y+height//2)
        root.update()
        confirm=next(w for w in widgets(v) if isinstance(w,CTkButton) and w.cget('text')=='Xác nhận nhận phòng')
        assert confirm.cget('state')=='disabled'
        next(w for w in widgets(v) if isinstance(w,tk.ttk.Checkbutton) and 'giấy tờ' in w.cget('text')).invoke()
        assert confirm.cget('state')=='normal'
        v._on_nav('chat');root.update();panel=next(w for w in widgets(v) if isinstance(w,ChatPanel));r=c.chat_send('công việc hôm nay');panel._append('bot',r['reply'],r['chart']);root.update();assert panel.output.window_names()
    finally:root.destroy()
