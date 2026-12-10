"""P2 display, filtering and report regressions (no live database)."""
import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import date
import tkinter as tk
from tkinter import ttk
import pytest
from hotel.views.components.presentation import display_datetime, display_cell, sort_key, matches, page_slice
from hotel.views.components.widget_helpers import add_tree, date_entry


def test_formatting_and_local_time():
    assert display_datetime('2026-12-10')=='10/12/2026'
    assert display_datetime('2026-12-10 23:30:00',utc=True)=='11/12/2026 06:30'
    assert display_datetime('2026-12-10 23:30:00')=='10/12/2026 23:30'
    assert display_datetime('2026-12-10T23:30:00+00:00')=='11/12/2026 06:30'
    assert display_datetime('10/12/2026 16:00')=='10/12/2026 16:00'
    assert display_datetime('2026-02-30')=='2026-02-30'
    assert display_cell('code','2026-12-10')=='2026-12-10'
    assert display_cell('checked_in_at','2026-12-10 23:30:00')=='11/12/2026 06:30'


def test_filter_sort_pagination():
    assert matches('nguyen anh 502',['Nguyễn Minh Anh','502'])
    assert not matches('nguyen 503',['Nguyễn Minh Anh','502'])
    assert sort_key('1,000,000 ₫')>sort_key('900,000 ₫')
    assert sort_key('02/01/2027')>sort_key('31/12/2026')
    assert page_slice(list(range(45)),2,20)==(list(range(40,45)),2,3)
    assert page_slice([],99,20)==([],0,1)


@pytest.fixture
def root():
    try:r=tk.Tk()
    except tk.TclError:pytest.skip('No Tk display')
    r.withdraw();yield r;r.destroy()


def walk(w):return [w]+[x for c in w.winfo_children() for x in walk(c)]


def test_date_picker_display_does_not_change_iso(root):
    raw=tk.StringVar(master=root,value='2026-12-10');holder=date_entry(root,raw);holder.pack()
    assert holder._date_display.get()=='10/12/2026'
    raw.set('2027-01-02');assert holder._date_display.get()=='02/01/2027'
    assert raw.get()=='2027-01-02'
    holder.destroy();raw.set('2027-01-03')


def test_table_selection_and_filter(root):
    rows=[{'id':i,'name':'Nguyễn Minh Anh' if i==44 else 'Khách khác','checkin':'2026-12-10','amount':f'{i*1000:,} ₫'} for i in range(45)]
    tree=add_tree(root,[('name','Khách',120),('checkin','Ngày nhận',110),('amount','Tiền',110)],rows,paged=True,searchable=True,selected_id=44)
    assert tree.selection()==('44',)
    assert tree.set('44','checkin')=='10/12/2026'
    assert rows[44]['checkin']=='2026-12-10'
    # Sorting should keep selected stable ID visible, not select a row by page index.
    root.tk.call(tree.heading('amount','command'))
    assert tree.selection()==('44',)
    entry=next(w for w in walk(root) if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox))
    entry.insert(0,'nguyen anh');root.update_idletasks()
    assert tree.get_children()==('44',)
    entry.delete(0,'end');root.update_idletasks();assert len(tree.get_children())==20
    tree._reveal_row('44');assert tree.selection()==('44',)


def test_report_ui_uses_existing_cash_totals(root,monkeypatch):
    from hotel.views.admin.dashboard import AdminReportsMixin
    from hotel.views.components.report_chart import ReportChart
    class View(tk.Frame,AdminReportsMixin):
        def _safe(self,f):return f()
        def _button(self,p,t,f,*_):ttk.Button(p,text=t,command=f).pack(side='left')
    class Controller:
        def comprehensive_financial_report(self,start,end):
            date.fromisoformat(start);date.fromisoformat(end)
            return dict(chart_data=dict(payments=120000.,deposits=850000.,refunds=0.,net=970000.,daily_net={end:970000.},methods=[('VNPay',970000.)]),payments_total='120,000 ₫',payments_count=1,deposits_total='850,000 ₫',deposits_count=1,refunds_total='0 ₫',refunds_count=0,net_revenue='970,000 ₫',total_due='0 ₫',invoices_count=1,operations={},transactions=[dict(id='PAY-1',type='Thanh toán dịch vụ',code='BK-1',customer='Nguyễn Minh Anh',amount='120,000 ₫',method='VNPay',date=end+' 12:00',reference='')],room_types=[],top_services=[],methods=[])
    v=View(root);v.body=tk.Frame(v);v.body.pack();v.c=Controller();v._reports();root.update_idletasks()
    charts=[w for w in walk(v) if isinstance(w,ReportChart)]
    assert len(charts)==1 and sum(charts[0].data['values'])==970000
    labels=[str(w.cget('text')) for w in walk(v) if isinstance(w,(ttk.Label,tk.Label))]
    assert '970,000 ₫' in labels and 'Tiền phòng đã thu' in labels
    assert not any('Tiền đã hoàn lại' in t for t in labels)
