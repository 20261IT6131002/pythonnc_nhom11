"""Focused front desk UI, delegating writes to existing controllers."""
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal
from hotel.models.common import hotel_today
from hotel.views.components.widget_helpers import add_tree, center_dialog, pretty
from hotel.views.operations_theme import (ACCENT, BACKGROUND, DANGER, DANGER_TINT, EDGE, FONT,
                                          MUTED, NAVY, PANEL_TINT, SEMIBOLD, SUCCESS, SUCCESS_TINT,
                                          WARNING, WARNING_TINT, WHITE, text)
from hotel.services.admin_intents import plain

COLS=[('code','Mã đặt phòng',135),('customer','Khách hàng',165),('room','Phòng',65),('checkin','Ngày nhận',100),('checkout','Ngày trả',100),('status','Trạng thái',125)]
FILTERS={'Tất cả':'all','Chờ nhận phòng':'arrivals','Đến hạn trả phòng':'departures','Đang lưu trú':'checked_in','Chờ xác nhận':'pending','Đã xác nhận':'confirmed','Đã trả phòng':'checked_out','Đã hủy':'cancelled','Hết hạn':'expired','Không đến':'no_show'}

def open_booking(view,key='all'):
    view._desk_query='';view._desk_filter=key;view._on_nav('bookings')

