"""Public GrandStay views recreated in native Tkinter from original web templates."""
from __future__ import annotations

from hotel.views.customer.home import CustomerHomeMixin, photo_background
from hotel.views.customer.rooms import CustomerRoomsMixin
from hotel.views.customer.lookup import CustomerLookupMixin
from hotel.views.customer.services import CustomerServicesMixin
from hotel.views.customer.chat import CustomerChatMixin
from hotel.views.customer.profile import CustomerProfileMixin


import tkinter as tk
import math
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
        self.canvas = tk.Canvas(main, bg=BACKGROUND, highlightthickness=0, bd=0, yscrollincrement=1)
        scrollbar = ttk.Scrollbar(main, orient='vertical', command=self.canvas.yview)
        def scroll_changed(first, last):
            scrollbar.set(first, last)

        self.canvas.configure(yscrollcommand=scroll_changed)
        scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.content = tk.Frame(self.canvas, bg=BACKGROUND)
        self.window = self.canvas.create_window(0, 0, window=self.content, anchor='nw')
        self.backdrop = tk.Frame(self.content, bg=BACKGROUND)

        def fit_page(event=None):
            width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
            if width <= 1 or height <= 1:
                return
            if int(float(self.canvas.itemcget(self.window, "width"))) != width:
                self.canvas.itemconfigure(self.window, width=width)
            region = (0, 0, width, max(height, self.content.winfo_reqheight()))
            if tuple(map(float, self.canvas.cget('scrollregion').split())) != region:
                self.canvas.configure(scrollregion=region)

        self._fit_page = fit_page
        self.content.bind('<Configure>', fit_page)
        self.canvas.bind('<Configure>', fit_page)
        self._wheel_owner = self.winfo_toplevel()
        self._wheel_remainder = 0.0
        self._wheel_bindings = {seq: self._wheel_owner.bind(seq, self._wheel, add='+')
                                for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>')}
        self.chat_button = tk.Button(self, text='✦  GrandStay AI Assistant', command=self.ask,
            bg=DEEP, fg=WHITE, font=(FONT, 10, 'bold'), relief='flat', bd=0,
            activebackground='#843532', activeforeground=WHITE,
            cursor='hand2', padx=18, pady=12)
        self.chat_button.place(relx=1, rely=1, x=-25, y=-27, anchor='se')
        self.show_home()
        self._fit_job = self.after(120, self._poll_layout)
        self._p1_notice_job=self.after(10000,self._p1_notices)

    def _p1_notices(self):
        self._refresh_notice_badge()
        if self.winfo_exists():self._p1_notice_job=self.after(10000,self._p1_notices)

    def _poll_layout(self):
        self._fit_page()
        self._fit_job = self.after(120, self._poll_layout)

    def destroy(self):
        if getattr(self,'_p1_notice_job',None):self.after_cancel(self._p1_notice_job)
        self._destroy_assistant()
        self._close_account_menu()
        if getattr(self,'_reset_job',None) is not None:
            self.after_cancel(self._reset_job)
            self._reset_job=None
        if getattr(self, '_fit_job', None):
            self.after_cancel(self._fit_job)
        for seq, binding in self._wheel_bindings.items():
            self._wheel_owner.unbind(seq, binding)
        super().destroy()

    def _wheel(self, event):
        try:
            widget = self.winfo_containing(*self.winfo_pointerxy())
        except (KeyError, tk.TclError):
            widget = event.widget
        while widget is not None and widget is not self.canvas:
            if isinstance(widget, (ttk.Treeview, ttk.Combobox, tk.Text, tk.Listbox)):
                return
            widget = getattr(widget, 'master', None)
        if widget is not self.canvas:
            return
        if getattr(event, 'num', None) in (4, 5):
            amount = -60 if event.num == 4 else 60
        else:
            amount = -float(event.delta) / 2
        if self._wheel_remainder * amount < 0:
            self._wheel_remainder = 0
        total = self._wheel_remainder + amount
        steps = math.trunc(total)
        self._wheel_remainder = total - steps
        if steps:
            self.canvas.yview_scroll(steps, 'units')
        return 'break'

    def _make_header(self):
        header = tk.Frame(self, bg=WHITE, highlightbackground=EDGE, highlightthickness=1)
        header.pack(fill='x')
        brand(header, tagline='HOTEL & RESORT').pack(side='left', padx=24, pady=10)
        user = self.c.user
        self._account_popup = None
        self._account_outside_binding = None
        if user and user['role'] == 'customer':
            def notices():
                self._close_account_menu()
                self.show_account('notices')
            initials = ''.join(part[0].upper() for part in str(user.get('name') or 'Khách hàng').split()[-2:])
            display = str(user.get('name') or 'Khách hàng')
            if len(display) > 27:
                display = display[:25] + '…'
            self._account_button = solid_button(header, f'{initials}  ·  {display}  ▾', self._toggle_account_menu, light=True)
            self._account_button.pack(side='right', padx=(8,24))
            self._notice_button = solid_button(header, 'Thông báo', notices, light=True)
            self._notice_button.pack(side='right', padx=4)
            from hotel.views.customer.service_cart_ui import notice_icon
            notice_icon(self._notice_button)
            self._refresh_notice_badge()
        else:
            solid_button(header, 'Đăng ký', self._open_registration).pack(side='right', padx=(6,24))
            solid_button(header, 'Đăng nhập', self.app.show_login, light=True).pack(side='right', padx=4)
        navigation = tk.Frame(self, bg=WHITE, padx=18)
        navigation.pack(fill='x')
        self.nav_buttons = {}
        tk.Button(navigation, text='‹ Quay lại', command=self._go_back, bg=WHITE,
                  fg=MUTED, bd=0, cursor='hand2', font=(FONT, 10), padx=9, pady=9).pack(side='left')
        for key, caption, callback in [
            ('home', 'Trang chủ', self.show_home), ('rooms', 'Các hạng phòng', lambda: (self.type_name.set('Tất cả'), self.show_catalog())),
            ('services', 'Dịch vụ', self.show_services), ('lookup', 'Lịch sử đặt phòng', self.show_lookup),
            ('assistant', 'AI Assistant', lambda: self.ask(expanded=True)),
        ]:
            button = tk.Button(navigation, text=caption, command=callback, bg=WHITE,
                               fg=NAVY, activebackground=BACKGROUND, activeforeground=DEEP,
                               bd=0, relief='flat', cursor='hand2', font=(FONT, 10, 'bold'), padx=12, pady=10)
            button.pack(side='left', padx=2)
            self.nav_buttons[key] = button
        tk.Frame(self, bg=EDGE, height=1).pack(fill='x')

    def _refresh_notice_badge(self, rows=None):
        button = getattr(self, '_notice_button', None)
        if button is None or not button.winfo_exists():
            return
        try:
            unread = len(self.c.notifications(unread_only=True)) if rows is None else sum(not r['read'] for r in rows)
            label = 'Thông báo' + (f' ({unread}{"+" if unread == 200 else ""})' if unread else '')
        except Exception:
            label = 'Thông báo'
        button.configure(text=label)

    def _refresh_account_name(self):
        button = getattr(self, '_account_button', None)
        if button is None or not button.winfo_exists():
            return
        name = str((self.c.user or {}).get('name') or 'Khách hàng')
        initials = ''.join(part[0].upper() for part in name.split()[-2:])
        button.configure(text=f'{initials}  ·  {name if len(name)<=27 else name[:25]+"…"}  ▾')

    def _open_registration(self):
        # Reuse the existing app login transition; only select the initial tab.
        self.app.show_login()
        children = self.app.host.winfo_children()
        if children and hasattr(children[0], '_switch'):
            children[0]._switch('register')

    def _close_account_menu(self):
        popup = getattr(self, '_account_popup', None)
        if popup is not None and popup.winfo_exists():
            popup.destroy()
        self._account_popup = None
        binding = getattr(self, '_account_outside_binding', None)
        if binding:
            self.winfo_toplevel().unbind('<Button-1>', binding)
            self._account_outside_binding = None

    def _toggle_account_menu(self):
        if self._account_popup is not None:
            self._close_account_menu()
            return
        user = self.c.user
        if not user or user.get('role') != 'customer':
            return
        popup = tk.Frame(self, bg=WHITE, highlightbackground=EDGE, highlightthickness=1, padx=12, pady=10)
        self._account_popup = popup
        text(popup, user.get('name') or 'Khách hàng', 12, NAVY, WHITE, 'bold', wraplength=250, justify='left').pack(anchor='w')
        text(popup, user.get('email') or 'Khách hàng', 10, MUTED, WHITE, wraplength=250, justify='left').pack(anchor='w', pady=(2,8))
        tk.Frame(popup, bg=EDGE, height=1).pack(fill='x', pady=(0,5))
        def run(action):
            self._close_account_menu()
            action()
        options = [('Tổng quan tài khoản', self.show_account),
                   ('Đặt phòng của tôi', self.show_lookup),
                   ('Dịch vụ của tôi', lambda: self.show_account('services')),
                   ('Hóa đơn và thanh toán', lambda: self.show_account('invoices')),
                   ('Lịch sử lưu trú', lambda: self.show_account('stays')),
                   ('Thông báo', lambda: self.show_account('notices')),
                   ('Thông tin cá nhân', lambda: self.show_account('profile')),
                   ('Bảo mật tài khoản', lambda: self.show_account('security'))]
        for caption, action in options:
            button = tk.Button(popup, text=caption, command=lambda fn=action: run(fn),
                bg=WHITE, fg=NAVY, activebackground=BACKGROUND, activeforeground=DEEP,
                bd=0, relief='flat', anchor='w', padx=8, pady=9, cursor='hand2', font=(FONT,10))
            button.pack(fill='x')
            button.bind('<Enter>', lambda e,b=button:b.configure(bg=BACKGROUND), add='+')
            button.bind('<Leave>', lambda e,b=button:b.configure(bg=WHITE), add='+')
        tk.Frame(popup, bg=EDGE, height=1).pack(fill='x', pady=5)
        tk.Button(popup, text='Đăng xuất', command=lambda: run(self._confirm_logout), bg=WHITE,
                  fg=DEEP, activebackground=BACKGROUND, bd=0, anchor='w', padx=8, pady=9,
                  font=(FONT,10,'bold'), cursor='hand2').pack(fill='x')
        self.update_idletasks()
        x = self._account_button.winfo_rootx()+self._account_button.winfo_width()-self.winfo_rootx()
        y = self._account_button.winfo_rooty()+self._account_button.winfo_height()-self.winfo_rooty()+5
        popup.place(x=x, y=y, anchor='ne', width=285)
        popup.lift()
        def outside(event):
            widget = event.widget
            while widget is not None:
                if widget in (popup, self._account_button):
                    return
                widget = getattr(widget, 'master', None)
            self._close_account_menu()
        self._account_outside_binding = self.winfo_toplevel().bind('<Button-1>', outside, add='+')

    def _jump_account(self, anchor_name):
        self.show_account('invoices' if anchor_name == '_account_invoices_anchor' else 'overview')

    def _confirm_logout(self):
        user = self.c.user or {}
        dialog = tk.Toplevel(self)
        dialog.title('Xác nhận đăng xuất')
        dialog.transient(self.winfo_toplevel())
        dialog.configure(bg=WHITE)
        dialog.resizable(False, False)
        content = tk.Frame(dialog, bg=WHITE, padx=24, pady=22)
        content.pack(fill='both', expand=True)
        tk.Label(content, text='Xác nhận đăng xuất', font=('Georgia',19), fg=NAVY, bg=WHITE).pack(anchor='w')
        text(content, f"Bạn có chắc chắn muốn đăng xuất khỏi tài khoản {user.get('name') or 'GrandStay'} không?",
             11, MUTED, WHITE, wraplength=350, justify='left').pack(anchor='w', pady=(10,18))
        tk.Frame(content, bg=EDGE, height=1).pack(fill='x')
        actions = tk.Frame(content, bg=WHITE)
        actions.pack(fill='x', pady=(14,0))
        def confirm():
            dialog.destroy()
            self.app.show_guest()
        solid_button(actions, 'Đăng xuất', confirm).pack(side='right')
        cancel = solid_button(actions, 'Ở lại', dialog.destroy, light=True)
        cancel.pack(side='right', padx=8)
        dialog.bind('<Escape>', lambda _:dialog.destroy())
        dialog.protocol('WM_DELETE_WINDOW', dialog.destroy)
        from hotel.views.components.widget_helpers import center_dialog
        center_dialog(dialog, 410, 0)
        dialog.grab_set()
        cancel.focus_set()
        return dialog

    def _jump_home(self, name):
        if self._current_page != 'home':
            self.show_home()
        def scroll():
            anchor = getattr(self, name, None)
            if self._current_page != 'home' or anchor is None or not anchor.winfo_exists():
                return
            self.update_idletasks()
            self._fit_page()
            y = 0
            widget = anchor
            while widget is not self.content:
                y += widget.winfo_y()
                widget = widget.master
            extent = max(1, self.content.winfo_reqheight(), self.canvas.winfo_height())
            self.canvas.yview_moveto(y / extent)
        self.after_idle(scroll)

    def _remember_page(self, page):
        self._close_account_menu()
        if page != 'rooms':
            self._room_detail_open = False
        if self._current_page and self._current_page != page and not self._restoring_page:
            self._page_history.append(self._current_page)
        self._current_page = page
        for key, button in self.nav_buttons.items():
            button.configure(bg=BACKGROUND if key == page else WHITE, fg=DEEP if key == page else NAVY)

    def _go_back(self):
        if self._current_page == 'services':
            sub = getattr(self, '_service_subpage', '')
            if sub in ('cart', 'cart_success'):
                return self.show_services()
            if sub == 'draft':
                return self.show_service_registration(self._service_id, self._service_qty)
            if sub == 'registration':
                return self.show_service_detail(self._service_id)
            if sub == 'detail':
                return self.show_services()
        if self._current_page == 'account' and getattr(self, '_account_subpage', '') in ('invoice_detail','invoice_due','transactions','transaction_detail'):
            from hotel.views.customer import invoice_ui
            return invoice_ui.back(self)
        if self._current_page == 'account' and getattr(self, '_account_subpage', '') == 'service_order':
            return self.show_account('services')
        if self._current_page == 'account' and getattr(self, '_account_subpage', '') == 'notice_detail':
            return self.show_account('notices')
        if self._current_page == 'lookup' and getattr(self, '_account_subpage', '') == 'detail' and getattr(self, '_stay_detail_origin', False):
            return self.show_account('stays')
        if self._current_page == 'lookup' and getattr(self, '_account_subpage', '') in ('detail', 'change', 'cancel'):
            if self._account_subpage in ('change', 'cancel'):
                return self.show_lookup(self._account_detail_code)
            return self.show_lookup()
        if self._current_page == 'booking':
            from hotel.views.customer.booking_flow import back
            return back(self)
        if self._current_page == 'booking_success':
            return self.show_lookup(getattr(self, '_checkout_code', ''))
        if getattr(self, '_room_detail_open', False):
            self._return_room_list()
            return
        if not self._page_history:
            self.show_home()
            return
        page = self._page_history.pop()
        methods = {'home': self.show_home, 'rooms': self._return_room_list,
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
        section = tk.Frame(self.content, bg=bg, padx=padding, pady=22, highlightbackground=EDGE, highlightthickness=1)
        section.pack(fill='x', padx=32, pady=12)
        section.bind('<Configure>', self._fit_page)
        return section

    def show_account(self, tab='overview'):
        from hotel.views.customer.account_ui import account
        return account(self, tab)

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
            self.show_account('profile')
        except Exception as exc:
            error(self, exc)













