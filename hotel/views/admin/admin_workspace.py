"""Admin-only workspace. All business data comes from DesktopController."""
import tkinter as tk
from tkinter import ttk
from datetime import date
from hotel.models.common import hotel_today
from hotel.views.components.theme import BACKGROUND, EDGE, FONT, MUTED, NAVY, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, text
from hotel.views.components.widget_helpers import add_tree

GROUPS = [
    ('Tổng quan', [('dashboard','Tổng quan')]),
    ('Đặt phòng & lưu trú', [('bookings','Danh sách đặt phòng'),('calendar','Lịch phòng'),('staying','Khách đang lưu trú')]),
    ('Phòng & giá', [('rooms','Danh sách phòng'),('types','Loại phòng & giá')]),
    ('Khách hàng', [('customers','Hồ sơ khách hàng'),('links','Duyệt liên kết lịch sử')]),
    ('Dịch vụ & ưu đãi', [('services','Danh mục dịch vụ'),('service_orders','Yêu cầu dịch vụ'),('promotions','Khuyến mãi')]),
    ('Tài chính', [('invoices','Hóa đơn & thanh toán'),('deposits','Tiền đặt cọc'),('refunds','Hoàn tiền'),('reports','Báo cáo tài chính')]),
    ('Quản trị hệ thống', [('users','Tài khoản & nhân viên'),('logs','Nhật ký thao tác'),('settings','Cấu hình khách sạn')]),
    ('Trợ lý quản trị', [('chat','Trợ lý quản trị')]),
]


def build_admin_sidebar(view, app, allowed_tabs):
    left = tk.Frame(view, bg=SIDEBAR, width=238)
    left.pack(side='left', fill='y'); left.pack_propagate(False)
    brand(left,on_dark=True).pack(anchor='w',padx=16,pady=(16,12))
    tk.Frame(left,bg='#40576a',height=1).pack(fill='x',padx=15,pady=(0,7))
    footer=tk.Frame(left,bg=SIDEBAR); footer.pack(side='bottom',fill='x',pady=8)
    tk.Label(footer,text='Không gian quản trị',fg='#a8bfce',bg=SIDEBAR,font=(FONT,9)).pack(anchor='w',padx=18)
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
        for label,(head,sub) in groups.items():
            if label==name:
                sub.pack(fill='x',after=head); head.configure(text='▾  '+label)
            else:
                sub.pack_forget(); head.configure(text='▸  '+label)
    for label, items in GROUPS:
        items=[(k,t) for k,t in items if k in allowed_tabs]
        if not items: continue
        if len(items)==1:
            key,caption=items[0]
            b=tk.Button(menu,text=caption,command=lambda k=key:view._on_nav(k),bg=SIDEBAR,fg='#c3d4e2',activebackground=SIDEBAR_HOVER,activeforeground=WHITE,bd=0,anchor='w',font=(FONT,10,'bold'),padx=14,pady=9,cursor='hand2')
            b.pack(fill='x',padx=7,pady=1); buttons[key]=b
            continue
        head=tk.Button(menu,text='▸  '+label,command=lambda name=label:show_group(name),bg=SIDEBAR,fg=WHITE,activebackground=SIDEBAR_HOVER,activeforeground=WHITE,bd=0,anchor='w',font=(FONT,10,'bold'),padx=14,pady=9,cursor='hand2')
        head.pack(fill='x',padx=7,pady=1)
        sub=tk.Frame(menu,bg=SIDEBAR); groups[label]=(head,sub)
        for key,caption in items:
            b=tk.Button(sub,text=caption,command=lambda k=key:view._on_nav(k),bg=SIDEBAR,fg='#c3d4e2',activebackground=SIDEBAR_HOVER,activeforeground=WHITE,bd=0,anchor='w',font=(FONT,9),padx=24,pady=7,cursor='hand2')
            b.pack(fill='x',padx=7); buttons[key]=b; parents[key]=label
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
    text(head,'Hôm nay · '+hotel_today().strftime('%d/%m/%Y'),11,NAVY,BACKGROUND,'bold').pack(side='left')
    ttk.Button(head,text='Làm mới',command=lambda:view._safe(lambda:view.render('dashboard'))).pack(side='right')
    ttk.Button(head,text=f"Đối soát online ({s['payment_queue']})",command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=6)
    cards=tk.Frame(view.body,bg=BACKGROUND); cards.pack(fill='x',pady=(0,12))
    data=[('Phòng kinh doanh',s['rooms'],'Phòng đang hoạt động','rooms'),('Phòng có khách',s['occupied'],'Đã nhận, chưa trả','staying'),('Tỷ lệ lấp đầy',s['occupancy'],'Tại thời điểm hiện tại','calendar'),('Thực thu thuần',s['net'],'Thu trừ hoàn tiền hôm nay','reports')]
    for i,(label,value,note,tab) in enumerate(data):
        cell=tk.Frame(cards,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=10)
        cell.grid(row=0,column=i,sticky='nsew',padx=3); cards.grid_columnconfigure(i,weight=1,uniform='metric')
        text(cell,label,9,MUTED,WHITE,'bold').pack(anchor='w')
        text(cell,str(value),17,NAVY,WHITE,'bold').pack(anchor='w',pady=5)
        text(cell,note,8,MUTED,WHITE).pack(anchor='w')
        tk.Button(cell,text='Xem chi tiết ›',command=lambda k=tab:view._on_nav(k),bg=WHITE,fg='#245c86',bd=0,font=(FONT,9),cursor='hand2').pack(anchor='w',pady=(5,0))
    band=tk.Frame(view.body,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=9); band.pack(fill='x',pady=(0,12))
    text(band,'Cần theo dõi hôm nay',12,NAVY,WHITE,'bold').pack(anchor='w')
    line=tk.Frame(band,bg=WHITE); line.pack(fill='x',pady=(5,0))
    for i,(label,value,key) in enumerate([('Dự kiến nhận phòng',s['arrivals'],'arrivals'),('Đến hạn trả phòng',s['departures'],'departures'),('Đơn chờ xác nhận',s['pending'],'pending')]):
        b=tk.Button(line,text=f'{label}: {value}',command=lambda k=key:open_bookings(view,k),bg='#edf3f8',fg=NAVY,bd=0,font=(FONT,10,'bold'),pady=9,cursor='hand2')
        b.grid(row=0,column=i,padx=3,sticky='ew'); line.grid_columnconfigure(i,weight=1)
    occupancy=tk.Frame(view.body,bg=WHITE,padx=12,pady=7,highlightbackground=EDGE,highlightthickness=1);occupancy.pack(fill='x',pady=(0,8))
    text(occupancy,f"Công suất hiện tại: {s['occupied']}/{s['rooms']} phòng có khách",10,NAVY,WHITE,'bold').pack(side='left')
    bar=tk.Canvas(occupancy,height=14,width=220,bg=WHITE,highlightthickness=0);bar.pack(side='right',fill='x',expand=True,padx=(16,0))
    def draw_bar(event):
        bar.delete('all');bar.create_rectangle(0,1,event.width,13,fill='#e0ebe6',outline='')
        if s['rooms'] and s['occupied']:bar.create_rectangle(0,1,event.width*min(1,s['occupied']/s['rooms']),13,fill='#285d83',outline='')
    bar.bind('<Configure>',draw_bar)
    panel=tk.Frame(view.body,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=10); panel.pack(fill='both',expand=True)
    top=tk.Frame(panel,bg=WHITE); top.pack(fill='x')
    text(top,'Đặt phòng gần đây',12,NAVY,WHITE,'bold').pack(side='left')
    ttk.Button(top,text='Xem tất cả',command=lambda:open_bookings(view,'all')).pack(side='right')
    add_tree(panel,[('code','Mã đặt',155),('customer','Khách hàng',175),('room','Phòng',80),('status','Trạng thái',155)],s['recent'],height=6)


