"""Build a multi-service cart for one occupied room at reception."""
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal
from uuid import uuid4
import re
from hotel.models.common import hotel_today
from hotel.views.components.service_picker import service_search_key
from hotel.views.components.scrolling import scroll_panel
from hotel.views.components.widget_helpers import form_dialog, center_dialog
from hotel.controllers.utils import vnd


def _validate_appointment(values):
    if not values['scheduled_date'] or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', values['scheduled_time']):
        raise ValueError('Hãy chọn ngày hẹn và nhập giờ theo dạng HH:MM, ví dụ 14:30.')


def cart_total(items):
    return sum((Decimal(str(i['expected_price'])) * int(i['quantity']) for i in items), Decimal('0'))


def _scrollable_tree(parent, columns, height):
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show='headings',
                        height=height, selectmode='browse')
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=min(width, 65))
    vertical = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
    horizontal = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    tree.grid(row=0, column=0, sticky='nsew')
    vertical.grid(row=0, column=1, sticky='ns')
    horizontal.grid(row=1, column=0, sticky='ew')
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    return frame, tree


def request_service_dialog(parent, controller):
    bookings=controller.service_bookings()
    services=controller.service_catalog(public=True)
    if not bookings: raise ValueError('Cần có phòng đang lưu trú và chưa chốt hóa đơn.')
    if not services: raise ValueError('Chưa có dịch vụ đang cung cấp.')
    d=tk.Toplevel(parent);d.title('Đăng ký nhiều dịch vụ tại quầy');d.transient(parent.winfo_toplevel())
    panel=ttk.Frame(d,padding=14);panel.pack(fill='both',expand=True)
    # Allocate the footer before the scrollable content, so saving remains
    # available even when Windows font scaling makes the form taller.
    footer=ttk.Frame(panel);footer.pack(side='bottom',fill='x',pady=(8,0))
    ttk.Separator(footer).pack(fill='x')
    p=scroll_panel(panel,bg=ttk.Style(d).lookup('TFrame','background') or '#ffffff')
    ttk.Label(p,text='Đăng ký dịch vụ tại quầy',style='DialogTitle.TLabel').pack(anchor='w',pady=(0,8))
    rooms={f"{b['room']} · {b['code']} · {b['customer']}":b for b in bookings}
    ttk.Label(p,text='1. Chọn phòng đang lưu trú').pack(anchor='w')
    room=ttk.Combobox(p,values=list(rooms),state='readonly');room.pack(fill='x',pady=(3,8))
    if len(rooms)==1:room.current(0)
    ttk.Label(p,text='2. Chọn dịch vụ, nhập số lượng rồi thêm vào danh sách').pack(anchor='w')
    query=tk.StringVar(master=d);entry=ttk.Entry(p,textvariable=query);entry.pack(fill='x',pady=3)
    catalog_frame,catalog=_scrollable_tree(p,[('name','Dịch vụ',270),('category','Loại',135),('price','Đơn giá',120)],4)
    catalog_frame.pack(fill='x')
    byid={str(s['id']):s for s in services};items=[];result=None
    def filter_catalog(*_):
        catalog.delete(*catalog.get_children())
        for sid,s in byid.items():
            if service_search_key(query.get()) in service_search_key(s['name']+' '+s['category']):
                catalog.insert('','end',iid=sid,values=(s['name'],s['category'],s['price_label']))
    query.trace_add('write',filter_catalog);filter_catalog()
    cart_frame,cart=_scrollable_tree(p,[('name','Đã chọn',220),('qty','SL',45),('appointment','Giờ hẹn (VN)',140),('total','Thành tiền',120)],3)
    total=ttk.Label(footer,text='',style='FormTitle.TLabel',justify='left')
    footer.bind('<Configure>',lambda e:total.configure(wraplength=max(1,e.width)))
    def refresh():
        cart.delete(*cart.get_children())
        for i,r in enumerate(items):cart.insert('','end',iid=str(i),values=(r['name'],r['quantity'],r['scheduled_at'] or '—',vnd(Decimal(r['expected_price'])*int(r['quantity']))))
        total.configure(text=f'{len(items)} dòng · Tổng phải thu: {vnd(cart_total(items))}')
        room.configure(state='disabled' if items else 'readonly')
    def edit_item(old=None):
        if not rooms.get(room.get()):messagebox.showwarning('GrandStay','Chọn phòng trước.',parent=d);return
        if old is None and not catalog.selection():messagebox.showwarning('GrandStay','Chọn một dịch vụ trước.',parent=d);return
        s=byid[str(old['service_id']) if old else catalog.selection()[0]]
        appointment=(old or {}).get('scheduled_at','').split(' ')
        def validate(v):
            if not v['quantity'].isdigit() or not 1<=int(v['quantity'])<=1000:raise ValueError('Số lượng phải từ 1 đến 1000.')
            if s.get('requires_schedule'):_validate_appointment(v)
        vals=form_dialog(d,'Thông tin dịch vụ', [('service','Dịch vụ',s['name']),('quantity','Số lượng',(old or {}).get('quantity',1))]+([('scheduled_date','Ngày hẹn',appointment[0] or hotel_today().isoformat()),('scheduled_time','Giờ hẹn (HH:MM)',appointment[1] if len(appointment)>1 else '')] if s.get('requires_schedule') else [])+[('notes','Yêu cầu thêm',(old or {}).get('notes',''))],locked_fields=('service',),validate_fields=validate,submit_label='Lưu vào danh sách')
        if d.winfo_exists():d.grab_set()
        if vals is None:return
        line=dict(service_id=s['id'],name=s['name'],quantity=int(vals['quantity']),expected_price=str(s['price']),scheduled_at=f"{vals['scheduled_date']} {vals['scheduled_time']}" if s.get('requires_schedule') else '',notes=vals['notes'],request_token=uuid4().hex)
        if old is not None:items[items.index(old)]=line
        elif len(items)<50:items.append(line)
        else:messagebox.showwarning('GrandStay','Tối đa 50 dòng.',parent=d)
        refresh()
    ttk.Button(p,text='+ Thêm dịch vụ',command=edit_item).pack(anchor='e',pady=3)
    catalog.bind('<Double-Button-1>',lambda e:edit_item() if catalog.identify_row(e.y) else None)
    ttk.Label(p,text='3. Kiểm tra danh sách đã chọn').pack(anchor='w')
    cart_frame.pack(fill='x',pady=3)
    bar=ttk.Frame(footer);bar.pack(fill='x',pady=(6,0))
    def selected():return int(cart.selection()[0]) if cart.selection() else None
    def edit():
        i=selected()
        if i is not None:edit_item(items[i])
    def remove():
        i=selected()
        if i is not None:items.pop(i);refresh()
    ttk.Button(bar,text='Sửa dòng',command=edit).pack(side='left');ttk.Button(bar,text='Bỏ dòng',command=remove).pack(side='left',padx=5)
    total.pack(anchor='w',pady=6)
    buttons=ttk.Frame(footer);buttons.pack(fill='x')
    def submit():
        nonlocal result
        if not items:messagebox.showwarning('GrandStay','Thêm ít nhất một dịch vụ.',parent=d);return
        b=rooms[room.get()]
        try:ids=controller.request_services_at_counter(b['id'],b['room'],items)
        except Exception as exc:messagebox.showerror('GrandStay',str(exc),parent=d);return
        result={'ids':ids,'total':str(cart_total(items))};d.destroy()
    ttk.Button(buttons,text='Hủy',command=d.destroy).pack(side='right')
    ttk.Button(buttons,text='Tạo yêu cầu & thu tiền',style='Accent.TButton',command=submit).pack(side='right',padx=6)
    d.minsize(min(600,d.winfo_screenwidth()-32),min(360,d.winfo_screenheight()-90))
    refresh();center_dialog(d,800,650);d.grab_set();d.wait_window();return result


def collect_service_cart(parent, controller, result):
    vals=form_dialog(parent,'Thu đủ tiền các dịch vụ',[
        ('amount','Tổng tiền phải thu (VNĐ)',result['total']),
        ('method','Phương thức','Tiền mặt',['Tiền mặt','Chuyển khoản','Thẻ ngân hàng']),
        ('reference','Mã giao dịch ngân hàng/thẻ','')],locked_fields=('amount',),submit_label='Xác nhận thu tiền')
    if vals is None:return False
    if not messagebox.askyesno('Xác nhận thực thu','Đã thực nhận đủ tổng tiền của các dịch vụ đã chọn?',parent=parent):return False
    method={'Tiền mặt':'cash','Chuyển khoản':'bank_transfer','Thẻ ngân hàng':'card_manual'}[vals['method']]
    controller.collect_services_at_counter(result['ids'],vals['amount'],method,vals['reference']);return True
