"""Public GrandStay views recreated in native Tkinter from original web templates."""
from __future__ import annotations

from hotel.views.customer.home import CustomerHomeMixin, photo_background
from hotel.views.customer.rooms import CustomerRoomsMixin
from hotel.views.customer.lookup import CustomerLookupMixin
from hotel.views.customer.services import CustomerServicesMixin
from hotel.views.customer.chat import CustomerChatMixin
from hotel.views.customer.profile import CustomerProfileMixin


import customtkinter as ctk
import tkinter as tk
from datetime import date, timedelta
from hotel.models.common import hotel_today
from tkinter import ttk, filedialog

from hotel.views.customer.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT,
                                INK, MUTED, NAVY, WHITE, brand, hotel_art,
                                solid_button, text)
from hotel.views.components.widget_helpers import error, form_dialog, success


class GuestView(CustomerHomeMixin, CustomerRoomsMixin, CustomerLookupMixin, CustomerServicesMixin, CustomerChatMixin, CustomerProfileMixin, ctk.CTkFrame):
    def __init__(self, parent, controller, app):
        super().__init__(parent, fg_color=WHITE, corner_radius=0)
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

        self.canvas.configure(yscrollcommand=scroll_changed)
        scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.content = tk.Frame(self.canvas, bg=WHITE)
        self.window = self.canvas.create_window(0, 0, window=self.content, anchor='nw')
        self.backdrop = tk.Frame(self.content, bg='#f2f5f8')

        def fit_page(event=None):
            from hotel.views.components.scrolling import fit_customer_page
            fit_customer_page(self)

        self._fit_page = fit_page
        self.content.bind('<Configure>', fit_page)
        self.canvas.bind('<Configure>', fit_page)
        self.chat_button = tk.Button(self, text='✦  Tư vấn 24/7', command=self.ask,
            bg=NAVY, fg=WHITE, font=(FONT, 10, 'bold'), relief='flat', bd=0,
            activebackground='#27547a', activeforeground=WHITE,
            cursor='hand2', padx=18, pady=12)
        self.chat_button.configure(text='Hỗ trợ & tư vấn', bg='#842237')
        self.chat_button.place(relx=1, rely=1, x=-23, y=-12, anchor='se')
        self.show_home()
        from hotel.views.components.scrolling import attach
        attach(self.canvas)

    def destroy(self):
        if getattr(self,'_reset_job',None) is not None:
            self.after_cancel(self._reset_job)
            self._reset_job=None
        self.canvas.unbind_all('<MouseWheel>')
        super().destroy()

    def _wheel(self, event):
        return None

    def _make_header(self):
        from hotel.views.customer.travel_ui import header
        return header(self)

    def _remember_page(self, page):
        from hotel.views.customer.travel_ui import remember
        return remember(self, page)

    def _go_back(self):
        from hotel.views.customer.navigation import go_back
        return go_back(self)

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
        from hotel.views.customer.travel_ui import account
        return account(self)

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













