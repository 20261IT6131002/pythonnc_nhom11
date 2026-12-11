"""Main Tkinter staff view. Widgets call Controller; there are no SQL statements here."""
from __future__ import annotations

from hotel.views.receptionist.dashboard import StaffDashboardMixin
from hotel.views.admin.dashboard import AdminReportsMixin
from hotel.views.admin.settings import AdminSettingsMixin
from hotel.views.screens.rooms import RoomsScreenMixin
from hotel.views.screens.customers import CustomersScreenMixin
from hotel.views.screens.services import ServicesScreenMixin
from hotel.views.screens.bookings import BookingsScreenMixin
from hotel.views.screens.billing import BillingScreenMixin
from hotel.views.screens.admin import AdminScreenMixin
from hotel.views.screens.chat import StaffChatScreenMixin
import tkinter as tk
from tkinter import ttk, messagebox

from hotel.views.operations_theme import (
    BACKGROUND, DEEP, EDGE, GOLD_LIGHT, INK, MUTED, NAVY, SEMIBOLD, WHITE,
    install_staff_theme, restore_staff_theme, text,
)
from hotel.views.components.widget_helpers import add_tree, error, success
from hotel.views.components.sidebar import build_sidebar
from hotel.views.components.notifications import open_center
from hotel.views.pages import PAGE_DESCRIPTIONS, TABLE_COLUMNS, TAB_NAMES


class _ActionBar(ttk.Frame):
    """Keep all table actions reachable as the workspace gets narrower."""

    def __init__(self, parent):
        super().__init__(parent)
        self.buttons = []
        self.bind('<Configure>', self._arrange)

    def add(self, button):
        self.buttons.append(button)
        self._arrange()

    def _arrange(self, _event=None):
        available = self.winfo_width()
        if available <= 1 or not self.buttons:
            return
        x = y = line_height = 0
        for button in self.buttons:
            width, height = button.winfo_reqwidth(), button.winfo_reqheight()
            if x and x + width > available:
                x, y, line_height = 0, y + line_height + 6, 0
            button.place(x=x, y=y, width=min(width, available), height=height)
            x += width + 8
            line_height = max(line_height, height)
        wanted = y + line_height
        if int(self.cget('height')) != wanted:
            self.configure(height=wanted)