def dashboard(view):
    s=view.c.frontdesk_overview()
    top=tk.Frame(view.body,bg=BACKGROUND);top.pack(fill='x',pady=(0,8))
    text(top,'Hôm nay · '+hotel_today().strftime('%d/%m/%Y'),11,MUTED,BACKGROUND,'bold').pack(side='left')
    ttk.Button(top,text='Làm mới',command=lambda:view._safe(lambda:view.render('dashboard'))).pack(side='right')
    ttk.Button(top,text='+ Đặt phòng mới',style='Accent.TButton',command=lambda:view._safe(view._available_rooms_page)).pack(side='right',padx=8)
    cards=tk.Frame(view.body,bg=BACKGROUND);cards.pack(fill='x',pady=(0,8))
    for i,(label,key,filter_key) in enumerate([('Chờ nhận phòng','arrivals','arrivals'),('Đến hạn trả','departures','departures'),('Đang lưu trú','staying','checked_in'),('Chờ xác nhận','pending','pending')]):
        cell=tk.Frame(cards,bg=WHITE,padx=12,pady=10,highlightbackground=EDGE,highlightthickness=1);cell.grid(row=0,column=i,sticky='nsew',padx=3);cards.columnconfigure(i,weight=1,uniform='kpi')
        text(cell,label,9,MUTED,WHITE,'bold').pack(anchor='w')
        text(cell,str(len(s[key])),20,NAVY,WHITE,'bold').pack(anchor='w',pady=(4,3))
        ttk.Button(cell,text='Xem danh sách',command=lambda k=filter_key:open_booking(view,k)).pack(anchor='w',pady=(4,0))
    ttk.Button(top,text='Sơ đồ phòng',command=lambda:view._safe(view._room_map_page)).pack(side='right',padx=4)
    queue=tk.Frame(view.body,bg=PANEL_TINT,padx=8,pady=8,highlightbackground=EDGE,highlightthickness=1);queue.pack(fill='x',pady=(0,8))
    text(queue,f"Phòng đang có khách: {s['occupied']}/{s['rooms']}",10,NAVY,PANEL_TINT,'bold').pack(side='left',padx=4)
    ttk.Button(queue,text=f"Đối soát ({len(s['payments'])})",command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=4)
    def services():
        view.service_order_filters = {'status': 'open'}
        view._on_nav('service_orders')
    ttk.Button(queue,text=f"Dịch vụ chưa hoàn thành ({len(s['services'])})",style='Accent.TButton',
               command=services).pack(side='right',padx=4)
    panel=tk.Frame(view.body,bg=WHITE,padx=10,pady=8,highlightbackground=EDGE,highlightthickness=1);panel.pack(fill='both',expand=True)
    tabs=ttk.Notebook(panel);tabs.pack(fill='both',expand=True)
    for label,key in [('Khách chờ nhận','arrivals'),('Khách đến hạn trả','departures'),('Đơn chờ xác nhận','pending')]:
        tab=ttk.Frame(tabs,padding=5);tabs.add(tab,text=f'{label} ({len(s[key])})');ttk.Button(tab,text='Mở danh sách xử lý',command=lambda k=key:open_booking(view,k)).pack(anchor='w')
        tree=add_tree(tab,COLS,s[key],height=5)
        def open_row(event,t=tree,k=key):
            iid=t.identify_row(event.y)
            if iid:view._desk_selected=iid;open_booking(view,k)
        tree.bind('<Double-1>',open_row)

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
    actionbar=ttk.Frame(panel);actionbar.pack(side='bottom',fill='x',pady=(8,0))
    table=tk.Frame(panel,bg=WHITE);table.pack(fill='both',expand=True)
    hint=ttk.Label(actionbar,text='Chọn một đơn để xử lý.');hint.pack(side='left')
    action_buttons=ttk.Frame(actionbar);action_buttons.pack(side='right')
    def selected():return view._chosen()
    def payment_action(r):
        if r.get('online_payment') and r.get('online_payment_state') != 'verified':
            return ('Chờ VNPay · Chi tiết', details)
        return ('Thu đủ tiền phòng', view._booking_deposit)
    def has_due(r):
        return Decimal(str(r.get('room_payment_due', '0'))) > 0
    def transition(status,label):
        r=selected()
        prompt=f"{label} cho đơn {r['code']} – phòng {r['room']}?"
        if status in ('cancelled','no_show'):
            policy=view.c.suggest_refund(r['id'])
            prompt+='\n'+policy['policy']+'\nKhông hoàn tiền do khách hủy hoặc không đến.'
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
            if not messagebox.askyesno('Trả phòng sớm','Khách trả trước lịch. Tiền phòng theo đơn giữ nguyên, không hoàn lại. Tiếp tục?',parent=view):return
            view.c.prepare_early_checkout(r['id'])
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
        r=selected();view._desk_selected=str(r['id']);status=r['status']
        dialog = tk.Toplevel(view)
        dialog.title(f"Thao tác đặt phòng · {r['code']}")
        dialog.configure(bg=WHITE)
        parent = view.winfo_toplevel()
        dialog.transient(parent)
        header = tk.Frame(dialog, bg=PANEL_TINT, padx=22, pady=14, highlightbackground=EDGE, highlightthickness=1)
        header.pack(fill='x')
        status_bg, status_fg = {
            'pending': (WARNING_TINT, WARNING),
            'confirmed': (SUCCESS_TINT, SUCCESS),
            'cancelled': (DANGER_TINT, DANGER),
            'expired': (DANGER_TINT, DANGER),
        }.get(status, (WHITE, ACCENT))
        tk.Label(header, text=pretty(status), bg=status_bg, fg=status_fg, font=(SEMIBOLD, 10),
                 padx=10, pady=6).pack(side='right', anchor='n', padx=(10, 0))
        text(header, f"Phòng {r['room']}", 20, NAVY, PANEL_TINT, 'bold',
             wraplength=390, justify='left').pack(anchor='w')
        text(header, f"{r['customer']}  ·  {r['code']}", 10, MUTED, PANEL_TINT,
             wraplength=390, justify='left').pack(anchor='w', pady=(4, 0))
        footer = ttk.Frame(dialog, padding=(24, 8, 24, 14))
        footer.pack(side='bottom', fill='x')
        actions = ttk.Frame(dialog, padding=(20, 12))
        actions.pack(fill='both', expand=True)
        actions.columnconfigure((0, 1), weight=1, uniform='action')
        buttons=[('Chi tiết',details)]
        if status=='pending':buttons += [payment_action(r),('Hủy đơn',lambda:transition('cancelled','Hủy đặt phòng'))]
        elif status=='confirmed':buttons += [payment_action(r) if has_due(r) else ('Nhận phòng',lambda:transition('checked_in','Nhận phòng')),('Đổi ngày',view._reschedule_booking),('Không đến',lambda:transition('no_show','Đánh dấu không đến')),('Hủy đơn',lambda:transition('cancelled','Hủy đặt phòng'))]
        elif status=='checked_in':buttons += [('Trả phòng',checkout),('Chi phí',view._booking_service_details),('Chuyển phòng',view._transfer_booking_room),('Gia hạn',view._reschedule_booking)]
        def run(callback):
            dialog.destroy()
            view._safe(callback)
        for index, (label, callback) in enumerate(buttons):
            if label in ('Nhận phòng', 'Trả phòng', 'Xác nhận'):
                style = 'Accent.TButton'
            else:
                style = 'Danger.TButton' if label == 'Hủy đơn' else 'TButton'
            ttk.Button(actions, text=label, style=style, padding=10,
                       command=lambda cb=callback: run(cb)).grid(
                           row=index//2, column=index%2, sticky='ew', padx=4, pady=4)
        ttk.Button(footer, text='Đóng', command=dialog.destroy).pack(side='right')
        dialog.bind('<Escape>', lambda _: dialog.destroy())
        center_dialog(dialog, width=640)
        dialog.grab_set()
        dialog.focus_set()

    def click_booking(event):
        tree = event.widget
        iid = tree.identify_row(event.y)
        if iid and tree.identify_region(event.x, event.y) in ('tree', 'cell'):
            tree.selection_set(iid)
            tree.focus(iid)
            view._safe(open_actions)

    def update_actions(_event=None):
        for w in action_buttons.winfo_children():w.destroy()
        if not view.tree or not view.tree.selection():
            hint.configure(text='Chọn một đơn để xử lý.');return
        r=selected();view._desk_selected=str(r['id']);hint.configure(text=f"{r['code']} · {pretty(r['status'])}")
        ttk.Button(action_buttons,text='Chi tiết',command=lambda:view._safe(details)).pack(side='left',padx=3)
        primary={'pending':payment_action(r), 'confirmed':payment_action(r) if has_due(r) else ('Nhận phòng',lambda:transition('checked_in','Nhận phòng')), 'checked_in':('Trả phòng',checkout)}.get(r['status'])
        if primary:ttk.Button(action_buttons,text=primary[0],style='Accent.TButton',command=lambda:view._safe(primary[1])).pack(side='left',padx=3)
        ttk.Button(action_buttons,text='Thao tác khác',command=lambda:view._safe(open_actions)).pack(side='left',padx=3)

    def load():
        key=FILTERS[kind.get()];view._desk_filter=key;view._desk_query=query.get();today=hotel_today().isoformat();needle=plain(query.get()).strip()
        rows=[dict(r,status=r.get('effective_status',r['status'])) for r in view.c.table('bookings')]
        def match(r):
            status=r['status'];matches=key=='all' or key==status or (key=='arrivals' and status=='confirmed' and r['checkin']<=today) or (key=='departures' and status=='checked_in' and r['checkout']<=today)
            return matches and (not needle or any(needle in plain(r.get(k,'')) for k in ('code','customer','room','phone')))
        view.rows=[r for r in rows if match(r)]
        for w in table.winfo_children():w.destroy()
        view.tree=add_tree(table,COLS,view.rows,height=10)
        view.tree.bind('<Double-Button-1>', click_booking)
        view.tree.bind('<<TreeviewSelect>>', update_actions)
        view.tree.bind('<Return>', lambda _: view._safe(open_actions))
        note.configure(text=f'{len(view.rows)} đơn • Tìm theo mã, tên, số điện thoại hoặc phòng')
        iid=getattr(view,'_desk_selected','');
        if iid and view.tree.exists(iid):view.tree.selection_set(iid);view.tree.see(iid)
        update_actions()
    entry.bind('<Return>',lambda e:view._safe(load));kind.trace_add('write',lambda *_:view._safe(load))
    ttk.Button(panel,text='Nghiệp vụ bổ sung (thu tiền, ưu đãi...)',command=more).pack(anchor='w',pady=(6,0));load()
