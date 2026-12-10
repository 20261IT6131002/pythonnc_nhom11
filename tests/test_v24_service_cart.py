import os
os.environ["GRANDSTAY_TEST_MODE"]="1"
os.environ["DATABASE_URL"]="sqlite:///:memory:"
import pytest
from sqlalchemy import select
from hotel.models.entities import HotelService, ServiceOrder, ServicePayment, Invoice
from hotel.services import business
from test_v16_service_prepayment import setup
from test_payment_policy_reconciled import hotel
from hotel.views.components.service_forms import cart_total


def cart(f,sid):
    with f.begin() as db:
        s=HotelService(name='Juice',price=75000,active=True);db.add(s);db.flush();second=s.id
    return [dict(service_id=sid,quantity=1,expected_price='950000',request_token='cart-one'),dict(service_id=second,quantity=2,expected_price='75000',request_token='cart-two')]


def test_batch_counter(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    items=cart(f,sid);room=staff.service_bookings()[0]['room']
    assert cart_total(items)==1100000
    with pytest.raises(PermissionError):c.request_services_at_counter(b,room,items)
    ids=staff.request_services_at_counter(b,room,items)
    assert ids==staff.request_services_at_counter(b,room,items)
    with pytest.raises(ValueError):staff.collect_services_at_counter(ids,1,'cash')
    with pytest.raises(ValueError):staff.collect_services_at_counter(ids,1100000,'bank_transfer','')
    with f() as db:assert not db.scalars(select(ServicePayment)).all()
    staff.collect_services_at_counter(ids,1100000,'bank_transfer','CART-REF-001')
    with pytest.raises(ValueError):staff.collect_services_at_counter(ids,1100000,'bank_transfer','CART-REF-001')
    with f() as db:
        rows=db.scalars(select(ServicePayment)).all();assert len(rows)==2 and sum(r.amount for r in rows)==1100000
    for i in ids:staff.set_service_order_status(i,'completed')
    inv=staff.make_invoice(b)
    with f() as db:
        invoice=db.get(Invoice,inv);assert invoice.total_amount==2300000 and business.invoice_due(invoice)==0


def test_batch_atomic_creation(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    items=cart(f,sid);room=staff.service_bookings()[0]['room'];items[1]['expected_price']='1'
    with pytest.raises(ValueError):staff.request_services_at_counter(b,room,items)
    with f() as db:assert not db.scalars(select(ServiceOrder)).all()


def test_batch_atomic_payment(hotel,monkeypatch):
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    items=cart(f,sid);room=staff.service_bookings()[0]['room'];ids=staff.request_services_at_counter(b,room,items)
    staff.set_service_order_status(ids[1],'cancelled')
    with pytest.raises(ValueError):staff.collect_services_at_counter(ids,1100000,'cash')
    with f() as db:assert not db.scalars(select(ServicePayment)).all()


@pytest.mark.parametrize('scaling,size', [(1.333, '800x480'), (1.667, '800x650'), (2.0, '1000x720')])
def test_cart_ui(hotel,monkeypatch,scaling,size):
    import tkinter as tk
    from tkinter import ttk
    from hotel.views.desktop import GrandStayApp
    from hotel.views.components import service_forms
    c,f,staff,b,sid,code=setup(hotel,monkeypatch,False)
    items=cart(f,sid); app=GrandStayApp(staff)
    app.tk.call('tk','scaling',scaling)
    app.geometry('1080x650');staff.login('staff','StrongTest123');app.show_staff();app.update()
    monkeypatch.setattr(service_forms,'form_dialog',lambda *a,**k:{'quantity':'2','notes':''})
    errors=[]
    def exercise():
        try:
            d=next(w for w in app.winfo_children() if isinstance(w,tk.Toplevel))
            def walk(w):return [w]+[v for ch in w.winfo_children() for v in walk(ch)]
            ws=walk(d); trees=[w for w in ws if isinstance(w,ttk.Treeview)]
            def button(text):return next(w for w in ws if isinstance(w,ttk.Button) and w.cget('text')==text)
            def assert_visible(widget, bounds=d):
                assert widget.winfo_ismapped(), str(widget)
                assert bounds.winfo_rootx() <= widget.winfo_rootx()
                assert bounds.winfo_rooty() <= widget.winfo_rooty()
                assert widget.winfo_rootx()+widget.winfo_width() <= bounds.winfo_rootx()+bounds.winfo_width()
                assert widget.winfo_rooty()+widget.winfo_height() <= bounds.winfo_rooty()+bounds.winfo_height()
            d.geometry(size);d.update()
            submit=button('Tạo yêu cầu & thu tiền')
            total=next(w for w in ws if isinstance(w,ttk.Label) and 'Tổng phải thu:' in w.cget('text'))
            assert_visible(submit);assert_visible(button('Hủy'));assert_visible(total)
            assert_visible(button('Sửa dòng'));assert_visible(button('Bỏ dòng'))
            for item in trees[0].get_children():
                trees[0].selection_set(item);button('+ Thêm dịch vụ').invoke()
            assert len(trees[1].get_children())==2
            d.update()
            assert_visible(submit);assert_visible(total)
            canvas=next(w for w in ws if isinstance(w,tk.Canvas))
            canvas.yview_moveto(1);d.update()
            assert_visible(button('Sửa dòng'));assert_visible(button('Bỏ dòng'))
            trees[1].selection_set(trees[1].get_children()[0])
            button('Sửa dòng').invoke()
            assert len(trees[1].get_children())==2
            trees[1].selection_set(trees[1].get_children()[0])
            button('Bỏ dòng').invoke()
            assert len(trees[1].get_children())==1
            trees[0].selection_set(trees[0].get_children()[0])
            button('+ Thêm dịch vụ').invoke()
            assert_visible(submit);assert_visible(total)
            submit.invoke()
        except BaseException as exc:
            errors.append(exc)
            for w in app.winfo_children():
                if isinstance(w,tk.Toplevel):w.destroy()
    try:
        app.after(100,exercise)
        res=service_forms.request_service_dialog(app,staff)
        assert not errors,errors
        assert len(res['ids'])==2 and res['total']=='2050000.00'
    finally:app.destroy()