def open_bookings(view, key):
    view._admin_booking_filter=key
    view._on_nav('bookings')


def admin_bookings(view):
    # Keep operational fallback explicit; the original screens still enforce business rules.
    panel=tk.Frame(view.body,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=12,pady=12); panel.pack(fill='both',expand=True)
    filters=tk.Frame(panel,bg=WHITE); filters.pack(fill='x')
    options={'all':'Tất cả','arrivals':'Nhận hôm nay','departures':'Đến hạn trả','pending':'Chờ xác nhận','confirmed':'Đã xác nhận','checked_in':'Đang ở','checked_out':'Đã trả','cancelled':'Đã hủy','expired':'Hết hạn','no_show':'Không đến'}
    inv={v:k for k,v in options.items()}
    kind=tk.StringVar(value=options.get(getattr(view,'_admin_booking_filter','all'),'Tất cả'))
    query=tk.StringVar()
    ttk.Combobox(filters,state='readonly',textvariable=kind,values=list(options.values()),width=18).pack(side='left',padx=(0,8))
    ttk.Entry(filters,textvariable=query,width=16).pack(side='left',padx=(0,8))
    ttk.Label(filters,text='Mã / khách / phòng').pack(side='left')
    ttk.Button(filters,text='Nghiệp vụ chi tiết',command=lambda:advanced()).pack(side='right')
    ttk.Button(filters,text='Đối soát online',command=lambda:view._safe(view._review_online_payment)).pack(side='right',padx=5)
    summary=tk.Label(panel,bg=WHITE,fg=MUTED,font=(FONT,9),anchor='w'); summary.pack(fill='x',pady=7)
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
    ttk.Button(filters,text='Lọc',command=lambda:view._safe(load)).pack(side='left',padx=6)
    entry = next(w for w in filters.winfo_children() if isinstance(w, ttk.Entry))
    entry.bind('<Return>', lambda e:view._safe(load))
    ttk.Button(panel,text='Xem chi tiết đơn đã chọn',command=lambda:view._safe(details)).pack(anchor='w',pady=(8,0))
    kind.trace_add('write',lambda *_:view._safe(load))
    load()
