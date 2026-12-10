import os
os.environ["GRANDSTAY_TEST_MODE"]="1"; os.environ["DATABASE_URL"]="sqlite:///:memory:"
from datetime import timedelta
import pytest
from hotel.models.common import hotel_today
from hotel.views.admin.dashboard import period_series
from test_n5_natural_booking import hotel
from test_frontdesk_v5 import seed


def test_chart_buckets():
    today=hotel_today();first=today-timedelta(days=100)
    for start in (today-timedelta(days=6),today-timedelta(days=50),first):
        labels,values=period_series({str(today): -20,str(start):100},start,today)
        assert len(labels)==len(values) and sum(values)==80


def test_room_board_detail_and_report(hotel,monkeypatch):
    import tkinter as tk
    from tkinter import ttk
    from hotel.views.staff import StaffView
    from hotel.views.components.report_chart import ReportChart
    c,f=seed(hotel)
    try:root=tk.Tk()
    except tk.TclError:pytest.skip('No display')
    class App:
        show_guest=show_login=account_menu=lambda self:None
    def widgets(w):return [w]+[x for ch in w.winfo_children() for x in widgets(ch)]
    from hotel.views import staff
    monkeypatch.setattr(staff,'error',lambda _p,e:pytest.fail(str(e)))
    try:
        root.geometry('1080x690');v=StaffView(root,c,App());v.pack(fill='both',expand=True);root.update()
        v._room_map_page();root.update()
        assert any(isinstance(w,tk.Label) and str(w.cget('text')).startswith('Tầng ') for w in widgets(v))
        from customtkinter import CTkButton
        number=c.frontdesk_overview()['arrivals'][0]['room']
        next(w for w in widgets(v) if isinstance(w,tk.Button) and w.cget('text').startswith(number+'    ')).invoke()
        root.update()
        button=next(w for w in widgets(v) if isinstance(w,CTkButton) and w.cget('text')=='Xem chi tiết')
        button.invoke();root.update();assert any(isinstance(w,tk.Toplevel) for w in widgets(root))
        for w in widgets(root):
            if isinstance(w,tk.Toplevel):w.destroy()
        v.destroy()
        from hotel.models.entities import User
        from hotel.services.security import hash_password
        with f() as db:
            db.add(User(username='admin',full_name='Quản trị',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
        c.login('admin','StrongTest123');v=StaffView(root,c,App());v.pack(fill='both',expand=True);v._on_nav('reports');root.update()
        assert any(isinstance(w,ReportChart) for w in widgets(v))
        rep=c.comprehensive_financial_report(str(hotel_today()),str(hotel_today()))
        assert sum(rep['chart_data']['daily_net'].values())==rep['chart_data']['net']
    finally:root.destroy()


def test_customer_room_search_and_booking_ui(hotel,monkeypatch):
    import tkinter as tk
    from hotel.views.desktop import GrandStayApp
    c,f=hotel
    c.login('customer','StrongTest123')
    try:app=GrandStayApp(c)
    except tk.TclError:pytest.skip('No display')
    try:
        c.login('customer','StrongTest123');app.show_customer();app.geometry('1080x690');app.update()
        v=app.host.winfo_children()[0];v.show_rooms();app.update()
        assert v._selection_button.cget('state')=='disabled'
        r=c.available(v.start.get(),v.end.get(),1)[0];v.book_room(r);app.update()
        assert v._booking_room['id']==r['id']
        assert v._booking_fields['name'].get()
        v.show_rooms();app.update();assert v.canvas.yview()[0]==0
    finally:app.destroy()


def test_chart_cash_values_with_transactions(hotel):
    from test_n5_online_payment import setup, complete_vnpay
    from hotel.models.entities import User
    from hotel.services.security import hash_password
    c,f,staff,code=setup(hotel,False)
    bid=c.booking_payment_status(code)['booking_id']
    complete_vnpay(c,code,txn_no='CHART9')
    with f() as db:
        db.add(User(username='admin9',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')));db.commit()
    staff.login('admin9','StrongTest123')
    rep=staff.comprehensive_financial_report(str(hotel_today()),str(hotel_today()))['chart_data']
    assert rep['net']==600000 and rep['deposits']==600000
    assert sum(rep['daily_net'].values())==rep['net']
