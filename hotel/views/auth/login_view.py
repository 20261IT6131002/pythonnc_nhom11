"""GrandStay sign-in, email registration and OTP recovery screens (N1)."""
from __future__ import annotations

from math import cos
from pathlib import Path
from time import monotonic

from PIL import Image, ImageOps, ImageTk
import tkinter as tk
from tkinter import messagebox, ttk

from hotel.views.customer.theme import (BACKGROUND, EDGE, FONT, GOLD, GOLD_LIGHT,
                                           INK, MUTED, NAVY, WHITE, brand)
from hotel.views.components.widget_helpers import error, form_dialog


DEEP_BLUE = '#064879'
PANEL_BG = '#FFFFFF'
FIELD_BG = '#f2f5f8'
PALE_BLUE = '#eaf5fc'


class LoginView(tk.Frame):
    def __init__(self, parent, controller, app):
        super().__init__(parent, bg=WHITE)
        self.c, self.app = controller, app
        self.mode = 'login'
        self.fields = {}
        self.pending_registration = None  # Only in memory while verifying OTP.
        self.pending_reset_email = None

        header = tk.Frame(self, bg=WHITE, height=78,
                          highlightbackground=EDGE, highlightthickness=1)
        header.pack(fill='x')
        brand(header, tagline='HOTEL & RESORT').pack(side='left', padx=38, pady=8)
        tk.Button(header, text='←  Quay lại', command=app.back_from_login,
                  font=(FONT, 10, 'bold'), bg=WHITE, fg=DEEP_BLUE,
                  activeforeground=GOLD, bd=0, relief='flat',
                  cursor='hand2').pack(side='right', padx=40)

        body = tk.Frame(self, bg=BACKGROUND)
        body.pack(fill='both', expand=True)
        # Tkinter's pack(expand=True) does not guarantee equal halves when
        # children request different widths. A uniform grid does (50/50).
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=2, uniform='auth_halves')
        body.grid_columnconfigure(1, weight=3, uniform='auth_halves')
        self.left = tk.Frame(body, bg=DEEP_BLUE)
        self.left.grid(row=0, column=0, sticky='nsew')
        cover = tk.Canvas(self.left, bg=DEEP_BLUE, highlightthickness=0)
        cover.pack(fill='both', expand=True)
        with Image.open(Path(__file__).resolve().parents[3] / 'assets' / 'grandstay-exterior.png') as source:
            exterior = source.convert('RGB')
        picture = cover.create_image(0, 0, anchor='nw')
        start = monotonic()
        timer = None

        def animate():
            nonlocal timer
            offset = round(12 * (1 - cos((monotonic() - start) / 7)))
            cover.coords(picture, 0, -offset)
            timer = cover.after(100, animate)

        def resize_cover(event):
            size = (max(1, event.width), max(1, event.height) + 24)
            cover.photo = ImageTk.PhotoImage(ImageOps.fit(exterior, size), master=cover)
            cover.itemconfigure(picture, image=cover.photo)

        cover.bind('<Configure>', resize_cover)
        cover.bind('<Destroy>', lambda _: cover.after_cancel(timer) if timer else None)
        animate()

        self.right = tk.Frame(body, bg=FIELD_BG)
        self.right.grid(row=0, column=1, sticky='nsew')
        # The registration form is taller than the minimum window height;
        # scrolling prevents the OTP/submit actions being clipped off-screen.
        self.form_scroll = ttk.Scrollbar(self.right, orient='vertical')
        self.form_scroll.pack(side='right', fill='y')
        self.form_canvas = tk.Canvas(self.right, bg=FIELD_BG,
                                     highlightthickness=0, borderwidth=0,
                                     yscrollcommand=self.form_scroll.set)
        self.form_canvas.pack(side='left', fill='both', expand=True)
        self.form_scroll.configure(command=self.form_canvas.yview)
        self.panel = tk.Frame(self.form_canvas, bg=PANEL_BG, padx=36, pady=27,
                              highlightthickness=1, highlightbackground='#DFE7EF')
        self.panel_window = self.form_canvas.create_window(0, 24, window=self.panel,
                                                            anchor='n')
        self.form_canvas.bind('<Configure>', self._fit_panel)
        self.panel.bind('<Configure>', self._fit_panel)
        self._render()

    @staticmethod
    def _label(parent, content, size=10, fg=INK, bg=WHITE,
               weight='normal', **options):
        return tk.Label(parent, text=content, bg=bg, fg=fg,
                        font=(FONT, size, weight), **options)

    def _heading(self, eyebrow, title, description):
        self._label(self.panel, 'GRANDSTAY  /  TÀI KHOẢN', 9, '#087fc4', WHITE, 'bold').pack(anchor='w', pady=(0, 7))
        self._label(self.panel, title, 25, DEEP_BLUE, WHITE, 'bold').pack(anchor='w')
        self._label(self.panel, description, 10, MUTED, WHITE, justify='left', wraplength=390).pack(anchor='w', pady=(8, 17))

    def _field(self, key, caption, secret=False, initial=''):
        self._label(self.panel, caption, 10, '#40546A', WHITE, 'bold').pack(
            anchor='w', pady=(5, 4))
        item = ttk.Entry(self.panel, width=36, font=(FONT, 11),
                         show='•' if secret else '')
        item.insert(0, initial)
        item.pack(fill='x', ipady=6, pady=(0, 4))
        self.fields[key] = item
        return item

    def _button(self, caption, callback, primary=True):
        button = tk.Button(self.panel, text=caption, command=callback,
                           bg='#087fc4' if primary else PALE_BLUE,
                           fg=WHITE if primary else DEEP_BLUE,
                           activebackground='#285477' if primary else '#D4E7F6',
                           activeforeground=WHITE if primary else DEEP_BLUE,
                           relief='flat', bd=0, cursor='hand2',
                           font=(FONT, 11, 'bold'), padx=16, pady=12)
        button.pack(fill='x', pady=(8, 0))
        return button

    def _link(self, caption, target):
        tk.Button(self.panel, text=caption,
                  command=lambda: self._switch(target), bg=WHITE,
                  fg=DEEP_BLUE, activeforeground=GOLD,
                  relief='flat', bd=0, cursor='hand2',
                  font=(FONT, 10, 'bold')).pack(pady=(10, 0))

    def _tabs(self):
        tabs = tk.Frame(self.panel, bg=PALE_BLUE, padx=5, pady=5)
        tabs.pack(fill='x', pady=(0, 10))
        tabs.grid_columnconfigure(0, weight=1, uniform='auth_tabs')
        tabs.grid_columnconfigure(1, weight=1, uniform='auth_tabs')
        for col, (mode, caption) in enumerate((('login', 'ĐĂNG NHẬP'),
                                                ('register', 'ĐĂNG KÝ'))):
            active = self.mode == mode
            tk.Button(tabs, text=caption, command=lambda mode=mode: self._switch(mode),
                      font=(FONT, 11, 'bold'), cursor='hand2', relief='flat', bd=0,
                      bg=DEEP_BLUE if active else PALE_BLUE,
                      fg=WHITE if active else '#4F657A',
                      activebackground='#285477', activeforeground=WHITE,
                      pady=12).grid(row=0, column=col, sticky='ew')

    def _fit_panel(self, _event=None):
        """Center a short form; allow vertical scrolling for longer forms."""
        width = self.form_canvas.winfo_width()
        height = self.form_canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        self.form_canvas.itemconfigure(self.panel_window, width=max(1, min(510, width - 40)))
        form_height = self.panel.winfo_reqheight()
        top = max(22, (height - form_height) // 2)
        self.form_canvas.coords(self.panel_window, width // 2, top)
        self.form_canvas.configure(scrollregion=(0, 0, width,
                                   max(height, top + form_height + 22)))

    def _on_wheel(self, event):
        if getattr(event, 'num', None) in (4, 5):
            direction = -1 if event.num == 4 else 1
        else:
            direction = -1 if event.delta > 0 else 1
        self.form_canvas.yview_scroll(direction, 'units')

    def _bind_form_scroll(self, widget):
        from hotel.views.components.scrolling import attach
        attach(self.form_canvas)

    def _switch(self, mode):
        if mode not in ('forgot', 'forgot_otp'):
            self.pending_reset_email = None
        if mode not in ('register', 'register_otp'):
            self.pending_registration = None
        self.mode = mode
        self._render()

    def _render(self):
        for child in self.panel.winfo_children():
            child.destroy()
        self.fields = {}
        if self.mode not in ('forgot', 'forgot_otp'):
            self._tabs()
        if self.mode == 'login':
            self._heading('Đăng nhập an toàn', 'Chào mừng trở lại',
                          'Sử dụng email đã xác minh hoặc tên đăng nhập của bạn.')
            field = self._field('identifier', 'Email hoặc tên đăng nhập')
            self._field('password', 'Mật khẩu', secret=True)
            self._button('Đăng nhập  →', self._login)
            self._link('Chưa có tài khoản? Đăng ký bằng email', 'register')
            self._link('Quên mật khẩu? Nhận mã OTP', 'forgot')
            self.fields['password'].bind('<Return>', lambda _event: self._login())
        elif self.mode == 'register':
            self._heading('Tạo tài khoản', 'Gia nhập GrandStay',
                          'Xác minh địa chỉ email bằng OTP trước khi tạo tài khoản.')
            field = self._field('name', 'Họ và tên')
            self._field('username', 'Tên đăng nhập (3–60 ký tự)')
            self._field('phone', 'Số điện thoại (bắt buộc, không nhận SMS)')
            self._field('email', 'Email của bạn')
            self._field('password', 'Mật khẩu (ít nhất 8 ký tự)', secret=True)
            self._field('confirmation', 'Nhập lại mật khẩu', secret=True)
            self._button('Tiếp tục • Gửi mã xác minh  →', self._send_registration_otp)
            self._link('Đã có tài khoản? Đăng nhập', 'login')
        elif self.mode == 'register_otp':
            if not self.pending_registration:
                self.mode = 'register'
                self._render()
                return
            self._heading('Bước 2/2 • Xác thực email', 'Kiểm tra hộp thư',
                          'Nhập mã OTP gồm 6 chữ số vừa được gửi đến email của bạn.')
            address = self.pending_registration['email']
            self._label(self.panel, address, 11, DEEP_BLUE, WHITE, 'bold',
                        wraplength=390).pack(anchor='w', pady=(0, 14))
            field = self._field('otp', 'Mã xác minh (hiệu lực 10 phút)')
            self._button('Xác nhận OTP và tạo tài khoản  →', self._register)
            self._button('Gửi lại mã OTP', self._resend_registration_otp, False)
            self._link('← Chỉnh sửa thông tin đăng ký', 'register')
            self._link('Đã có tài khoản? Đăng nhập', 'login')
            field.bind('<Return>', lambda _event: self._register())
        elif self.mode == 'forgot':
            self._label(self.panel, 'BƯỚC 1 / 2  ·  KHÔI PHỤC TÀI KHOẢN', 9,
                        DEEP_BLUE, WHITE, 'bold').pack(anchor='w', pady=(0, 10))
            self._heading('Khôi phục bảo mật', 'Quên mật khẩu?',
                          'Nhập email đã đăng ký và xác minh để nhận mã khôi phục.')
            field = self._field('email', 'Email đã đăng ký',
                                initial=self.pending_reset_email or '')
            self._button('Tiếp tục · Gửi mã OTP  →', self._send_reset_otp)
            self._link('← Trở lại đăng nhập', 'login')
            field.bind('<Return>', lambda _event: self._send_reset_otp())
        elif self.mode == 'forgot_otp':
            if not self.pending_reset_email:
                self._switch('forgot')
                return
            self._label(self.panel, 'BƯỚC 2 / 2  ·  XÁC MINH & ĐỔI MẬT KHẨU', 9,
                        DEEP_BLUE, WHITE, 'bold').pack(anchor='w', pady=(0, 10))
            self._heading('Khôi phục bảo mật', 'Đặt lại mật khẩu',
                          'Nếu email đã được xác minh, mã OTP sẽ được gửi đến hộp thư của bạn. Kiểm tra cả mục Spam.')
            info = tk.Frame(self.panel, bg=PALE_BLUE, padx=12, pady=10)
            info.pack(fill='x', pady=(0, 8))
            self._label(info, 'Email khôi phục', 9, MUTED, PALE_BLUE).pack(anchor='w')
            self._label(info, self.pending_reset_email, 11, DEEP_BLUE, PALE_BLUE,
                        'bold', wraplength=350, justify='left').pack(anchor='w')
            field = self._field('otp', 'Mã OTP 6 chữ số (hiệu lực 10 phút)')
            self._field('password', 'Mật khẩu mới (ít nhất 8 ký tự)', secret=True)
            self._field('confirmation', 'Nhập lại mật khẩu mới', secret=True)
            self._button('Xác minh và đổi mật khẩu  →', self._reset_password)
            self._button('Gửi lại mã OTP', self._resend_reset_otp, False)
            self._label(self.panel, 'Có thể gửi lại mã sau 60 giây.', 9, MUTED,
                        WHITE).pack(anchor='w', pady=(6, 0))
            self._link('← Thay đổi email', 'forgot')
            self._link('Trở lại đăng nhập', 'login')
            self.fields['confirmation'].bind('<Return>', lambda _event: self._reset_password())
        else:
            raise ValueError('Chế độ đăng nhập không hợp lệ.')
        self._bind_form_scroll(self.panel)
        self.form_canvas.yview_moveto(0)
        self.panel.update_idletasks()
        self._fit_panel()
        field.focus_set()

    def _value(self, key):
        return self.fields[key].get().strip()

    def _login(self):
        try:
            user = self.c.login(self._value('identifier'), self._value('password'))
            if user.get('requires_password_change'):
                messagebox.showinfo('GrandStay',
                    'Bạn đang dùng mật khẩu tạm được gửi qua Gmail.\n'
                    'Hãy đặt mật khẩu riêng để kích hoạt quyền truy cập.',
                    parent=self.winfo_toplevel())
                while True:
                    values = form_dialog(self, 'BẮT BUỘC đổi mật khẩu lần đầu', [
                        ('old', 'Mật khẩu tạm trong Gmail', '', None, True),
                        ('new', 'Mật khẩu mới (ít nhất 8 ký tự)', '', None, True),
                        ('confirm', 'Nhập lại mật khẩu mới', '', None, True),
                    ])
                    if values is None:
                        self.c.logout()
                        return
                    try:
                        self.c.change_password(values['old'], values['new'], values['confirm'])
                        break
                    except Exception as exc:
                        error(self, exc)
            if user['role'] == 'customer':
                self.app.show_customer()
            else:
                self.app.show_staff()
        except Exception as exc:
            error(self, exc)

    def _send_registration_otp(self):
        try:
            data = {key: self._value(key) for key in
                    ('username', 'name', 'email', 'password', 'confirmation', 'phone')}
            self.c.request_registration_otp(
                data['email'], data['username'], data['name'],
                data['password'], data['confirmation'], data['phone'])
            self.pending_registration = data
            self._switch('register_otp')
            messagebox.showinfo('GrandStay',
                                'Đã gửi mã xác minh. Kiểm tra Hộp thư đến hoặc Spam.',
                                parent=self.winfo_toplevel())
        except Exception as exc:
            error(self, exc)

    def _resend_registration_otp(self):
        try:
            if not self.pending_registration:
                raise ValueError('Vui lòng nhập lại thông tin đăng ký.')
            data = self.pending_registration
            self.c.request_registration_otp(
                data['email'], data['username'], data['name'],
                data['password'], data['confirmation'], data['phone'])
            messagebox.showinfo('GrandStay', 'Đã gửi mã mới. Mã cũ sẽ không còn hiệu lực.',
                                parent=self.winfo_toplevel())
        except Exception as exc:
            error(self, exc)

    def _register(self):
        try:
            if not self.pending_registration:
                raise ValueError('Vui lòng điền thông tin đăng ký trước.')
            data = self.pending_registration
            self.c.register_customer(data['username'], data['name'],
                                     data['email'], data['password'],
                                     data['confirmation'], self._value('otp'),
                                     data['phone'])
            user = self.c.login(data['email'], data['password'])
            self.pending_registration = None
            if user['role'] == 'customer':
                self.app.show_customer()
            else:
                self.app.show_staff()
        except Exception as exc:
            error(self, exc)

    def _send_reset_otp(self):
        if self.mode != 'forgot':
            return
        try:
            email = self._value('email').lower()
            # Backend validates email, rate-limits and raises on SMTP failure.
            # Keep the same response for existing and nonexistent accounts.
            self.c.request_password_reset(email)
            self.pending_reset_email = email
            self._switch('forgot_otp')
        except Exception as exc:
            error(self, exc)

    def _resend_reset_otp(self):
        if self.mode != 'forgot_otp' or not self.pending_reset_email:
            return
        try:
            message = self.c.request_password_reset(self.pending_reset_email)
            self.fields['otp'].delete(0, 'end')
            self.fields['otp'].focus_set()
            messagebox.showinfo('GrandStay', message, parent=self.winfo_toplevel())
        except Exception as exc:
            error(self, exc)

    def _reset_password(self):
        if self.mode != 'forgot_otp' or not self.pending_reset_email:
            return
        try:
            self.c.reset_password_with_otp(self.pending_reset_email, self._value('otp'),
                                           self._value('password'),
                                           self._value('confirmation'))
            messagebox.showinfo('GrandStay', 'Đã đổi mật khẩu. Hãy đăng nhập lại.',
                                parent=self.winfo_toplevel())
            self._switch('login')
        except Exception as exc:
            error(self, exc)
