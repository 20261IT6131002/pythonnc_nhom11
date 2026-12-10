"""Admin-only hotel configuration UI (N1)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from hotel.views.components.widget_helpers import success
from hotel.views.operations_theme import BACKGROUND, EDGE, NAVY, WHITE, text


SECTIONS = (
    ('Thông tin khách sạn', (
        ('hotel_name', 'Tên khách sạn'),
        ('hotel_address', 'Địa chỉ'),
        ('hotel_phone', 'Điện thoại'),
    )),
    ('Nhận và trả phòng', (
        ('checkin_time', 'Giờ nhận phòng (HH:MM)'),
        ('checkout_time', 'Giờ trả phòng (HH:MM)'),
        ('early_checkin_fee', 'Phụ phí nhận sớm / đơn (VND)'),
        ('late_checkout_fee', 'Phụ phí trả muộn / đơn (VND)'),
    )),
)
DEFAULTS = {'early_checkin_fee': '0', 'late_checkout_fee': '0'}


class AdminSettingsMixin:
    def _settings(self):
        values = self.c.get_settings()
        buttons = ttk.Frame(self.body, style='Page.TFrame')
        buttons.pack(side='bottom', fill='x', pady=(12, 0))
        holder = tk.Frame(self.body, bg=BACKGROUND)
        holder.pack(fill='both', expand=True)
        canvas = tk.Canvas(holder, bg=BACKGROUND, highlightthickness=0, bd=0)
        scroll = ttk.Scrollbar(holder, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        panel = tk.Frame(canvas, bg=BACKGROUND)
        window = canvas.create_window(0, 0, anchor='nw', window=panel)
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure(window, width=event.width))
        panel.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        panel.columnconfigure((0, 1), weight=1, uniform='settings')
        fields = {}
        for index, (title, entries) in enumerate(SECTIONS):
            card = tk.Frame(panel, bg=WHITE, highlightbackground=EDGE, highlightthickness=1, padx=14, pady=12)
            card.grid(row=index // 2, column=index % 2, sticky='nsew', padx=(0, 10), pady=(0, 10))
            text(card, title, 13, NAVY, WHITE, 'bold').pack(anchor='w', pady=(0, 7))
            for key, label in entries:
                ttk.Label(card, text=label).pack(anchor='w', pady=(2, 2))
                value = tk.StringVar(master=card, value=values.get(key, DEFAULTS.get(key, '')))
                ttk.Entry(card, textvariable=value, width=25).pack(fill='x', pady=(0, 6))
                fields[key] = value

        card = tk.Frame(panel, bg=WHITE, highlightbackground=EDGE, highlightthickness=1, padx=14, pady=12)
        card.grid(row=1, column=0, columnspan=2, sticky='ew', padx=(0, 10), pady=(0, 10))
        text(card, 'Thanh toán trực tuyến', 13, NAVY, WHITE, 'bold').pack(anchor='w')
        text(card, 'VNPay được cấu hình trong .env; không nhập tài khoản ngân hàng tại đây.', 10, NAVY, WHITE, wraplength=540, justify='left').pack(anchor='w', pady=(6, 3))
        from hotel.services import vnpay
        text(card, 'Đã cấu hình VNPay' if vnpay.is_configured() else 'Chưa cấu hình VNPay', 10, NAVY, WHITE).pack(anchor='w')
        ttk.Button(card, text='Đổi mật khẩu Admin', command=self.app.change_password).pack(anchor='w', pady=(12, 0))

        def wheel(event):
            direction = -1 if getattr(event, 'num', 0) == 4 or getattr(event, 'delta', 0) > 0 else 1
            canvas.yview_scroll(direction * 3, 'units')

        def bind_wheel(widget):
            for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(event, wheel)
            for child in widget.winfo_children():
                bind_wheel(child)

        bind_wheel(canvas)

        def save():
            self.c.save_settings({key: field.get() for key, field in fields.items()})
            success(self, 'Cấu hình khách sạn đã được lưu trong MySQL.')

        self._button(buttons, 'Lưu cấu hình', save, True)
