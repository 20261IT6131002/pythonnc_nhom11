import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from decimal import Decimal
from datetime import timedelta
import pytest
from sqlalchemy import select, func
from hotel.models.common import hotel_today
from hotel.models.entities import Booking, Invoice, Payment, Refund, ServiceOrder, ServicePayment, ServiceUsage, HotelService
from hotel.controllers.desktop_controller import DesktopController
from hotel.services import business, finance
from test_payment_policy_reconciled import hotel, values
from test_n5_online_payment import enable_vnpay, build_vnpay_return


def setup(hotel, monkeypatch, online=True):
    enable_vnpay(monkeypatch)
    c,f=hotel; staff=DesktopController(f);staff.login('staff','StrongTest123')
    with f.begin() as db:
        s=HotelService(name='Spa',price=950000,active=True);db.add(s);db.flush();sid=s.id
    if online:
        c.login('customer','StrongTest123');code=c.book(values());b=c.booking_payment_status(code)['booking_id'];prep=c.start_vnpay_payment(code,'http://127.0.0.1:8765/vnpay_return')
        assert c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=prep['txn_ref']),send_email=False)['state']=='verified'
    else:
        code=staff.book(values());b=staff.lookup(code,'0912345678')['id'];staff.record_deposit(b,1200000,'cash',send_email=False)
    assert staff.lookup(code,'0912345678')['status']=='confirmed'
    from datetime import datetime,time,date
    arrival=date.fromisoformat(staff.lookup(code,'0912345678')['checkin'])
    monkeypatch.setattr(business,'local_now',lambda:datetime.combine(arrival,time(15)))
    staff.set_booking_status(b,'checked_in')
    return c,f,staff,b,sid,code


def test_online_service_full_flow(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch)
    oid=c.request_service(b,sid,2,request_token='online-unique');assert c.request_service(b,sid,2,request_token='online-unique')==oid
    with pytest.raises(PermissionError):c.set_service_order_status(oid,'confirmed')
    with pytest.raises(ValueError):c.start_service_payment(oid,'http://127.0.0.1:8765/vnpay_return')
    staff.set_service_order_status(oid,'confirmed')
    with pytest.raises(ValueError):staff.set_service_order_status(oid,'completed')
    with pytest.raises(ValueError):staff.collect_service_payment(oid,1900000,'cash')
    other=DesktopController(f);other.login('other','StrongTest123')
    with pytest.raises(PermissionError):other.start_service_payment(oid,'http://127.0.0.1:8765/vnpay_return')
    prep=c.start_service_payment(oid,'http://127.0.0.1:8765/vnpay_return')
    with pytest.raises(ValueError):c.start_service_payment(oid,'http://127.0.0.1:8765/vnpay_return')
    with pytest.raises(ValueError):c.complete_service_payment(oid,build_vnpay_return('DV',1,txn_ref=prep['txn_ref']))
    with pytest.raises(ValueError):c.complete_service_payment(oid,build_vnpay_return('DV',1900000,txn_ref='wrong'))
    with pytest.raises(ValueError):staff.set_service_order_status(oid,'cancelled')
    params=build_vnpay_return('DV',1900000,txn_ref=prep['txn_ref'],txn_no='SERVICE-01')
    assert c.complete_service_payment(oid,params)['state']=='paid'
    assert c.complete_service_payment(oid,params)['state']=='paid'
    with pytest.raises(ValueError):staff.make_invoice(b)
    with f() as db:
        assert finance.comprehensive_financial_report(db,hotel_today(),hotel_today())['net_revenue']==3100000
    staff.set_service_order_status(oid,'in_progress');staff.set_service_order_status(oid,'completed');staff.set_service_order_status(oid,'completed')
    inv=staff.make_invoice(b);assert staff.make_invoice(b)==inv
    with f() as db:
        i=db.get(Invoice,inv);assert i.total_amount==3100000 and business.invoice_due(i)==0
        assert db.scalar(select(func.count(Payment.id)))==1 and db.scalar(select(func.count(ServiceUsage.id)))==1
        assert finance.comprehensive_financial_report(db,hotel_today(),hotel_today())['net_revenue']==3100000
    staff.set_booking_status(b,'checked_out')


def test_counter_service(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    oid=staff.request_service(b,sid,1)
    with pytest.raises(ValueError):staff.collect_service_payment(oid,1,'cash')
    assert staff.collect_service_payment(oid,950000,'cash')['state']=='paid'
    with pytest.raises(ValueError):staff.collect_service_payment(oid,950000,'cash')
    staff.set_service_order_status(oid,'completed');staff.prepare_early_checkout(b);inv=staff.make_invoice(b)
    with f() as db:
        i=db.get(Invoice,inv);assert i.total_amount==2150000 and business.invoice_due(i)==0
        assert not db.scalars(select(Refund)).all()
    staff.set_booking_status(b,'checked_out')


def test_customer_cancel_no_refund(hotel,monkeypatch):
    enable_vnpay(monkeypatch);c,f=hotel;c.login('customer','StrongTest123');code=c.book(values());prep=c.start_vnpay_payment(code,'http://127.0.0.1:8765/vnpay_return')
    c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=prep['txn_ref']),send_email=False)
    other=DesktopController(f);other.login('other','StrongTest123')
    with pytest.raises(PermissionError):other.cancel_own_booking(code,'test',True)
    with pytest.raises(ValueError):c.cancel_own_booking(code,'test',False)
    c.cancel_own_booking(code,'Đổi kế hoạch',True)
    with f() as db:
        b=db.scalar(select(Booking));assert b.status=='cancelled';assert finance.booking_net_paid(b)==1200000;assert not db.scalars(select(Refund)).all()


def test_ui_online_service_and_reception(hotel,monkeypatch):
    import tkinter as tk
    from hotel.views.desktop import GrandStayApp
    from hotel.views.staff import StaffView
    c,f,staff,b,sid,code=setup(hotel,monkeypatch)
    oid=c.request_service(b,sid,1);staff.set_service_order_status(oid,'confirmed')
    def allwidgets(w):return [w]+[x for ch in w.winfo_children() for x in allwidgets(ch)]
    def labels(w):
        result=[]
        for item in allwidgets(w):
            try:result.append(str(item.cget('text')))
            except tk.TclError:pass
        return result
    app=GrandStayApp(c)
    try:
        app.geometry('1080x650');c.login('customer','StrongTest123');app.show_customer();app.update()
        v=app.host.winfo_children()[0]
        v.show_service_registration(sid);app.update();assert 'Gửi yêu cầu dịch vụ' in labels(v)
        v.show_service_order(b,f'order-{oid}');app.update();assert 'Thanh toán 100% qua VNPay' in labels(v)
        v.show_account('services');app.update();assert 'Chờ thanh toán' in labels(v)
        app.controller=staff;app.show_staff();app.update();sv=app.host.winfo_children()[0];sv.service_order_filters={'status':'confirmed'};sv._on_nav('service_orders');app.update()
        assert len(sv.rows)==1 and sv.rows[0]['status_label']=='Chờ thanh toán'
        assert 'Cập nhật thanh toán' in labels(sv) and 'Thu đủ tiền tại quầy' not in labels(sv)
    finally:app.destroy()