class StaffView(StaffDashboardMixin, AdminReportsMixin, AdminSettingsMixin, RoomsScreenMixin,
                CustomersScreenMixin, ServicesScreenMixin, BookingsScreenMixin,
                BillingScreenMixin, AdminScreenMixin, StaffChatScreenMixin, tk.Frame):
    def __init__(self, parent, controller, app):
        super().__init__(parent, bg=BACKGROUND)
        self._previous_theme = install_staff_theme(self)
        self.c, self.app = controller, app
        self.admin = controller.user['role'] == 'admin'
        self.account_kind = 'staff'
        self.current_tab = 'dashboard'
        self._page_back_stack = []
        self._current_page_callback = None
        hidden_tabs = ('service_orders', 'links', 'refunds') if self.admin else ('reports', 'users', 'links', 'logs', 'settings', 'refunds', 'notifications')
        self.tabs = [name for name in TAB_NAMES if name not in hidden_tabs and (name != 'walkin_booking' or not self.admin)]
        self.nav_buttons = build_sidebar(self, app, self.tabs)

        main = tk.Frame(self, bg=BACKGROUND)
        main.pack(side='left', fill='both', expand=True)
        self._staff_header(main)
        self.body = ttk.Frame(main, padding=(18, 12), style='Page.TFrame')
        self.body.pack(fill='both', expand=True)
        self.tree = None
        self.rows = []
        self.render('dashboard')
        self._p1_poll_job=self.after(10000,self._p1_poll)

    def _p1_poll(self):
        try:
            self._refresh_admin_notice_badge()
            # Never rebuild a form or interrupt a modal dialog.
            if self.grab_current() is None and getattr(self,'_task_refresh',None):
                self._task_refresh()
        except Exception:
            pass  # transient connection loss; keep current screen
        finally:
            if self.winfo_exists():self._p1_poll_job=self.after(10000,self._p1_poll)

    def destroy(self):
        if getattr(self,'_p1_poll_job',None):self.after_cancel(self._p1_poll_job)
        restore_staff_theme(self, self._previous_theme)
        super().destroy()

    def _staff_header(self, parent):
        header = tk.Frame(parent, bg=WHITE, padx=18, pady=10, highlightthickness=1,
                          highlightbackground=EDGE)
        header.pack(fill='x')
        heading = 'Quản trị khách sạn' if self.admin else 'Quầy lễ tân'
        text(header, heading, 14, NAVY, WHITE, 'bold').pack(side='left', padx=(0, 12))
        ttk.Button(header, text='← Quay lại', command=self._go_back).pack(side='left')
        ttk.Button(header, text='Đăng xuất', command=lambda: self._leave_workspace(self.app.show_login),
                   style='Danger.TButton').pack(side='right')
        if not self.admin:
            ttk.Button(header, text='Tài khoản của tôi', command=self.app.account_menu).pack(side='right', padx=8)
        self._notice_button = ttk.Button(header, text='Thông báo', command=(lambda: self._on_nav('notifications')) if self.admin else (lambda: self._safe(lambda: open_center(self, self.c))))
        self._notice_button.pack(side='right', padx=6)
        if self.admin:
            self._refresh_admin_notice_badge()
        name = 'Admin' if self.admin else self.c.user['name']
        caption = name if len(name) <= 24 else f'{name[:23]}…'
        text(header, caption, 10, INK, WHITE, 'bold').pack(side='right', padx=12)

    def _refresh_admin_notice_badge(self, rows=None):
        try:
            if rows is None:
                rows = self.c.notifications()
            unread = sum(not row['read'] for row in rows)
            self._notice_button.configure(text=f'Thông báo ({unread})' if unread else 'Thông báo')
        except Exception:
            self._notice_button.configure(text='Thông báo')

    def _leave_workspace(self, target):
        if messagebox.askyesno('Xác nhận đăng xuất', 'Kết thúc phiên làm việc hiện tại?', parent=self):
            target()

    def _page_heading(self, title, description, *, dashboard=False):
        if dashboard:
            from hotel.views.customer.home import photo_background
            banner = tk.Frame(self.body, bg=DEEP, height=88)
            banner.pack(fill='x', pady=(0, 14))
            banner.pack_propagate(False)
            image = photo_background(banner)
            image.create_text(20, 18, text=title, fill=WHITE, anchor='nw', font=('Georgia', 24))
            subtitle = image.create_text(22, 56, text=description, fill=GOLD_LIGHT, anchor='nw',
                                         font=(SEMIBOLD, 10))
            image.bind('<Configure>', lambda event: image.itemconfigure(subtitle, width=max(1, event.width - 44)),
                       add='+')
            return
        tk.Label(self.body, text=title, font=('Georgia',24), bg=BACKGROUND, fg=NAVY).pack(anchor='w')
        text(self.body, description, 10, MUTED, BACKGROUND, wraplength=740, justify='left').pack(
            anchor='w', pady=(5, 14))

    def _on_nav(self, tab):
        if self.admin:
            self._admin_booking_advanced = False
        if not self.admin:
            self._desk_advanced = False
            if tab == 'bookings' and not hasattr(self, '_desk_filter'):
                self._desk_filter = 'arrivals'
        if tab != self.current_tab:
            self._push_current_page()
            if tab == 'services':
                self.service_category_id = None
        self.current_tab = tab
        self.render(tab)

    def _push_current_page(self):
        if getattr(self,'_returning_page',False):
            return
        callback = self._current_page_callback
        if callback is None:
            previous = self.current_tab
            callback = lambda previous=previous: self.render(previous)
        self._page_back_stack.append(callback)
        self._page_back_stack = self._page_back_stack[-40:]

    def _go_back(self):
        if self._page_back_stack:
            self._returning_page = True
            try: self._page_back_stack.pop()()
            finally: self._returning_page = False
        elif self.current_tab != 'dashboard':
            self.render('dashboard')
        else:
            self.render('dashboard')

    def render(self, tab=None):
        tab = tab or self.current_tab
        if tab not in self.tabs:
            raise PermissionError('Trang không thuộc quyền truy cập.')
        self.current_tab = tab
        self._task_refresh=None
        if self.admin and tab != 'notifications':
            self._refresh_admin_notice_badge()
        if self.admin and hasattr(self, '_admin_nav_sync'):
            self._admin_nav_sync(tab)
        self._current_page_callback = lambda tab=tab: self.render(tab)
        for key, button in self.nav_buttons.items():
            button.set_selected(key == tab)
        for child in self.body.winfo_children():
            child.destroy()
        self.tree, self.rows = None, []
        title = ('Tổng quan khách sạn' if self.admin else 'Công việc hôm nay') if tab == 'dashboard' else TAB_NAMES[tab]
        if self.admin and tab == 'bookings':
            title = 'Đặt phòng & lưu trú'
        elif self.admin and tab == 'chat':
            title = 'Trợ lý quản trị'
        if not self.admin and tab == 'bookings':
            title = 'Nhận phòng / Trả phòng'
        if not self.admin and tab == 'service_orders':
            title = 'Dịch vụ khách lưu trú'
        if not self.admin and tab == 'chat':
            title = 'Trợ lý lễ tân'
        description = PAGE_DESCRIPTIONS[tab]
        if not self.admin and tab == 'bookings': description = 'Tra cứu mã, kiểm tra thanh toán và thực hiện đúng bước nhận hoặc trả phòng.'
        self._page_heading(title, description, dashboard=(tab == 'dashboard' and self.admin))
        try:
            if tab == 'dashboard':
                if self.admin:
                    from hotel.views.admin.admin_workspace import admin_dashboard
                    admin_dashboard(self)
                else:
                    from hotel.views.receptionist.task_workspace import dashboard
                    dashboard(self)
            elif tab == 'bookings' and self.admin and not getattr(self, '_admin_booking_advanced', False):
                from hotel.views.components.admin_bookings_ui import render_admin_bookings
                return render_admin_bookings(self)
            elif tab == 'bookings' and not self.admin and not getattr(self,'_desk_advanced',False):
                from hotel.views.receptionist.task_workspace import bookings
                bookings(self)
            elif tab == 'walkin_booking':
                from hotel.views.receptionist.task_workspace import walkin
                walkin(self)
            elif tab == 'calendar':
                self._calendar()
            elif tab == 'reports':
                self._reports()
            elif tab == 'settings':
                if not self.admin:
                    raise PermissionError('Chức năng chỉ dành cho Admin.')
                self._settings()
            elif tab == 'users':
                if not self.admin:
                    raise PermissionError('Chỉ Admin được quản lý tài khoản.')
                self._accounts_tab()
            elif tab == 'notifications':
                from hotel.views.admin.notifications import render_notifications
                render_notifications(self)
            elif tab == 'chat':
                self._chat()
            elif tab == 'customers':
                self._customers_tab()
            elif tab == 'services':
                self._services_tab()
            elif tab == 'service_orders':
                from hotel.views.receptionist.task_workspace import services
                services(self)
            else:
                self._table_tab(tab)
        except Exception as exc:
            error(self, exc)

    def _button(self, bar, text, callback, primary=False, *, danger=False):
        style = 'Danger.TButton' if danger else ('Accent.TButton' if primary else 'TButton')
        button = ttk.Button(bar, text=text, command=lambda: self._safe(callback), style=style)
        if isinstance(bar, _ActionBar):
            bar.add(button)
        else:
            button.pack(side='left', padx=(0, 8))

    def _safe(self, fn):
        try:
            fn()
        except Exception as exc:
            error(self, exc)

    def _done(self, message='Đã lưu thay đổi.'):
        success(self, message)
        self.render()

    def _chosen(self):
        if not self.tree or not self.tree.selection():
            raise ValueError('Hãy chọn một dòng trong bảng.')
        chosen = self.tree.selection()[0]
        return next(row for row in self.rows if str(row['id']) == chosen)


    def _table_tab(self, tab):
        if self.admin and tab in ('rooms', 'types'):
            from hotel.views.components.room_admin_ui import render_inventory
            return render_inventory(self, tab)
        if tab == 'staying':
            from hotel.views.components.staying_ui import render_staying
            return render_staying(self)
        loaders = {'customers': lambda: self.c.search_customers(getattr(self, 'customer_query', '')),
                   'staying': self.c.staying_customers,
                   'service_orders': lambda: self.c.service_orders(**getattr(self, 'service_order_filters', {}))}
        self.rows = loaders[tab]() if tab in loaders else self.c.table(tab)
        panel = tk.Frame(self.body, bg=WHITE, highlightbackground=EDGE,
                         highlightthickness=1, padx=16, pady=16)
        panel.pack(fill='both', expand=True)
        bar = _ActionBar(panel)
        bar.pack(fill='x', pady=(0, 10))
        self._button(bar, 'Làm mới', lambda: self.render())
        if tab == 'bookings':
            self._button(bar, 'Về danh sách', lambda: self._on_nav('bookings'))
        if tab == 'types' and self.admin:
            self._button(bar, 'Thêm loại phòng', lambda: self._edit_type(False), True)
            self._button(bar, 'Sửa loại phòng', lambda: self._edit_type(True))
            self._button(bar, 'Quản lý ảnh phòng', self._manage_room_images)
            self._button(bar, 'Tiện nghi loại phòng', self._manage_type_amenities)
            self._button(bar, 'Giá ngày thường / cuối tuần / lễ / mùa', self._manage_room_rates)
        elif tab == 'rooms' and self.admin:
            self._button(bar, 'Thêm phòng', lambda: self._edit_room(False), True)
            self._button(bar, 'Sửa phòng', lambda: self._edit_room(True))
            self._button(bar, 'Thêm / xem ảnh loại phòng', self._manage_room_images)
            self._button(bar, 'Tiện nghi loại phòng', self._manage_type_amenities)
            self._button(bar, 'Xem ảnh phòng', self._preview_room_image)
            self._button(bar, 'Sơ đồ phòng theo ngày', self._room_map_page)
            self._button(bar, 'Mở / ngừng phòng', lambda: self._toggle('room'))
        elif tab == 'rooms':
            self._button(bar, 'Sơ đồ phòng theo ngày', self._room_map_page, True)
            self._button(bar, 'Tìm phòng trống', self._available_rooms_page)
        elif tab == 'customers':
            self._button(bar, 'Thêm khách', lambda: self._edit_customer(False), True)
            self._button(bar, 'Sửa hồ sơ', lambda: self._edit_customer(True))
            self._button(bar, 'Lịch sử khách', self._customer_history)
        elif tab == 'bookings':
            self._button(bar, 'Đặt phòng mới', self._book, True)
            self._button(bar, 'Tìm phòng trống', self._available_rooms_page)
            self._button(bar, 'Thu đủ tiền phòng', self._booking_deposit)
            self._button(bar, 'Nhận phòng', lambda: self._booking_transition('checked_in'))
            self._button(bar, 'Trả phòng', lambda: self._booking_transition('checked_out'))
            self._button(bar, 'Đổi ngày / gia hạn', self._reschedule_booking)
            self._button(bar, 'Đổi phòng', self._transfer_booking_room)
            self._button(bar, 'Khách không đến', self._mark_no_show)
            self._button(bar, 'Thao tác khác', self._status)
            self._button(bar, 'Chốt hóa đơn', self._invoice)
            extra = _ActionBar(panel)
            extra.pack(fill='x', pady=(0, 8))
            self._button(extra, 'Người lưu trú', self._booking_guests)
            self._button(extra, 'Thu tiền phòng', self._booking_deposit)
        elif tab == 'staying':
            self._button(bar, 'Danh sách người lưu trú', self._booking_guests, True)
            self._button(bar, 'Dịch vụ & chi phí', self._booking_service_details)
        elif tab == 'service_orders':
            self._button(bar, 'Tạo yêu cầu', self._request_service, True)
            self._button(bar, 'Xác nhận', lambda: self._service_order_status('confirmed'))
            self._button(bar, 'Thu đủ tiền', self._collect_service_payment)
            self._button(bar, 'Bắt đầu phục vụ', lambda: self._service_order_status('in_progress'))
            self._button(bar, 'Hoàn thành', lambda: self._service_order_status('completed'))
            self._button(bar, 'Hủy yêu cầu', lambda: self._service_order_status('cancelled'), danger=True)
            self._button(bar, 'Chi tiết theo đơn', lambda: self._booking_service_details(True))
            ttk.Label(panel, text=f'Đang hiển thị {len(self.rows)} yêu cầu, tối đa 500 dòng theo bộ lọc.').pack(
                side='bottom', anchor='w', pady=(6, 0))
        elif tab == 'deposits':
            self._button(bar, 'Thu đủ tiền phòng', self._record_deposit, True)
            self._button(bar, 'Xuất phiếu thu PDF', self._deposit_pdf)
            self._button(bar, 'Gửi email phiếu thu', self._deposit_email)
        elif tab == 'invoices':
            self._button(bar, 'Ghi nhận thanh toán', self._payment, True)
            self._button(bar, 'Xuất hóa đơn PDF', self._invoice_pdf)
            self._button(bar, 'Gửi hóa đơn Email', self._invoice_email)
            self._button(bar, 'Chi tiết hóa đơn', self._invoice_details)
            if not self.admin:
                extra = ttk.Frame(panel); extra.pack(fill='x', pady=(0, 6))
                def back_to_booking():
                    code = self._chosen()['code']
                    match = next((r for r in self.c.table('bookings') if r['code']==code), None)
                    if not match: raise ValueError('Không tìm thấy đơn đặt phòng.')
                    self._desk_selected = str(match['id']); self._desk_filter = 'all'; self._desk_query = code
                    self._on_nav('bookings')
                self._button(extra, 'Quay lại đơn đặt phòng', back_to_booking)
        if tab in ('invoices', 'deposits', 'refunds'):
            all_rows = list(self.rows)
            status_options = {
                'invoices': ['Tất cả', 'Còn thiếu', 'Đã thanh toán đủ'],
                'deposits': ['Tất cả', 'Đã nhận', 'Đã hoàn (lịch sử)', 'Đã cấn trừ'],
                'refunds': ['Tất cả', 'Đã hoàn tất'],
            }[tab]
            filter_bar = ttk.Frame(panel)
            filter_bar.pack(fill='x', pady=(0, 8))
            query_var = tk.StringVar()
            status_var = tk.StringVar(value='Tất cả')
            count_var = tk.StringVar()
            ttk.Label(filter_bar, text='Tìm (mã / khách / ghi chú):').pack(side='left', padx=(0, 6))
            q_entry = ttk.Entry(filter_bar, textvariable=query_var, width=24)
            q_entry.pack(side='left', padx=(0, 10))
            ttk.Label(filter_bar, text='Trạng thái:').pack(side='left', padx=(0, 6))
            status_box = ttk.Combobox(filter_bar, textvariable=status_var, values=status_options,
                                      state='readonly', width=18)
            status_box.pack(side='left', padx=(0, 10))
            table_holder = ttk.Frame(panel)
            table_holder.pack(fill='both', expand=True)

            def apply_filter(*_):
                from hotel.views.components.presentation import matches
                needle = query_var.get().strip()
                st = status_var.get()
                filtered = []
                for r in all_rows:
                    if st != 'Tất cả':
                        if tab == 'invoices' and st == 'Còn thiếu':
                            if not str(r.get('status', '')).startswith('Còn thiếu'):
                                continue
                        elif str(r.get('status', '')) != st:
                            continue
                    if needle:
                        if not matches(needle,(r.get(k,'') for k in ('code','customer','room','reference','reason'))):
                            continue
                    filtered.append(r)
                self.rows = filtered
                for w in table_holder.winfo_children():
                    w.destroy()
                self.tree = add_tree(table_holder, TABLE_COLUMNS[tab], self.rows,paged=True,selected_id=getattr(self,'_desk_invoice_id',None) if tab=='invoices' else None)
                count_var.set(f'Hiển thị {len(self.rows)}/{len(all_rows)} dòng')
                if tab == 'invoices':
                    iid = str(getattr(self, '_desk_invoice_id', ''))
                    if iid and self.tree.exists(iid):
                        self.tree.selection_set(iid)
                        self.tree.see(iid)
                    self._desk_invoice_id = None

            self._button(filter_bar, 'Lọc', apply_filter)
            ttk.Label(filter_bar, textvariable=count_var).pack(side='right')
            q_entry.bind('<Return>', lambda _e: apply_filter())
            status_box.bind('<<ComboboxSelected>>', apply_filter)
            apply_filter()
        else:
            self.tree = add_tree(panel, TABLE_COLUMNS[tab], self.rows,paged=True,searchable=True)

















