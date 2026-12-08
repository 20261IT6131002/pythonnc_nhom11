"""Admin-only workspace. All business data comes from DesktopController."""
import tkinter as tk
from tkinter import ttk
from hotel.models.common import hotel_today
from hotel.views.components.sidebar import SidebarPageButton
from hotel.views.components.widget_helpers import add_tree
from hotel.views.operations_theme import (ACCENT, BACKGROUND, EDGE, FONT, MUTED, NAVY, PANEL_TINT,
                                          SEMIBOLD, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, text)

GROUPS = [
    ('Tổng quan', [('dashboard','Tổng quan')]),
    ('Đặt phòng & lưu trú', [('bookings','Danh sách đặt phòng'),('calendar','Lịch phòng'),('staying','Khách đang lưu trú')]),
    ('Phòng & giá', [('rooms','Danh sách phòng'),('types','Loại phòng & giá')]),
    ('Khách hàng', [('customers','Hồ sơ khách hàng'),('links','Duyệt liên kết lịch sử')]),
    ('Dịch vụ & ưu đãi', [('services','Danh mục dịch vụ'),('promotions','Khuyến mãi')]),
    ('Tài chính', [('invoices','Hóa đơn & thanh toán'),('deposits','Tiền đặt cọc'),('refunds','Hoàn tiền'),('reports','Báo cáo tài chính')]),
    ('Quản trị hệ thống', [('users','Tài khoản & nhân viên'),('logs','Nhật ký thao tác'),('settings','Cấu hình khách sạn')]),
    ('Trợ lý quản trị', [('chat','Trợ lý quản trị')]),
]


def build_admin_sidebar(view, app, allowed_tabs):
    left = tk.Frame(view, bg=SIDEBAR, width=238, highlightbackground=EDGE, highlightthickness=1)
    left.pack(side='left', fill='y'); left.pack_propagate(False)
    brand(left, tagline='HOTEL & RESORT').pack(anchor='w', padx=16, pady=(16, 12))
    tk.Frame(left, bg=EDGE, height=1).pack(fill='x', padx=15, pady=(0, 7))
    footer=tk.Frame(left,bg=SIDEBAR); footer.pack(side='bottom',fill='x',pady=8)
    text(footer, 'Không gian quản trị', 9, MUTED, SIDEBAR).pack(anchor='w', padx=18)
    holder=tk.Frame(left,bg=SIDEBAR); holder.pack(fill='both',expand=True)
    canvas=tk.Canvas(holder,bg=SIDEBAR,bd=0,highlightthickness=0)
    scroll=ttk.Scrollbar(holder,orient='vertical',command=canvas.yview)
    scroll.pack(side='right',fill='y'); canvas.pack(side='left',fill='both',expand=True)
    canvas.configure(yscrollcommand=scroll.set)
    menu=tk.Frame(canvas,bg=SIDEBAR); win=canvas.create_window((0,0),window=menu,anchor='nw')
    menu.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width))
    buttons, groups, parents = {}, {}, {}

    def show_group(name):
        for label, (head, sub) in groups.items():
            if label == name:
                sub.pack(fill='x', after=head, pady=(0, 4))
                head.configure(text=f'▾  {label}', bg=SIDEBAR_HOVER)
            else:
                sub.pack_forget()
                head.configure(text=f'▸  {label}', bg=BACKGROUND)

    def toggle_group(name):
        sub = groups[name][1]
        show_group(None if sub.winfo_manager() else name)

    for label, items in GROUPS:
        items = [(key, caption) for key, caption in items if key in allowed_tabs]
        if not items:
            continue
        if len(items) == 1:
            key, caption = items[0]
            button = SidebarPageButton(menu, caption, lambda k=key: view._on_nav(k))
            button.pack(fill='x', padx=8, pady=3)
            buttons[key] = button
            continue
        head = tk.Button(menu, text=f'▸  {label}', command=lambda name=label: toggle_group(name),
                         bg=BACKGROUND, fg=NAVY, activebackground=SIDEBAR_HOVER, activeforeground=NAVY,
                         font=(SEMIBOLD, 10, 'bold'), relief='flat', bd=0,
                         highlightthickness=1, highlightbackground=EDGE, highlightcolor=ACCENT,
                         anchor='w', padx=12, pady=7, cursor='hand2', takefocus=True)
        head.bind('<Return>', lambda _event, button=head: button.invoke())
        head.pack(fill='x', padx=8, pady=3)
        sub = tk.Frame(menu, bg=SIDEBAR)
        groups[label] = head, sub
        for key, caption in items:
            button = SidebarPageButton(sub, caption, lambda k=key: view._on_nav(k), nested=True)
            button.pack(fill='x', padx=(20, 8), pady=(0, 4))
            buttons[key] = button
            parents[key] = label

    def sync(tab):
        show_group(parents.get(tab))
    view._admin_nav_sync=sync
    def wheel(e):
        delta=getattr(e,'delta',0)
        canvas.yview_scroll(-2 if getattr(e,'num',0)==4 or delta>0 else 2,'units')
    def bind(w):
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'): w.bind(event,wheel)
        for child in w.winfo_children(): bind(child)
    bind(canvas)
    return buttons


