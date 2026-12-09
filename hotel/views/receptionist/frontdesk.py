"""Focused front desk UI, delegating writes to existing controllers."""
import tkinter as tk
from tkinter import ttk, messagebox
from hotel.models.common import hotel_today
from hotel.views.components.widget_helpers import add_tree, center_dialog, pretty
from hotel.views.operations_theme import (ACCENT, BACKGROUND, DANGER, DANGER_TINT, EDGE, FONT,
                                          MUTED, NAVY, PANEL_TINT, SEMIBOLD, SUCCESS, SUCCESS_TINT,
                                          WARNING, WARNING_TINT, WHITE, text)
from hotel.services.admin_intents import plain

COLS=[('code','Mã đặt phòng',135),('customer','Khách hàng',165),('room','Phòng',65),('checkin','Ngày nhận',100),('checkout','Ngày trả',100),('status','Trạng thái',125)]
FILTERS={'Đơn online':'online','Tại quầy / đơn cũ':'walkin','Tất cả':'all','Chờ nhận phòng':'arrivals','Đến hạn trả phòng':'departures','Đang lưu trú':'checked_in','Chờ xác nhận':'pending','Đã xác nhận':'confirmed','Đã trả phòng':'checked_out','Đã hủy':'cancelled','Hết hạn':'expired','Không đến':'no_show'}

def open_booking(view,key='all'):
    view._desk_query='';view._desk_filter=key;view._on_nav('bookings')

def dashboard(view):
    from hotel.views.receptionist.modern_frontdesk import board
    return board(view, True)

