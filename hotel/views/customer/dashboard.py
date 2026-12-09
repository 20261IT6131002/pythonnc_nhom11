"""Public GrandStay views recreated in native Tkinter from original web templates."""
from __future__ import annotations

from hotel.views.customer.home import CustomerHomeMixin, photo_background
from hotel.views.customer.rooms import CustomerRoomsMixin
from hotel.views.customer.lookup import CustomerLookupMixin
from hotel.views.customer.services import CustomerServicesMixin
from hotel.views.customer.chat import CustomerChatMixin
from hotel.views.customer.profile import CustomerProfileMixin


import tkinter as tk
from datetime import date, timedelta
from hotel.models.common import hotel_today
from tkinter import ttk, filedialog

from hotel.views.customer.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT,
                                INK, MUTED, NAVY, WHITE, brand, hotel_art,
                                solid_button, text)
from hotel.views.components.widget_helpers import error, form_dialog, success


class GuestView(CustomerHomeMixin, CustomerRoomsMixin, CustomerLookupMixin, CustomerServicesMixin, CustomerChatMixin, CustomerProfileMixin, tk.Frame):
    def __init__(self, parent, controller, app):
        super().__init__(parent, bg=WHITE)
        self.c, self.app = controller, app
        self.start = tk.StringVar(value=str(hotel_today() + timedelta(days=1)))
        self.end = tk.StringVar(value=str(hotel_today() + timedelta(days=3)))
        self.guests = tk.StringVar(value='2')
        self._page_history = []
        self._current_page = None
        self._restoring_page = False
        self.type_name = tk.StringVar(value='Tất cả')
        self._make_header()
        main = tk.Frame(self, bg=WHITE)
        main.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(main, bg=WHITE, highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(main, orient='vertical', command=self.canvas.yview)
        def scroll_changed(first, last):
            scrollbar.set(first, last)
            if hasattr(self, 'backdrop'):
                self.backdrop.place_configure(y=int(self.canvas.canvasy(0)))

        self.canvas.configure(yscrollcommand=scroll_changed)
        scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.content = tk.Frame(self.canvas, bg=WHITE)
        self.window = self.canvas.create_window(0, 0, window=self.content, anchor='nw')
        self.backdrop = photo_background(self.content)

        def fit_page(event=None):
            width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
            self.canvas.itemconfigure(self.window, width=width,
                                      height=max(height, self.content.winfo_reqheight()))
            self.backdrop.place_configure(relheight=0, height=height)
            self.canvas.configure(scrollregion=self.canvas.bbox('all'))

        self._fit_page = fit_page
        self.content.bind('<Configure>', fit_page)
        self.canvas.bind('<Configure>', fit_page)
        self._wheel_owner = self.winfo_toplevel()
        self._wheel_binding = self._wheel_owner.bind('<MouseWheel>', self._wheel, add='+')
        self.chat_button = tk.Button(self, text='✦  Tư vấn 24/7', command=self.ask,
            bg=NAVY, fg=WHITE, font=(FONT, 10, 'bold'), relief='flat', bd=0,
            activebackground='#27547a', activeforeground=WHITE,
            cursor='hand2', padx=18, pady=12)
        self.chat_button.place(relx=1, rely=1, x=-25, y=-27, anchor='se')
        self.show_home()

    def destroy(self):
        if getattr(self,'_reset_job',None) is not None:
            self.after_cancel(self._reset_job)
            self._reset_job=None
        self._wheel_owner.unbind('<MouseWheel>', self._wheel_binding)
        super().destroy()

    def _wheel(self, event):
        inside_page = str(event.widget).startswith(str(self.canvas) + '.') or event.widget is self.canvas
        if inside_page and not isinstance(event.widget, ttk.Combobox) and event.delta:
            self.canvas.yview_scroll(int(-event.delta / 120), 'units')

    def _make_header(self):
        header = tk.Frame(self, bg=WHITE, height=72, highlightbackground=EDGE,
                          highlightthickness=1)
        header.pack(fill='x')
        brand(header, tagline='HOTEL & RESORT').pack(side='left', padx=(16, 0), pady=8)
        tk.Button(header, text='Quay lại', command=self._go_back,
                  bg=WHITE, fg=NAVY, bd=0, cursor='hand2',
                  font=(FONT, 10, 'bold')).pack(side='left', padx=(18, 0))
        user = self.c.user
        if user and user['role'] == 'customer':
            from hotel.views.components.notifications import open_center
            def notices():
                try:open_center(self,self.c)
                except Exception as exc:error(self,exc)
            tk.Button(header,text='Thông báo',command=notices,bg=WHITE,fg=NAVY,bd=0,cursor='hand2',font=(FONT,10,'bold')).pack(side='right',padx=5)
            solid_button(header, 'Đăng xuất', self.app.show_guest,
                         light=True).pack(side='right', padx=(6, 14), pady=8)
            tk.Button(header, text="Tài khoản của tôi", command=self.show_account,
                      bg=WHITE, fg=NAVY, bd=0, cursor='hand2',
                      font=(FONT, 10, 'bold')).pack(side='right', padx=8)
        else:
            solid_button(header, 'Đăng nhập / Đăng ký', self.app.show_login,
                         light=True).pack(side='right', padx=(6, 14), pady=8)
        navigation = tk.Frame(self, bg=BACKGROUND, padx=16)
        navigation.pack(fill='x')
        self.nav_buttons = {}
        for key, label, func in [
            ('home', 'Trang chủ', self.show_home), ('rooms', 'Phòng nghỉ', self.show_rooms),
            ('services', 'Tiện ích', self.show_services), ('lookup', 'Lịch sử đặt phòng', self.show_lookup),
        ]:
            button = tk.Button(navigation, text=label, bg=BACKGROUND, fg=NAVY, bd=0,
                      relief='flat', cursor='hand2', font=(FONT, 10, 'bold'),
                      activeforeground=GOLD, command=func, padx=14, pady=7)
            button.pack(side='left')
            self.nav_buttons[key] = button

    def _remember_page(self, page):
        if self._current_page and self._current_page != page and not self._restoring_page:
            self._page_history.append(self._current_page)
        self._current_page = page
        for key, button in self.nav_buttons.items():
            button.configure(bg=DEEP if key == page else BACKGROUND, fg=WHITE if key == page else NAVY)

    def _go_back(self):
        if not self._page_history:
            self.show_home()
            return
        page = self._page_history.pop()
        methods = {'home': self.show_home, 'rooms': self.show_rooms,
                   'services': self.show_services, 'lookup': self.show_lookup,
                   'account': self.show_account}
        self._restoring_page = True
        try:
            methods.get(page, self.show_home)()
        finally:
            self._restoring_page = False

    def _clear(self):
        for child in self.content.winfo_children():
            if child is not self.backdrop:
                child.destroy()
        self.canvas.yview_moveto(0)
        if getattr(self,'_reset_job',None) is not None:self.after_cancel(self._reset_job)
        self._reset_job=self.after_idle(self._reset_scroll)

    def _reset_scroll(self):
        self._reset_job=None
        if self.winfo_exists():
            self._fit_page()
            self.canvas.yview_moveto(0)

    def _section(self, padding=28, bg=WHITE):
        section = tk.Frame(self.content, bg=bg, padx=padding, pady=18)
        section.pack(fill='x', padx=28, pady=10)
        section.bind('<Configure>', self._fit_page)
        return section

    def show_account(self):
        self._remember_page('account')
        self._clear()
        try:
            user = self.c.get_current_user()
            if user['role'] != 'customer':
                raise PermissionError('Vui lòng đăng nhập bằng tài khoản khách hàng.')
        except Exception as exc:
            error(self, exc)
            self.app.show_login()
            return
        self._banner('', f"Xin chào, {user['name']}", 'Tài khoản khách hàng')
        section = self._section()
        text(section, 'Bạn đã đăng nhập thành công. Tại đây bạn có thể quản lý '
             'mật khẩu và tiếp tục xem phòng hoặc dịch vụ GrandStay.',
             11, MUTED, WHITE, wraplength=650).pack(anchor='w', pady=(0, 20))
        status = (f"Email đã xác minh: {user['email']}" if user.get('email_verified')
                  else 'Chưa liên kết email bảo mật.')
        text(section, status, 10, NAVY, WHITE, 'bold').pack(anchor='w', pady=(0, 15))
        if user.get('phone'):
            text(section, f"SĐT liên hệ: {user['phone']} (chưa xác minh bằng SMS)",
                 10, NAVY, WHITE).pack(anchor='w', pady=(0, 12))
        else:
            text(section, 'Tài khoản cũ chưa có SĐT. Vui lòng bổ sung trước khi đặt phòng.',
                 10, MUTED, WHITE).pack(anchor='w', pady=(0, 8))
        solid_button(section, 'Cập nhật số điện thoại', self.update_phone, light=True).pack(
            anchor='w', pady=(0, 12))
        try:
            self._profile_summary(section)
        except Exception as exc:
            error(self, exc)
        text(section, 'ĐẶT PHÒNG CỦA TÔI', 13, NAVY, WHITE, 'bold').pack(
            anchor='w', pady=(10, 8))
        try:
            bookings = self.c.customer_history()
            for row in bookings[:20]:
                text(section, f"{row['code']} · Phòng {row['room']} · "
                     f"{row['checkin']} → {row['checkout']} · {row['status']}",
                     10, INK, WHITE).pack(anchor='w', pady=4)
                if row['status'] == 'pending' and row.get('online_payment'):
                    def resume(code=row['code']):
                        try:
                            from hotel.views.components.booking_payment import show_booking_payment
                            show_booking_payment(self,self.c,code)
                        except Exception as exc: error(self,exc)
                    solid_button(section,'Tiếp tục thanh toán',resume,light=True).pack(anchor='w',pady=(0,5))
            if not bookings:
                text(section, 'Chưa có đặt phòng được liên kết với tài khoản.',
                     10, MUTED, WHITE).pack(anchor='w')
        except Exception as exc:
            error(self, exc)
        solid_button(section, 'Liên kết lịch sử đặt phòng tại quầy',
                     self.request_old_history, light=True).pack(anchor='w', pady=(12, 20))
        text(section, 'HÓA ĐƠN CỦA TÔI', 13, NAVY, WHITE, 'bold').pack(
            anchor='w', pady=(10, 8))
        try:
            invoices = self.c.own_invoices()
            for inv in invoices[:20]:
                inv_line = tk.Frame(section, bg=WHITE)
                inv_line.pack(fill='x', pady=3)
                text(inv_line, f"{inv['code']} · Phòng {inv['room']} · Tổng {inv['total']} · "
                     f"{inv['status']}", 10, INK, WHITE).pack(side='left', anchor='w')
                def download_own_invoice(inv_id=inv['id'], code=inv['code']):
                    try:
                        path = filedialog.asksaveasfilename(
                            parent=self, defaultextension='.pdf',
                            initialfile=f'hoa_don_{code}.pdf',
                            filetypes=[('PDF', '*.pdf')])
                        if path:
                            self.c.export_invoice(inv_id, path)
                            success(self, 'Đã tải hóa đơn PDF:\n' + path)
                    except Exception as exc:
                        error(self, exc)
                solid_button(inv_line, 'Tải hóa đơn PDF ↗', download_own_invoice, light=True).pack(side='right')
            if not invoices:
                text(section, 'Chưa có hóa đơn nào được lập cho tài khoản của bạn.',
                     10, MUTED, WHITE).pack(anchor='w', pady=(0, 8))
        except Exception as exc:
            error(self, exc)
        text(section, 'BẢO MẬT TÀI KHOẢN', 13, NAVY, WHITE, 'bold').pack(
            anchor='w', pady=(10, 8))
        text(section, 'Để bảo vệ tài khoản, bạn có thể đổi mật khẩu hiện tại '
             'bất cứ lúc nào. Nếu quên, dùng OTP trong trang đăng nhập.',
             10, MUTED, WHITE, wraplength=650).pack(anchor='w', pady=(0, 12))
        solid_button(section, 'Đổi mật khẩu', self.app.change_password).pack(
            anchor='w', pady=(0, 16))
        solid_button(section, 'Tìm phòng →', self.show_rooms, light=True).pack(anchor='w')

    def request_old_history(self):
        values = form_dialog(self, 'Đề nghị liên kết lịch sử tại quầy', [
            ('code', 'Mã đặt phòng cũ (BK-...)', ''),
            ('phone', 'SĐT đã dùng tại quầy', ''),
        ])
        if values is None:
            return
        try:
            self.c.request_customer_link(values['code'], values['phone'])
            success(self, 'Đã gửi yêu cầu. Admin cần xác minh danh tính trực tiếp '\
                          'trước khi duyệt. Không tự liên kết chỉ bằng SĐT và mã đơn.')
        except Exception as exc:
            error(self, exc)

    def update_phone(self):
        values = form_dialog(self, 'Cập nhật SĐT tài khoản khách', [
            ('phone', 'SĐT mới (10 số hoặc +84)', ''),
            ('password', 'Mật khẩu hiện tại', '', None, True),
        ])
        if values is None:
            return
        try:
            self.c.set_customer_phone(values['password'], values['phone'])
            success(self, 'Đã lưu SĐT liên hệ. Số này chưa xác minh bằng SMS.')
            self.show_account()
        except Exception as exc:
            error(self, exc)