def admin_dashboard(view):
    s=view.c.admin_overview()
    head=tk.Frame(view.body,bg=BACKGROUND); head.pack(fill='x',pady=(0,8))
    text(head,'Hôm nay · '+hotel_today().strftime('%d/%m/%Y'),11,MUTED,BACKGROUND,'bold').pack(side='left')
    ttk.Button(head,text='Làm mới',command=lambda:view._safe(lambda:view.render('dashboard'))).pack(side='right')
    ttk.Button(head,text=f"Đối soát online ({s['payment_queue']})",style='Accent.TButton',
               command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=6)
    cards=tk.Frame(view.body,bg=BACKGROUND); cards.pack(fill='x',pady=(0,8))
    data = [
        ('Phòng kinh doanh', s['rooms'], 'Phòng đang hoạt động', 'rooms'),
        ('Phòng có khách', s['occupied'], 'Đã nhận, chưa trả', 'staying'),
        ('Tỷ lệ lấp đầy', s['occupancy'], f"{s['occupied']}/{s['rooms']} phòng có khách", 'calendar'),
        ('Thực thu thuần', s['net'], 'Thu trừ hoàn tiền hôm nay', 'reports'),
    ]
    for i,(label,value,note,tab) in enumerate(data):
        cell=tk.Frame(cards,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=7)
        cell.grid(row=0,column=i,sticky='nsew',padx=3); cards.grid_columnconfigure(i,weight=1,uniform='metric')
        text(cell,label,9,MUTED,WHITE,'bold').pack(anchor='w')
        text(cell,str(value),19,NAVY,WHITE,'bold').pack(anchor='w',pady=(1, 1))
        text(cell,note,8,MUTED,WHITE).pack(anchor='w')
        ttk.Button(cell,text='Xem chi tiết',padding=(8, 3),
                   command=lambda k=tab:view._on_nav(k)).pack(anchor='w',pady=(5,0))
        if tab == 'calendar':
            bar = tk.Canvas(cell, height=5, width=1, bg=SIDEBAR_HOVER, highlightthickness=0)
            bar.pack(fill='x', pady=(6, 0))
            fill = bar.create_rectangle(0, 0, 0, 5, fill=ACCENT, outline='')
            ratio = min(1, s['occupied'] / s['rooms']) if s['rooms'] else 0
            bar.bind('<Configure>', lambda event: bar.coords(fill, 0, 0, event.width * ratio, 5))
    band=tk.Frame(view.body,bg=PANEL_TINT,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=6); band.pack(fill='x',pady=(0,8))
    text(band,'Cần theo dõi hôm nay',12,NAVY,PANEL_TINT,'bold').pack(anchor='w')
    line=tk.Frame(band,bg=PANEL_TINT); line.pack(fill='x',pady=(5,0))
    for i,(label,value,key) in enumerate([('Dự kiến nhận phòng',s['arrivals'],'arrivals'),('Đến hạn trả phòng',s['departures'],'departures'),('Đơn chờ xác nhận',s['pending'],'pending')]):
        b=ttk.Button(line,text=f'{label}: {value}',padding=(8, 3),command=lambda k=key:open_bookings(view,k))
        b.grid(row=0,column=i,padx=3,sticky='ew'); line.grid_columnconfigure(i,weight=1)
    panel=tk.Frame(view.body,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=10); panel.pack(fill='both',expand=True)
    top=tk.Frame(panel,bg=WHITE); top.pack(fill='x')
    text(top,'Đặt phòng gần đây',12,NAVY,WHITE,'bold').pack(side='left')
    ttk.Button(top,text='Xem tất cả',padding=(9, 4),command=lambda:open_bookings(view,'all')).pack(side='right')
    add_tree(panel,[('code','Mã đặt',155),('customer','Khách hàng',175),('room','Phòng',80),('status','Trạng thái',155)],s['recent'],height=6)


