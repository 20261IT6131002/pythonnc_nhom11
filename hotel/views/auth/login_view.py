"""GrandStay sign-in, email registration and OTP recovery screens (N1)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps, ImageTk
import tkinter as tk
from tkinter import messagebox, ttk

from hotel.views.customer.theme import (BACKGROUND, EDGE, FONT, GOLD, GOLD_LIGHT,
                                           INK, MUTED, NAVY, WHITE, brand)
from hotel.views.components.widget_helpers import error, form_dialog
from hotel.services.auth import PasswordResetExpired


DEEP_BLUE = '#650f0d'
PANEL_BG = '#fcf9f7'
FIELD_BG = PANEL_BG
PALE_BLUE = '#f8ebe8'


class LoginView(tk.Frame):
    def __init__(self, parent, controller, app):
        super().__init__(parent, bg=WHITE)
        self.c, self.app = controller, app
        self.mode = 'login'
        self.fields = {}
        self.pending_registration = None  # Only in memory while verifying OTP.

        self.pending_reset_email = None
        self._cover_mode = None
        body = tk.Frame(self, bg=FIELD_BG)
        body.pack(fill='both', expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=42, uniform='auth')
        body.grid_columnconfigure(1, weight=58, uniform='auth')
        self.left = tk.Frame(body, bg=NAVY)
        self.left.grid(row=0, column=0, sticky='nsew')
        self.cover = tk.Canvas(self.left, bg=NAVY, width=1, height=1,
                               highlightthickness=0, bd=0)
        self.cover.pack(fill='both', expand=True)
        try:
            with Image.open(Path(__file__).resolve().parents[3] / 'assets' / 'grandstay-exterior.png') as image:
                self._cover_image = ImageOps.exif_transpose(image).convert('RGB')
        except (OSError, ValueError):
            self._cover_image = None
        self.cover.bind('<Configure>', self._draw_cover)

        self.right = tk.Frame(body, bg=FIELD_BG)
        self.right.grid(row=0, column=1, sticky='nsew')
        self.form_scroll = ttk.Scrollbar(self.right, orient='vertical')
        self.form_scroll.pack(side='right', fill='y')
        self.form_canvas = tk.Canvas(self.right, bg=FIELD_BG, width=1, height=1,
                                     highlightthickness=0, bd=0,
                                     yscrollcommand=self.form_scroll.set, yscrollincrement=1)
        self.form_canvas.pack(side='left', fill='both', expand=True)
        self.form_scroll.configure(command=self.form_canvas.yview)
        self.panel = tk.Frame(self.form_canvas, bg=PANEL_BG, padx=24, pady=16)
        self.panel_window = self.form_canvas.create_window(0, 18, window=self.panel, anchor='n')
        self.form_canvas.bind('<Configure>', self._fit_panel)
        self.panel.bind('<Configure>', self._fit_panel)
        self._render()

    def _draw_cover(self, event=None):
        c = self.cover
        w, h = c.winfo_width(), c.winfo_height()
        if w < 2 or h < 2:
            return
        c.delete('all')
        if self._cover_image is not None:
            image = ImageOps.fit(self._cover_image, (w, h), Image.Resampling.LANCZOS)
            image = Image.blend(image, Image.new('RGB', (w, h), '#482421'), .63)
            # Dark blue gradient toward the bottom for readable text.
            overlay = Image.new('RGB', (w, h), '#4c1413')
            mask = Image.new('L', (1, h))
            mask.putdata([int(210 * (y / max(1, h-1)) ** 2) for y in range(h)])
            image = Image.composite(overlay, image, mask.resize((w, h)))
            c.photo = ImageTk.PhotoImage(image, master=c)
            c.create_image(0, 0, anchor='nw', image=c.photo)
        else:
            c.create_rectangle(0, 0, w, h, fill=NAVY, outline='')
        x = max(20, min(40, w // 10))
        c.create_rectangle(x, 32, x+42, 74, fill=WHITE, outline='')
        c.create_text(x+21, 53, text='G', font=('Georgia', 23, 'bold'), fill=DEEP_BLUE)
        c.create_text(x+54, 35, anchor='nw', text='GrandStay Hotel', fill=WHITE, font=('Georgia', 17))
        c.create_text(x+54, 59, anchor='nw', text='MODERN LUXURY', fill=GOLD_LIGHT, font=(FONT, 8, 'bold'))
        if self.mode in ('register', 'register_otp'):
            tag, title, desc = ('THÀNH VIÊN GRANDSTAY', 'Trở thành khách hàng\nGrandStay Hotel',
                'Tạo tài khoản để đặt phòng, quản lý lịch sử lưu trú và sử dụng dịch vụ của khách sạn.')
        elif self.mode.startswith('forgot'):
            tag, title, desc = ('BẢO MẬT TÀI KHOẢN', 'Khôi phục quyền\ntruy cập an toàn',
                'Xác minh email bằng mã OTP để thiết lập mật khẩu mới.')
        else:
            tag, title, desc = ('TÀI KHOẢN KHÁCH HÀNG', 'Chào mừng trở lại\nGrandStay Hotel',
                'Đăng nhập để hoàn tất đặt phòng, theo dõi hóa đơn và quản lý kỳ lưu trú của bạn.')
        width = max(80, w-2*x)
        d = c.create_text(x, h-30, anchor='sw', text=desc, width=width, fill=WHITE, font=(FONT, 10))
        t = c.create_text(x, c.bbox(d)[1]-15, anchor='sw', text=title, width=width, fill=WHITE,
                          font=('Georgia', 24 if w < 480 else 30))
        c.create_text(x, c.bbox(t)[1]-12, anchor='sw', text=tag, fill=GOLD_LIGHT, font=(FONT, 9, 'bold'))


    @staticmethod
    def _label(parent, content, size=10, fg=INK, bg=PANEL_BG,
               weight='normal', **options):
        return tk.Label(parent, text=content, bg=bg, fg=fg,
                        font=(FONT, size, weight), **options)

    def _heading(self, eyebrow, title, description):
        if eyebrow:
            self._label(self.panel, eyebrow.upper(), 9, GOLD, weight='bold').pack(anchor='w', pady=(2, 5))
        tk.Label(self.panel, text=title, font=('Georgia', 25), fg=NAVY, bg=PANEL_BG,
                 wraplength=380, justify='left').pack(anchor='w')
        self._label(self.panel, description, 10, MUTED, justify='left',
                    wraplength=380).pack(anchor='w', pady=(6, 14))

    def _field(self, key, caption, secret=False, initial=''):
        self._label(self.panel, caption, 10, INK, weight='bold').pack(anchor='w', pady=(5, 3))
        shell = tk.Frame(self.panel, bg=WHITE, highlightthickness=1, highlightbackground=EDGE)
        shell.pack(fill='x', pady=(0, 3))
        item = tk.Entry(shell, font=(FONT, 11), bg=WHITE, fg=INK, insertbackground=DEEP_BLUE,
                        bd=0, highlightthickness=0, relief='flat', show='•' if secret else '')
        item.insert(0, initial)
        item.pack(side='left', fill='x', expand=True, padx=10, ipady=8)
        item.bind('<FocusIn>', lambda e: shell.configure(highlightbackground=GOLD), add='+')
        item.bind('<FocusOut>', lambda e: shell.configure(highlightbackground=EDGE), add='+')
        if secret:
            def toggle():
                hidden = bool(item.cget('show'))
                item.configure(show='' if hidden else '•')
                eye.configure(text='Ẩn' if hidden else 'Hiện')
            eye = tk.Button(shell, text='Hiện', command=toggle, bg=WHITE, fg=DEEP_BLUE,
                            font=(FONT, 9), bd=0, relief='flat', cursor='hand2', padx=8)
            eye.pack(side='right', fill='y')
        self.fields[key] = item
        return item

    def _button(self, caption, callback, primary=True):
        button = tk.Button(self.panel, text=caption, command=callback,
                           bg=DEEP_BLUE if primary else PALE_BLUE,
                           fg=WHITE if primary else DEEP_BLUE,
                           activebackground='#482421' if primary else '#f7e7e3',
                           activeforeground=WHITE if primary else DEEP_BLUE,
                           relief='flat', bd=0, cursor='hand2',
                           font=(FONT, 11, 'bold'), padx=16, pady=10)
        button.pack(fill='x', pady=(9, 0))
        return button

    def _link(self, caption, target, anchor='center'):
        return self._action_link(caption, lambda: self._switch(target), anchor)

    def _action_link(self, caption, callback, anchor='w'):
        b = tk.Button(self.panel, text=caption, command=callback, bg=PANEL_BG,
                      fg=DEEP_BLUE, activebackground=PANEL_BG, activeforeground=GOLD,
                      relief='flat', bd=0, cursor='hand2', font=(FONT, 10), padx=0)
        b.pack(anchor=anchor, pady=(7, 5))
        return b

    def _rule(self):
        tk.Frame(self.panel, bg=EDGE, height=1).pack(fill='x', pady=(15, 4))

    def _progress(self, labels, active):
        bar = tk.Frame(self.panel, bg=PANEL_BG)
        bar.pack(fill='x', pady=(8, 13))
        for i, caption in enumerate(labels):
            bar.columnconfigure(i, weight=1, uniform='steps')
            part = tk.Frame(bar, bg=PANEL_BG)
            part.grid(row=0, column=i, sticky='ew', padx=(0, 4))
            tk.Frame(part, bg=DEEP_BLUE if i <= active else EDGE, height=4).pack(fill='x')
            self._label(part, caption, 8, DEEP_BLUE if i <= active else MUTED).pack(anchor='w', pady=(4,0))

    def _fit_panel(self, _event=None):
        """Center a short form; allow vertical scrolling for longer forms."""
        width = self.form_canvas.winfo_width()
        height = self.form_canvas.winfo_height()
        if width <= 1 or height <= 1:
            return
        self.form_canvas.itemconfigure(self.panel_window, width=max(1, min(445, width - 36)))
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
        self.form_canvas.yview_scroll(direction * 60 if getattr(event, 'num', None) in (4, 5) else int(-event.delta / 2) or direction, 'units')
        return 'break'

    def _bind_form_scroll(self, widget):
        widget.bind('<MouseWheel>', self._on_wheel)
        widget.bind('<Button-4>', self._on_wheel)
        widget.bind('<Button-5>', self._on_wheel)
        for child in widget.winfo_children():
            self._bind_form_scroll(child)

    def _switch(self, mode):
        if mode != 'forgot_password':
            self.c.cancel_password_reset()
        if mode not in ('register', 'register_otp'):
            self.pending_registration = None
        if not mode.startswith('forgot'):
            self.pending_reset_email = None
        self.mode = mode
        self._render()

    def _render(self):
        for child in self.panel.winfo_children():
            child.destroy()
        self.fields = {}
        if self.mode.startswith('forgot') or self.mode == 'register_otp':
            self._link('← Quay lại đăng nhập', 'login', 'w')
        else:
            self._action_link('← Quay về trang chủ', self.app.back_from_login)
        if self.mode == 'login':
            self._heading('', 'Đăng nhập tài khoản',
                          'Nhập thông tin tài khoản để tiếp tục sử dụng GrandStay.')
            field = self._field('identifier', 'Email hoặc tên đăng nhập')
            self._field('password', 'Mật khẩu', secret=True)
            self._link('Quên mật khẩu?', 'forgot', 'e')
            self._button('Đăng nhập', self._login)
            self._rule()
            self._link('Chưa có tài khoản?  Đăng ký tài khoản', 'register')
            self.fields['password'].bind('<Return>', lambda _event: self._login())
        elif self.mode == 'register':
            self._heading('', 'Tạo tài khoản mới',
                          'Điền thông tin cá nhân để đăng ký và xác minh email.')
            saved = self.pending_registration or {}
            field = self._field('name', 'Họ và tên', initial=saved.get('name',''))
            self._field('username', 'Tên đăng nhập (3–60 ký tự)', initial=saved.get('username',''))
            self._field('email', 'Email', initial=saved.get('email',''))
            self._field('phone', 'Số điện thoại (bắt buộc)', initial=saved.get('phone',''))
            password = self._field('password', 'Mật khẩu', secret=True)
            hint = self._label(self.panel, '○  Tối thiểu 8 ký tự', 9, MUTED)
            hint.pack(anchor='w', pady=(0,4))
            def update_hint(_=None):
                valid = len(password.get().strip()) >= 8
                hint.configure(text=('✓' if valid else '○')+'  Tối thiểu 8 ký tự', fg='#147653' if valid else MUTED)
            password.bind('<KeyRelease>', update_hint, add='+')
            self._field('confirmation', 'Xác nhận mật khẩu', secret=True)
            self._button('Tiếp tục · Gửi mã xác minh', self._send_registration_otp)
            self._rule()
            self._link('Đã có tài khoản?  Quay lại đăng nhập', 'login')
        elif self.mode == 'register_otp':
            if not self.pending_registration:
                self.mode = 'register'
                self._render()
                return
            self._progress(('1. Thông tin', '2. Xác minh email'), 1)
            self._heading('', 'Xác minh email', 'Nhập mã OTP 6 chữ số được gửi đến email của bạn.')
            self._label(self.panel, self.pending_registration['email'], 10, DEEP_BLUE,
                        weight='bold', wraplength=380).pack(anchor='w', pady=(0,8))
            field = self._field('otp', 'Mã OTP (hiệu lực 10 phút)')
            self._button('Xác nhận OTP và tạo tài khoản', self._register)
            self._button('Gửi lại mã OTP', self._resend_registration_otp, False)
            self._link('← Chỉnh sửa thông tin đăng ký', 'register')
            field.bind('<Return>', lambda _event: self._register())
        elif self.mode == 'forgot':
            self._progress(('1. Email', '2. OTP', '3. Mật khẩu', '4. Hoàn tất'), 0)
            self._heading('', 'Quên mật khẩu',
                          'Nhập địa chỉ email đã xác minh để nhận mã khôi phục.')
            field = self._field('email', 'Email đã đăng ký', initial=self.pending_reset_email or '')
            self._button('Gửi mã xác minh', self._send_reset_otp)
            field.bind('<Return>', lambda _event: self._send_reset_otp())
        elif self.mode == 'forgot_otp':
            if not self.pending_reset_email:
                self._switch('forgot')
                return
            self._progress(('1. Email', '2. OTP', '3. Mật khẩu', '4. Hoàn tất'), 1)
            self._heading('', 'Xác minh mã OTP',
                          'Nhập mã 6 chữ số được gửi tới email của bạn. Mã có hiệu lực 10 phút.')
            self._label(self.panel, self.pending_reset_email, 10, DEEP_BLUE).pack(anchor='w', pady=(0,8))
            field = self._field('otp', 'Mã OTP 6 chữ số')
            self._button('Xác nhận mã OTP', self._verify_reset_otp)
            self._button('Gửi lại mã xác minh', self._resend_reset_otp, False)
            self._link('← Đổi địa chỉ email', 'forgot')
            field.bind('<Return>', lambda _event: self._verify_reset_otp())
        elif self.mode == 'forgot_password':
            if not self.pending_reset_email:
                self._switch('forgot')
                return
            self._progress(('1. Email', '2. OTP', '3. Mật khẩu', '4. Hoàn tất'), 2)
            self._heading('', 'Đặt lại mật khẩu', 'Email đã được xác minh. Hãy tạo mật khẩu mới trong thời hạn xác minh (tối đa 5 phút).')
            self._label(self.panel, '✓  Xác minh OTP thành công', 10, '#147653', weight='bold').pack(anchor='w', pady=(0,8))
            field = self._field('password', 'Mật khẩu mới (ít nhất 8 ký tự)', secret=True)
            self._field('confirmation', 'Nhập lại mật khẩu mới', secret=True)
            self._button('Cập nhật mật khẩu', self._reset_password)
            self._link('← Yêu cầu mã OTP mới', 'forgot')
            self.fields['confirmation'].bind('<Return>', lambda _event: self._reset_password())
        elif self.mode == 'forgot_done':
            self._progress(('1. Email', '2. OTP', '3. Mật khẩu', '4. Hoàn tất'), 3)
            self._label(self.panel, '✓', 30, '#147653').pack(anchor='w')
            self._heading('', 'Đổi mật khẩu thành công', 'Bạn có thể đăng nhập bằng mật khẩu mới.')
            field = self._button('Quay lại đăng nhập', lambda: self._switch('login'))
        else:
            self._switch('login')
            return
        self._draw_cover()
        self._bind_form_scroll(self.panel)
        for widget in (self.form_canvas, self.right, self.form_scroll):
            widget.bind('<MouseWheel>', self._on_wheel)
            widget.bind('<Button-4>', self._on_wheel)
            widget.bind('<Button-5>', self._on_wheel)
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

    def _verify_reset_otp(self):
        if self.mode != 'forgot_otp' or not self.pending_reset_email:
            return
        try:
            self.c.verify_password_reset_otp(self.pending_reset_email, self._value('otp'))
        except Exception as exc:
            error(self, exc)
            return
        self._switch('forgot_password')

    def _reset_password(self):
        if self.mode != 'forgot_password' or not self.pending_reset_email:
            return
        try:
            self.c.complete_password_reset(self._value('password'), self._value('confirmation'))
        except PasswordResetExpired as exc:
            error(self, exc)
            self._switch('forgot')
            return
        except Exception as exc:
            error(self, exc)
            return
        self.pending_reset_email = None
        self._switch('forgot_done')

    def destroy(self):
        self.c.cancel_password_reset()
        super().destroy()
