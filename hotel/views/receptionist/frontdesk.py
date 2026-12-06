"""Focused front desk UI, delegating writes to existing controllers."""
import tkinter as tk
from tkinter import ttk, messagebox
from hotel.models.common import hotel_today
from hotel.views.components.theme import BACKGROUND, EDGE, FONT, MUTED, NAVY, WHITE, text
from hotel.views.components.widget_helpers import add_tree, pretty
from hotel.services.admin_intents import plain

COLS=[('code','Mã đặt phòng',135),('customer','Khách hàng',165),('room','Phòng',65),('checkin','Ngày nhận',100),('checkout','Ngày trả',100),('status','Trạng thái',125)]
FILTERS={'Tất cả':'all','Chờ nhận phòng':'arrivals','Đến hạn trả phòng':'departures','Đang lưu trú':'checked_in','Chờ xác nhận':'pending','Đã xác nhận':'confirmed','Đã trả phòng':'checked_out','Đã hủy':'cancelled','Hết hạn':'expired'}

def open_booking(view,key='all'):
    view._desk_query='';view._desk_filter=key;view._on_nav('bookings')

def dashboard(view):
    s=view.c.frontdesk_overview()
    top=tk.Frame(view.body,bg=BACKGROUND);top.pack(fill='x',pady=(0,8))
    text(top,hotel_today().strftime('%d/%m/%Y'),12,NAVY,BACKGROUND,'bold').pack(side='left')
    ttk.Button(top,text='Làm mới',command=lambda:view._safe(lambda:view.render('dashboard'))).pack(side='right')
    ttk.Button(top,text='+ Đặt phòng mới',style='Accent.TButton',command=lambda:view._safe(view._book)).pack(side='right',padx=8)
    cards=tk.Frame(view.body,bg=BACKGROUND);cards.pack(fill='x',pady=(0,8))
    for i,(label,key,filter_key) in enumerate([('Chờ nhận phòng','arrivals','arrivals'),('Đến hạn trả','departures','departures'),('Đang lưu trú','staying','checked_in'),('Chờ xác nhận','pending','pending')]):
        cell=tk.Frame(cards,bg=WHITE,padx=10,pady=8,highlightbackground=EDGE,highlightthickness=1);cell.grid(row=0,column=i,sticky='nsew',padx=3);cards.columnconfigure(i,weight=1,uniform='kpi')
        text(cell,label,10,MUTED,WHITE,'bold').pack(anchor='w');text(cell,str(len(s[key])),21,NAVY,WHITE,'bold').pack(anchor='w')
        ttk.Button(cell,text='Xem danh sách',command=lambda k=filter_key:open_booking(view,k)).pack(anchor='w')
    queue=tk.Frame(view.body,bg=WHITE,padx=8,pady=8,highlightbackground=EDGE,highlightthickness=1);queue.pack(fill='x',pady=(0,8))
    text(queue,f"Phòng đang có khách: {s['occupied']}/{s['rooms']}",10,NAVY,WHITE,'bold').pack(side='left',padx=4)
    ttk.Button(queue,text=f"Đối soát ({len(s['payments'])})",command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=4)
    def services():
        view.service_order_filters={'status':'pending'};view._on_nav('service_orders')
    ttk.Button(queue,text=f"Dịch vụ chờ ({len(s['services'])})",command=services).pack(side='right',padx=4)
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
    ttk.Combobox(top,textvariable=kind,values=list(FILTERS),state='readonly',width=20).pack(side='left',padx=(0,6))
    entry=ttk.Entry(top,textvariable=query,width=17);entry.pack(side='left',padx=4)
    ttk.Button(top,text='Tìm',command=lambda:view._safe(load)).pack(side='left')
    ttk.Button(top,text='+ Đặt phòng',style='Accent.TButton',command=lambda:view._safe(view._book)).pack(side='right')
    ttk.Button(top,text='Đối soát',command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=6)
    note=tk.Label(panel,bg=WHITE,fg=MUTED,anchor='w',font=(FONT,9));note.pack(fill='x',pady=5)
    actions=ttk.Frame(panel);actions.pack(fill='x')
    table=tk.Frame(panel,bg=WHITE);table.pack(fill='both',expand=True)
    def selected():return view._chosen()
    def transition(status,label):
        r=selected()
        prompt=f"{label} cho đơn {r['code']} – phòng {r['room']}?"
        if status=='checked_in':prompt+='\nBạn đã đối chiếu danh tính khách và xác nhận phòng sẵn sàng bàn giao?'
        if not messagebox.askyesno(label,prompt,parent=view):return
        view.c.set_booking_status(r['id'],status,enforce_schedule=True);view._done(f'{label} thành công.')
    def checkout():
        r=selected();info=view.c.lookup(r['code'],r['phone'])
        if r['checkout'] > hotel_today().isoformat():
            raise ValueError('Chưa đến ngày trả phòng đã đặt. Vui lòng xử lý điều chỉnh lịch trước.')
        if not info['has_invoice']:
            if not messagebox.askyesno('Chốt hóa đơn',f"Chốt hóa đơn cho {r['code']}? Hãy kiểm tra dịch vụ phát sinh trước.",parent=view):return
            view.c.make_invoice(r['id']);info=view.c.lookup(r['code'],r['phone'])
        if info['payment_status']!='Đã thanh toán đủ':
            if messagebox.askyesno('Thanh toán',f"Đơn còn phải thu {info['due']}. Mở hóa đơn để thu tiền?",parent=view):
                view._desk_invoice_id=info['invoice_id'];view._on_nav('invoices')
            return
        transition('checked_out','Trả phòng')
    def details():
        r=selected();info=view.c.lookup(r['code'],r['phone']);messagebox.showinfo('Chi tiết đặt phòng',f"{r['code']} · Phòng {r['room']}\nKhách: {r['customer']}\nSĐT: {r['phone']}\nNhận: {r['checkin']}\nTrả: {r['checkout']}\nTrạng thái: {pretty(r['status'])}\n{info['payment_status']}",parent=view)
    def more():
        view._desk_advanced=True;view.render('bookings')
    def update_actions(*_):
        for w in actions.winfo_children():w.destroy()
        if not view.tree.selection():return
        r=selected();view._desk_selected=str(r['id']);status=r['status']
        buttons=[('Chi tiết',details)]
        if status=='pending':buttons += [('Xác nhận',lambda:transition('confirmed','Xác nhận đặt phòng')),('Hủy đơn',lambda:transition('cancelled','Hủy đặt phòng'))]
        elif status=='confirmed':buttons += [('Nhận phòng',lambda:transition('checked_in','Nhận phòng')),('Người lưu trú',view._booking_guests),('Hủy đơn',lambda:transition('cancelled','Hủy đặt phòng'))]
        elif status=='checked_in':buttons += [('Trả phòng',checkout),('Thêm dịch vụ',view._usage),('Chi phí',view._booking_service_details),('Người lưu trú',view._booking_guests)]
        for i,(label,callback) in enumerate(buttons):ttk.Button(actions,text=label,style='Accent.TButton' if i==1 else 'TButton',command=lambda cb=callback:view._safe(cb)).pack(side='left',padx=(0,4))
    def load():
        key=FILTERS[kind.get()];view._desk_filter=key;view._desk_query=query.get();today=hotel_today().isoformat();needle=plain(query.get()).strip()
        rows=[dict(r,status=r.get('effective_status',r['status'])) for r in view.c.table('bookings')]
        def match(r):
            status=r['status'];matches=key=='all' or key==status or (key=='arrivals' and status=='confirmed' and r['checkin']<=today) or (key=='departures' and status=='checked_in' and r['checkout']<=today)
            return matches and (not needle or any(needle in plain(r.get(k,'')) for k in ('code','customer','room','phone')))
        view.rows=[r for r in rows if match(r)]
        for w in table.winfo_children():w.destroy()
        view.tree=add_tree(table,COLS,view.rows,height=10);view.tree.bind('<<TreeviewSelect>>',update_actions);view.tree.bind('<Double-1>',lambda e:view._safe(details) if view.tree.identify_row(e.y) else None)
        note.configure(text=f'{len(view.rows)} đơn • Tìm theo mã, tên, số điện thoại hoặc phòng')
        iid=getattr(view,'_desk_selected','');
        if iid and view.tree.exists(iid):view.tree.selection_set(iid);view.tree.see(iid)
        update_actions()
    entry.bind('<Return>',lambda e:view._safe(load));kind.trace_add('write',lambda *_:view._safe(load))
    ttk.Button(panel,text='Nghiệp vụ bổ sung (cọc, ưu đãi, hoàn tiền...)',command=more).pack(anchor='w',pady=(6,0));load()
