import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import timedelta
from types import SimpleNamespace
import pytest
from hotel.models.common import hotel_today
from hotel.views.receptionist.task_workspace import booking_match,service_primary
from test_payment_policy_reconciled import hotel,values
from test_v16_service_prepayment import setup

@pytest.mark.parametrize('status,source,want',[
 ('pending','Online','confirm'),('confirmed','Online','wait'),('confirmed','Tại quầy / cũ','collect'),
 ('paid','Online','start'),('in_progress','Online','finish'),('completed','Online',None),('cancelled','Online',None)])
def test_action_mapping(status,source,want):
    assert service_primary({'status':status,'source_label':source})==want

def test_booking_queues():
    t=hotel_today();today=str(t);r={'status':'confirmed','checkin':str(t+timedelta(days=1)),'code':'BK-A','room':'501','customer':'Nguyễn Minh Anh'}
    assert not booking_match(r,'arrivals','',today)
    assert booking_match(r,'arrivals','BK-A',today)
    assert booking_match(r,'arrivals','  bk-a  ',today)
    assert not booking_match(r,'arrivals','nguyen minh',today)
    assert not booking_match(r,'arrivals','501',today)
    assert not booking_match(dict(r,phone='0912345678'),'arrivals','0912345678',today)
    assert not booking_match(r,'arrivals','BK-',today)
    for mode,status in [('arrivals','confirmed'),('departures','checked_in'),('pending','pending'),('all','cancelled')]:
        row=dict(r,status=status)
        assert booking_match(row,mode,'BK-A',today)
        assert not booking_match(row,mode,'501',today)
    assert booking_match(dict(r,status='checked_in'),'departures','',today)
    assert not booking_match(dict(r,status='cancelled'),'departures','',today)
    assert booking_match(dict(r,room_payment_due='1'),'pending','',today)

def test_reception_ui(hotel,monkeypatch):
    import tkinter as tk
    from tkinter import ttk,messagebox
    from hotel.views.staff import StaffView
    from hotel.views.receptionist import task_workspace as ws
    from hotel.views.screens import bookings as booking_screen
    from hotel.views.screens import services as service_screen
    from hotel.models.entities import Room,RoomType
    from sqlalchemy import select
    import test_v16_service_prepayment as prior
    def today_values():
        v=values();v.update(checkin=str(hotel_today()),checkout=str(hotel_today()+timedelta(days=2)));return v
    monkeypatch.setattr(prior,'values',today_values)
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,True)
    oid=c.request_service(b,sid,1)
    # Add a free room for a walk-in, separate from active online reservation.
    with f.begin() as db:
        rt=db.scalar(select(RoomType));room=Room(number='999',room_type_id=rt.id);db.add(room);db.flush();rid=room.id
    class App:
        show_guest=show_login=account_menu=lambda self:None
    root=tk.Tk();root.geometry('1080x650')
    errors=[];monkeypatch.setattr(messagebox,'showerror',lambda *a,**kw:errors.append(a));monkeypatch.setattr(messagebox,'showinfo',lambda *a,**kw:None);monkeypatch.setattr(messagebox,'askyesno',lambda *a,**kw:True)
    def walk(w):return [w]+[x for ch in w.winfo_children() for x in walk(ch)]
    def btn(title):return next(x for x in walk(v.body) if isinstance(x,ttk.Button) and x.cget('text')==title)
    def texts():return [x.cget('text') for x in walk(v.body) if isinstance(x,(ttk.Button,ttk.Label,tk.Label))]
    try:
        v=StaffView(root,staff,App());v.pack(fill='both',expand=True);root.update()
        assert 'walkin_booking' in v.nav_buttons and 'promotions' not in v.nav_buttons
        assert 'Mở xử lý' in texts()
        v._desk_filter='departures';v._desk_query=code;v._on_nav('bookings');root.update()
        assert len(v.rows)==1 and 'Xử lý dịch vụ còn mở' in texts()
        btn('Xử lý dịch vụ còn mở').invoke();root.update();assert v.current_tab=='service_orders'
        assert 'Xác nhận còn dịch vụ' in texts();assert 'Thu đủ tiền tại quầy' not in texts()
        btn('Xác nhận còn dịch vụ').invoke();root.update();assert staff.service_orders(booking_id=b)[0]['status']=='confirmed'
        assert 'Cập nhật thanh toán' in texts() and 'Thu đủ tiền tại quầy' not in texts()
        # create VNPay payment using real controller and signed test callback
        from test_n5_online_payment import build_vnpay_return
        prep=c.start_service_payment(oid,'http://127.0.0.1:8765/vnpay_return');c.complete_service_payment(oid,build_vnpay_return('DV',950000,txn_ref=prep['txn_ref'],txn_no='V18-UI'))
        btn('Cập nhật thanh toán').invoke();root.update();assert 'Bắt đầu phục vụ' in texts()
        btn('Bắt đầu phục vụ').invoke();root.update();assert 'Xác nhận hoàn thành' in texts()
        btn('Xác nhận hoàn thành').invoke();root.update();assert staff.service_orders(booking_id=b)[0]['status']=='completed'
        v._desk_filter='departures';v._desk_query=code;v._on_nav('bookings');root.update();assert 'Kiểm tra & chốt hóa đơn' in texts()
        btn('Kiểm tra & chốt hóa đơn').invoke();root.update();assert staff.lookup(code,'0912345678')['has_invoice'];assert 'Xác nhận trả phòng' in texts()
        btn('Xác nhận trả phòng').invoke();root.update();assert staff.lookup(code,'0912345678')['status']=='checked_out'
        v._on_nav('walkin_booking');root.update();btn('Tìm phòng trống').invoke();root.update();assert v.tree.exists(str(rid));v.tree.selection_set(str(rid));root.update()
        assert 'Nhập khách & thu tiền' in texts()
        btn('Nhập khách & thu tiền').invoke();root.update()
        entries=[x for x in walk(v.body) if isinstance(x,ttk.Entry) and x.winfo_ismapped()]
        entries[0].insert(0,'0987654320');entries[1].insert(0,'Khách tại quầy')
        btn('Tiếp tục thanh toán').invoke();root.update()
        btn('Giữ phòng & mở thanh toán').invoke();root.update()
        checks=[x for x in walk(v.body) if isinstance(x,ttk.Checkbutton) and x.winfo_ismapped()]
        assert len(checks)==1;checks[0].invoke()
        btn('Xác nhận đã thu 100%').invoke();root.update()
        btn('Mở nhận phòng').invoke();root.update();assert len(v.rows)==1
        row=v.rows[0];assert row['status']=='confirmed' and row['room']=='999'
        # check-in gated by both visible checkboxes
        check=btn('Xác nhận khách đã đến');assert str(check.cget('state'))=='disabled'
        checks=[x for x in walk(v.body) if isinstance(x,ttk.Checkbutton)]
        assert len(checks)==2
        checks[0].invoke();assert str(check.cget('state'))=='disabled'
        checks[1].invoke();assert str(check.cget('state'))=='normal'
        # allow arrival before configured clock if necessary through existing prompt
        check.invoke();root.update();assert staff.lookup(row['code'],row['phone'])['status']=='checked_in'
        assert not errors,errors
    finally:root.destroy()