def open_bookings(view, key):
    view._admin_booking_filter=key
    view._on_nav('bookings')


def admin_bookings(view):
    # Keep operational fallback explicit; the original screens still enforce business rules.
    panel=tk.Frame(view.body,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=12); panel.pack(fill='both',expand=True)
    filters=ttk.Frame(panel, padding=(0, 0, 0, 4)); filters.pack(fill='x')
    options={'all':'Tất cả','arrivals':'Nhận hôm nay','departures':'Đến hạn trả','pending':'Chờ xác nhận','confirmed':'Đã xác nhận','checked_in':'Đang ở','checked_out':'Đã trả','cancelled':'Đã hủy','expired':'Hết hạn','no_show':'Không đến'}
    inv={v:k for k,v in options.items()}
    kind=tk.StringVar(value=options.get(getattr(view,'_admin_booking_filter','all'),'Tất cả'))
    query=tk.StringVar()
    ttk.Combobox(filters,state='readonly',textvariable=kind,values=list(options.values()),width=18).pack(side='left',padx=(0,8))
    ttk.Label(filters,text='Mã / khách / phòng').pack(side='left',padx=(6,8))
    entry=ttk.Entry(filters,textvariable=query,width=22)
    entry.pack(side='left',padx=(0,8))
    summary=tk.Label(panel,bg=WHITE,fg=MUTED,font=(FONT,9),anchor='w'); summary.pack(fill='x',pady=7)
    actions=ttk.Frame(panel)
    actions.pack(side='bottom',fill='x',pady=(10,0))
    table=tk.Frame(panel,bg=WHITE); table.pack(fill='both',expand=True)
    cols=[('code','Mã đặt',145),('customer','Khách hàng',155),('room','Phòng',65),('checkin','Nhận',100),('checkout','Trả',100),('status','Trạng thái',125),('estimate','Tiền phòng',125)]
    def advanced():
        view._admin_booking_advanced=True; view.render('bookings')
    def load(*_):
        view._admin_booking_filter=inv[kind.get()]
        today=hotel_today().isoformat(); key=inv[kind.get()]; needle=query.get().strip().casefold()
        rows=[dict(r, status=r.get('effective_status',r['status'])) for r in view.c.table('bookings')]
        def match(r):
            status=r['status']
            ok=(key=='all' or (key=='arrivals' and r['checkin']==today and status=='confirmed') or (key=='departures' and r['checkout']<=today and status=='checked_in') or key==status)
            return ok and (not needle or any(needle in str(r.get(c,'')).casefold() for c in ('code','customer','phone','room')))
        view.rows=[r for r in rows if match(r)]
        for c in table.winfo_children(): c.destroy()
        view.tree=add_tree(table,cols,view.rows,height=10)
        summary.configure(text=f'{len(view.rows)} đơn đặt phòng • Lễ tân thực hiện nhận/trả phòng hằng ngày.')
        view.tree.bind('<Double-Button-1>',lambda e:view._safe(details) if view.tree.identify_row(e.y) else None)
    def details():
        from hotel.views.components.booking_detail import staff_detail
        staff_detail(view, view._chosen())
    ttk.Button(filters,text='Lọc',style='Accent.TButton',command=lambda:view._safe(load)).pack(side='left',padx=6)
    entry.bind('<Return>', lambda e:view._safe(load))
    ttk.Button(actions,text='Xem chi tiết đơn đã chọn',command=lambda:view._safe(details)).pack(side='left')
    ttk.Button(actions,text='Nghiệp vụ chi tiết',command=advanced).pack(side='right')
    ttk.Button(actions,text='Đối soát online',command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=(0,8))
    kind.trace_add('write',lambda *_:view._safe(load))
    load()