def bookings(view):
    panel=tk.Frame(view.body,bg=WHITE,padx=12,pady=10,highlightbackground=EDGE,highlightthickness=1);panel.pack(fill='both',expand=True)
    top=ttk.Frame(panel);top.pack(fill='x')
    inverse={v:k for k,v in FILTERS.items()};kind=tk.StringVar(value=inverse.get(getattr(view,'_desk_filter','all'),'Tất cả'));query=tk.StringVar(value=getattr(view,'_desk_query',''))
    ttk.Label(top, text='Trạng thái').pack(side='left', padx=(0, 8))
    ttk.Combobox(top,textvariable=kind,values=list(FILTERS),state='readonly',width=17).pack(side='left',padx=(0,6))
    entry=ttk.Entry(top,textvariable=query,width=18);entry.pack(side='left',padx=4)
    ttk.Button(top,text='Tìm',command=lambda:view._safe(load)).pack(side='left')
    ttk.Button(top,text='+ Đặt phòng',style='Accent.TButton',command=lambda:view._safe(view._available_rooms_page)).pack(side='right')
    ttk.Button(top,text='Đối soát',command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=6)
    note=tk.Label(panel,bg=WHITE,fg=MUTED,anchor='w',font=(FONT,9));note.pack(fill='x',pady=5)
    table=tk.Frame(panel,bg=WHITE);table.pack(fill='both',expand=True)
    def selected():return view._chosen()
    def transition(status,label):
        r=selected()
        prompt=f"{label} cho đơn {r['code']} – phòng {r['room']}?"
        if status in ('cancelled','no_show'):
            policy=view.c.suggest_refund(r['id'])
            prompt+='\n'+policy['policy']+'\nNếu có tiền hoàn, thực hiện hoàn thực tế rồi ghi nhận tại Tài chính.'
        if status=='checked_in':prompt+='\nBạn đã đối chiếu danh tính khách và xác nhận phòng sẵn sàng bàn giao?'
        if not messagebox.askyesno(label,prompt,parent=view):return
        try:
            view.c.set_booking_status(r['id'],status,enforce_schedule=True)
        except ValueError as exc:
            if status=='checked_in' and ('Chỉ được nhận phòng' in str(exc)) and messagebox.askyesno('Nhận phòng sớm',str(exc)+'\nBạn đồng ý cho khách nhận sớm?',parent=view):
                view.c.set_booking_status(r['id'],status,enforce_schedule=True,allow_early=True)
            elif status=='checked_out' and ('Chỉ được trả phòng' in str(exc)) and messagebox.askyesno('Trả phòng sớm',str(exc)+'\nXác nhận trả sớm (tối thiểu một đêm)?',parent=view):
                view.c.set_booking_status(r['id'],status,enforce_schedule=True,allow_early=True)
            else: raise
        view._done(f'{label} thành công.')
    def checkout():
        r=selected();info=view.c.lookup(r['code'],r['phone'])
        if r['checkout'] > hotel_today().isoformat() and not info['has_invoice']:
            if not messagebox.askyesno('Trả phòng sớm','Khách trả trước lịch. Rút ngắn số đêm còn lại (tối thiểu một đêm) và tính lại tiền phòng?',parent=view):return
            balance=view.c.prepare_early_checkout(r['id'])
            messagebox.showinfo('Tiền phòng sau điều chỉnh',f"Tiền phòng: {balance['total']:,.0f}đ\nĐã thu: {balance['paid']:,.0f}đ\nCần thu thêm: {balance['due']:,.0f}đ\nTiền thừa: {balance['excess']:,.0f}đ (đối chiếu lại sau khi chốt dịch vụ)",parent=view)
            info=view.c.lookup(r['code'],r['phone'])
        if not info['has_invoice']:
            preview=view.c.checkout_preview(r['id'])
            if not messagebox.askyesno('Chốt hóa đơn',f"Chốt hóa đơn cho {r['code']}?\nTiền phòng và phụ phí đã ghi nhận: {preview['total']:,.0f}đ\nPhụ phí trả muộn bổ sung: {preview['late_fee']:,.0f}đ\nHãy kiểm tra dịch vụ phát sinh trước.",parent=view):return
            view.c.make_invoice(r['id']);info=view.c.lookup(r['code'],r['phone'])
        if info['payment_status']!='Đã thanh toán đủ':
            if messagebox.askyesno('Thanh toán',f"Đơn còn phải thu {info['due']}. Mở hóa đơn để thu tiền?",parent=view):
                view._desk_invoice_id=info['invoice_id'];view._on_nav('invoices')
            return
        transition('checked_out','Trả phòng')
    def details():
        from hotel.views.components.booking_detail import staff_detail
        staff_detail(view, selected())
    def more():
        view._desk_advanced=True;view.render('bookings')
    def open_actions():
        if not view.tree.selection():return
        r=selected();view._desk_selected=str(r['id'])
        from hotel.views.grandstay_ui import frontdesk_work
        frontdesk_work(view, panel, r, transition, checkout, details, open_actions)

    def click_booking(event):
        tree = event.widget
        iid = tree.identify_row(event.y)
        if iid and tree.identify_region(event.x, event.y) in ('tree', 'cell'):
            tree.selection_set(iid)
            tree.focus(iid)
            view._safe(open_actions)

    def load():
        key=FILTERS[kind.get()];view._desk_filter=key;view._desk_query=query.get();today=hotel_today().isoformat();needle=plain(query.get()).strip()
        rows=[dict(r,status=r.get('effective_status',r['status'])) for r in view.c.table('bookings')]
        online_ids=view.c.booking_online_ids()
        def match(r):
            status=r['status'];matches=(key=='online' and r['id'] in online_ids) or (key=='walkin' and r['id'] not in online_ids) or key=='all' or key==status or (key=='arrivals' and status=='confirmed' and r['checkin']<=today) or (key=='departures' and status=='checked_in' and r['checkout']<=today)
            return matches and (not needle or any(needle in plain(r.get(k,'')) for k in ('code','customer','room','phone')))
        view.rows=[dict(r, channel='Online' if r['id'] in online_ids else 'Tại quầy / đơn cũ') for r in rows if match(r)]
        for w in table.winfo_children():w.destroy()
        view.tree=add_tree(table,COLS+[('channel','Nguồn đơn',125)],view.rows,height=10)
        view.tree.bind('<ButtonRelease-1>', click_booking)
        view.tree.bind('<Return>', lambda _: view._safe(open_actions))
        note.configure(text=f'{len(view.rows)} đơn • Tìm theo mã, tên, số điện thoại hoặc phòng')
        iid=getattr(view,'_desk_selected','');
        if iid and view.tree.exists(iid):view.tree.selection_set(iid);view.tree.see(iid)
    entry.bind('<Return>',lambda e:view._safe(load));kind.trace_add('write',lambda *_:view._safe(load))
    ttk.Button(panel,text='Mở đơn đã chọn',style='Accent.TButton',command=lambda:view._safe(open_actions)).pack(anchor='e',pady=4)
    ttk.Button(panel,text='Nghiệp vụ bổ sung (cọc, ưu đãi, hoàn tiền...)',command=more).pack(anchor='w',pady=(6,0));load()
