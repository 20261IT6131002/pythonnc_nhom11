"""Inline walk-in workflow, with all writes through existing controllers."""
import tkinter as tk
from tkinter import ttk
from decimal import Decimal
from hotel.controllers.utils import vnd
from hotel.views.components.presentation import display_datetime
from hotel.views.operations_theme import BACKGROUND, WHITE, NAVY, WARNING
from hotel.views.receptionist.task_workspace import card, label, button, clear

METHODS={'Tiền mặt':'cash','Chuyển khoản':'bank_transfer','Thẻ tại quầy':'card_manual'}


def open_wizard(view, room_ids, search, quote, room_numbers):
    prior=[(w,w.pack_info()) for w in view.body.pack_slaves()]
    for w,_ in prior:w.pack_forget()
    page=tk.Frame(view.body,bg=BACKGROUND);page.pack(fill='both',expand=True)
    data={k:tk.StringVar(master=page,value=v) for k,v in {'name':'','phone':'','email':'','notes':'','method':'Tiền mặt','reference':'','profile':'Tạo hồ sơ mới'}.items()}
    matched={};verified=tk.BooleanVar(master=page);received=tk.BooleanVar(master=page)
    verified_phone=None;code=None;bid=None
    def go_order(mode):
        view._desk_filter=mode;view._desk_query=code or '';view._desk_selected=str(bid or '')
        view._on_nav('bookings')
    def back():
        if code is not None:return go_order('pending')
        page.destroy()
        for w,opts in prior:
            if w.winfo_exists():w.pack(**opts)
    def shell(step):
        clear(page);progress=card(page,padx=8,pady=8);progress.pack(fill='x')
        for i,s in enumerate(['Tìm & chọn phòng','Thông tin khách','Thanh toán','Hoàn tất']):
            label(progress,('✓ ' if i<step else f'{i+1}. ')+s,10,NAVY if i<=step else WARNING,i==step).pack(side='left',expand=True)
        content=card(page,padx=16,pady=12);content.pack(fill='both',expand=True,pady=8)
        bar=card(page,padx=10,pady=8);bar.pack(fill='x');return content,bar
    def summary(p):
        label(p,'Phòng '+room_numbers,15,NAVY,True).pack(anchor='w')
        label(p,f'{display_datetime(search[0])} → {display_datetime(search[1])} · {search[2]} khách',10).pack(anchor='w')
        label(p,'Tổng tiền phòng: '+vnd(quote['total']),15,NAVY,True).pack(anchor='w',pady=5)
    def customer():
        p,bar=shell(1);summary(p)
        grid=tk.Frame(p,bg=WHITE);grid.pack(fill='x',pady=5)
        for i,(key,caption) in enumerate([('phone','Số điện thoại *'),('name','Họ và tên *'),('email','Email (không bắt buộc)'),('notes','Ghi chú')]):
            grid.columnconfigure(i%2,weight=1);box=tk.Frame(grid,bg=WHITE);box.grid(row=i//2,column=i%2,sticky='ew',padx=4,pady=3);label(box,caption).pack(anchor='w');ttk.Entry(box,textvariable=data[key]).pack(fill='x')
        label(p,'Tra cứu hồ sơ cũ theo SĐT hoặc tiếp tục với khách vãng lai.',10).pack(anchor='w')
        combo=ttk.Combobox(p,textvariable=data['profile'],values=['Tạo hồ sơ mới',*matched],state='readonly');combo.pack(fill='x',pady=3)
        def lookup():
            nonlocal verified_phone
            verified_phone=data['phone'].get().strip()
            if not verified_phone:raise ValueError('Nhập số điện thoại trước.')
            matched.clear();matched.update({f"{r['id']} - {r['name']} ({r['phone']})":r for r in view.c.find_customers_by_phone(verified_phone)})
            combo.configure(values=['Tạo hồ sơ mới',*matched]);data['profile'].set('Tạo hồ sơ mới');verified.set(False)
        button(p,'Tra cứu hồ sơ',lambda:view._safe(lookup)).pack(anchor='w',pady=3)
        def selected(_=None):
            verified.set(False);row=matched.get(data['profile'].get())
            if row:data['name'].set(row['name']);data['email'].set(row.get('email') or '')
        combo.bind('<<ComboboxSelected>>',selected)
        ttk.Checkbutton(p,text='Đã đối chiếu danh tính nếu chọn hồ sơ cũ',variable=verified).pack(anchor='w',pady=3)
        def next_step():
            if not data['phone'].get().strip() or not data['name'].get().strip():raise ValueError('Nhập họ tên và số điện thoại.')
            if data['profile'].get()!='Tạo hồ sơ mới' and (not verified.get() or verified_phone!=data['phone'].get().strip()):raise ValueError('Tra cứu lại và xác minh đúng hồ sơ khách.')
            payment()
        button(bar,'← Chọn phòng',back).pack(side='left');button(bar,'Tiếp tục thanh toán',lambda:view._safe(next_step),True).pack(side='right')
    def payment():
        p,bar=shell(2);summary(p)
        label(p,'Khách: '+data['name'].get()+' · '+data['phone'].get(),11).pack(anchor='w')
        label(p,'Hủy / không đến / trả phòng sớm không hoàn tiền.',10,WARNING,True).pack(anchor='w',pady=6)
        def reserve():
            nonlocal code,bid
            if code is None:
                current=view.c.quote_rooms(room_ids,*search[:3])
                if Decimal(str(current['total']))!=Decimal(str(quote['total'])):raise ValueError('Giá đã thay đổi. Quay lại tìm phòng và xác nhận giá mới.')
                vals={k:data[k].get().strip() for k in ('name','phone','email','notes')}
                vals.update(room_ids=room_ids,checkin=search[0],checkout=search[1],guests=search[2],total=str(quote['total']))
                profile=matched.get(data['profile'].get())
                if profile:vals['customer_id']=profile['id']
                code=view.c.book(vals)
            if bid is None:
                row=next((r for r in view.c.table('bookings') if r['code']==code),None)
                if not row:raise ValueError(f'Đơn {code} đã tạo. Tra cứu đơn, không tạo lại.')
                bid=row['id']
            return bid
        if code is None:
            label(p,'Tạo đơn giữ phòng trước khi nhận tiền từ khách.',11,NAVY,True).pack(anchor='w',pady=8)
            def hold():reserve();payment()
            button(bar,'← Thông tin khách',customer).pack(side='left')
            button(bar,'Giữ phòng & mở thanh toán',lambda:view._safe(hold),True).pack(side='right')
            return
        label(p,'Mã đơn: '+code+' · Giữ phòng 15 phút',11,NAVY,True).pack(anchor='w')
        label(p,'Phương thức thanh toán').pack(anchor='w');ttk.Combobox(p,textvariable=data['method'],values=list(METHODS),state='readonly').pack(fill='x',pady=3)
        label(p,'Mã giao dịch (bắt buộc với chuyển khoản/thẻ)').pack(anchor='w');ttk.Entry(p,textvariable=data['reference']).pack(fill='x',pady=3)
        ttk.Checkbutton(p,text='Đã thực nhận đủ tiền và thông báo chính sách không hoàn tiền',variable=received).pack(anchor='w',pady=8)
        def commit():
            method=METHODS[data['method'].get()];reference=data['reference'].get().strip()
            if not received.get():raise ValueError('Chỉ xác nhận khi đã thực nhận đủ tiền.')
            if method!='cash' and not reference:raise ValueError('Nhập mã giao dịch thực tế.')
            due=view.c.suggested_deposit(bid)
            if due>0:
                if Decimal(str(due))!=Decimal(str(quote['total'])):raise ValueError('Khoản còn thiếu đã thay đổi. Mở đơn để kiểm tra, không thu lại.')
                view.c.record_deposit(bid,due,method,reference)
            row=next(r for r in view.c.table('bookings') if r['code']==code)
            if row['status']!='confirmed':raise ValueError('Chưa xác nhận được thanh toán. Mở đơn để kiểm tra.')
            complete()
        def save_pending():go_order('pending')
        button(bar,'Xác nhận đã thu 100%',lambda:view._safe(commit),True).pack(side='right')
        button(bar,'Lưu đơn chờ thu',lambda:view._safe(save_pending)).pack(side='left',padx=5)
    def complete():
        p,bar=shell(3);label(p,'Đặt phòng thành công',22,NAVY,True).pack(anchor='w',pady=5);summary(p)
        label(p,'Mã đặt phòng: '+code,18,NAVY,True).pack(anchor='w',pady=8)
        label(p,'Đã thanh toán 100%. Chỉ nhận phòng khi đúng lịch và phòng sẵn sàng.',11).pack(anchor='w')
        button(bar,'Về tổng quan',lambda:view._on_nav('dashboard')).pack(side='left');button(bar,'Mở nhận phòng',lambda:go_order('arrivals'),True).pack(side='right')
    customer()