def test_checkout_legacy_due_ui(hotel,monkeypatch):
    import tkinter as tk
    from tkinter import ttk,messagebox
    from hotel.views.staff import StaffView
    from hotel.views.receptionist import task_workspace as ws
    from hotel.models.entities import ServiceUsage
    import test_v16_service_prepayment as prior
    def today_values():
        v=values();v.update(checkin=str(hotel_today()),checkout=str(hotel_today()+timedelta(days=2)));return v
    monkeypatch.setattr(prior,'values',today_values)
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    with f.begin() as db:
        db.add(ServiceUsage(booking_id=b,service_id=sid,quantity=1,unit_price=950000))
    class App:
        show_guest=show_login=account_menu=lambda self:None
    root=tk.Tk();root.geometry('1080x650')
    errors=[];monkeypatch.setattr(messagebox,'showerror',lambda *a,**kw:errors.append(a));monkeypatch.setattr(messagebox,'showinfo',lambda *a,**kw:None);monkeypatch.setattr(messagebox,'askyesno',lambda *a,**kw:True)
    monkeypatch.setattr(ws,'form_dialog',lambda p,t,fields,**kw:{x[0]:str(x[2]) for x in fields})
    def walk(w):return [w]+[x for ch in w.winfo_children() for x in walk(ch)]
    def btn(title):return next(x for x in walk(v.body) if isinstance(x,ttk.Button) and x.cget('text')==title)
    try:
        v=StaffView(root,staff,App());v.pack(fill='both',expand=True);root.update()
        v._desk_filter='departures';v._desk_query=code;v._on_nav('bookings');root.update()
        btn('Kiểm tra & chốt hóa đơn').invoke();root.update()
        inv=staff.lookup(code,'0912345678')['invoice_id'];assert staff.get_invoice_details(inv)['due_raw']=='950000.00'
        btn('Thu khoản còn thiếu').invoke();root.update();assert v.current_tab=='bookings' and staff.get_invoice_details(inv)['is_paid']
        btn('Xác nhận trả phòng').invoke();root.update();assert staff.lookup(code,'0912345678')['status']=='checked_out'
        assert not errors,errors
    finally:root.destroy()
