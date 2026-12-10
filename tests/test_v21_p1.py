"""P1 behavior on isolated database; no real gateway or SMTP calls."""
import os
os.environ["GRANDSTAY_TEST_MODE"]="1"
os.environ["DATABASE_URL"]="sqlite:///:memory:"
from datetime import datetime, time, timedelta
import pytest
from sqlalchemy import select
from hotel.models.common import utc_now, hotel_today
from hotel.models.entities import Booking, RoomTurnover, ServiceDeadline, ServiceOrder, ServicePayment, Refund, Room, RoomType
from hotel.services import business, operations_p1
from test_payment_policy_reconciled import hotel, values
from test_v16_service_prepayment import setup
from test_n5_online_payment import build_vnpay_return

URL='http://127.0.0.1:8765/vnpay_return'

def test_cleaning_after_checkout_and_block_checkin(hotel, monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    with pytest.raises(ValueError):staff.mark_room_ready(1)
    staff.prepare_early_checkout(b);staff.make_invoice(b);staff.set_booking_status(b,'checked_out')
    with f() as db:
        assert db.get(RoomTurnover,1).dirty
        assert not db.scalars(select(Refund)).all()
    assert next(r for r in staff.room_map() if r['id']==1)['status']=='dirty'
    next_code=staff.book(values());bid=staff.lookup(next_code,'0912345678')['id'];staff.record_deposit(bid,1200000,'cash',send_email=False)
    with pytest.raises(ValueError,match='chờ dọn'):staff.set_booking_status(bid,'checked_in')
    with f() as db:assert db.get(Booking,bid).status=='confirmed'
    staff.mark_room_ready(1);staff.set_booking_status(bid,'checked_in')
    with f() as db:assert not db.get(RoomTurnover,1).dirty


def test_expired_service_no_payment(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch)
    oid=c.request_service(b,sid,1);staff.set_service_order_status(oid,'confirmed')
    assert 0 < c.service_payment_status(oid)['expires_in'] <= 900
    with f.begin() as db:db.get(ServiceDeadline,oid).expires_at=utc_now()-timedelta(seconds=1)
    with pytest.raises(ValueError,match='hết hạn'):c.start_service_payment(oid,URL)
    staff.expire_services();staff.expire_services()
    with f() as db:
        assert db.get(ServiceOrder,oid).status=='cancelled'
        assert db.get(ServicePayment,oid) is None
    staff.make_invoice(b)


def test_pending_gateway_not_expired(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch)
    oid=c.request_service(b,sid,1);staff.set_service_order_status(oid,'confirmed');prep=c.start_service_payment(oid,URL)
    with f.begin() as db:db.get(ServiceDeadline,oid).expires_at=utc_now()-timedelta(seconds=1)
    staff.expire_services()
    assert c.service_payment_status(oid)['state']=='processing'
    with pytest.raises(ValueError):c.start_service_payment(oid,URL)
    assert c.complete_service_payment(oid,build_vnpay_return('DV',950000,txn_ref=prep['txn_ref'],txn_no='P1-LATE'))['state']=='paid'
    staff.set_service_order_status(oid,'completed');staff.make_invoice(b)


def test_chat_cancel_confirmed(hotel,monkeypatch):
    from test_n5_online_payment import enable_vnpay
    enable_vnpay(monkeypatch);c,f=hotel;c.login('customer','StrongTest123');code=c.book(values());prep=c.start_vnpay_payment(code,URL)
    c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=prep['txn_ref']),send_email=False)
    with f() as db:
        msg,args=c._chat_prepare_mutation(db,'customer',c.user['id'],{'tool':'customer_cancel','code':code})
        assert 'không được hoàn lại' in msg
    c._chat_execute_mutation('customer_cancel',args,'customer',c.user['id'])
    with f() as db:
        assert db.scalar(select(Booking).where(Booking.code==code)).status=='cancelled'
        assert not db.scalars(select(Refund)).all()


def test_reception_auto_refresh_preserves_input(hotel,monkeypatch):
    import tkinter as tk
    from tkinter import ttk,messagebox
    from hotel.views.staff import StaffView
    c,f,staff,b,sid,code=setup(hotel,monkeypatch)
    first=c.request_service(b,sid,1)
    class App:
        show_guest=show_login=account_menu=lambda self:None
    root=tk.Tk();root.geometry('1080x650')
    errors=[];monkeypatch.setattr(messagebox,'showerror',lambda *a,**k:errors.append(a))
    def walk(w):return [w]+[x for ch in w.winfo_children() for x in walk(ch)]
    try:
        v=StaffView(root,staff,App());v.pack(fill='both',expand=True);v._on_nav('service_orders');root.update()
        v.tree.selection_set(str(first));root.update()
        search=next(x for x in walk(v.body) if isinstance(x,ttk.Entry))
        search.insert(0,'chưa gửi tìm kiếm')
        second=c.request_service(b,sid,1)
        v._task_refresh();root.update()
        assert v.tree.exists(str(second));assert v.tree.selection()==(str(first),)
        assert search.get()=='chưa gửi tìm kiếm';assert not errors
    finally:root.destroy()
