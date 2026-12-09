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
    from hotel.views.admin.modern_workspace import admin_sidebar
    return admin_sidebar(view, app, allowed_tabs)


def admin_dashboard(view):
    from hotel.views.admin.modern_workspace import admin_dashboard as modern_dashboard
    return modern_dashboard(view)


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
