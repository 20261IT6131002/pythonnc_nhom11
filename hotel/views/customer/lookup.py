from __future__ import annotations
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk, filedialog
from hotel.views.components.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT, INK, MUTED, NAVY, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, hotel_art, solid_button, text)
from hotel.views.components.widget_helpers import (add_tree, choice_id, error, form_dialog, success, pretty)


class CustomerLookupMixin:
    def show_lookup(self, booking_code="", phone=""):
        self._remember_page('lookup')
        self._clear()
        self._banner('GRANDSTAY RESERVATION', 'Tra cứu đặt phòng',
                     'Nhập mã đơn và số điện thoại đã sử dụng khi đặt phòng.')
        section = self._section()
        card = tk.Frame(section, bg=WHITE, highlightbackground=EDGE,
                        highlightthickness=1, padx=28, pady=26)
        card.pack(anchor='center', fill='x', padx=60)
        text(card, 'Tra cứu đặt phòng của bạn', 17, NAVY, WHITE, 'bold').pack(anchor='w')
        text(card, 'Thông tin đặt phòng được bảo vệ bằng mã đơn và số điện thoại.',
             10, MUTED, WHITE).pack(anchor='w', pady=(6, 22))
        code_var, phone_var = tk.StringVar(value=booking_code), tk.StringVar(value=phone)
        for label, var in [('Mã đặt phòng', code_var), ('Số điện thoại', phone_var)]:
            text(card, label, 10, INK, WHITE, 'bold').pack(anchor='w', pady=(10, 6))
            ttk.Entry(card, textvariable=var).pack(fill='x', ipady=7)
        result = tk.Frame(card, bg=WHITE)
        result.pack(fill='x', pady=(18, 0))

        def lookup():
            try:
                booking = self.c.lookup(code_var.get(), phone_var.get())
                for child in result.winfo_children():
                    child.destroy()
                from hotel.views.components.booking_detail import detail_content
                detail_content(result, booking)

                if booking.get('online_payment'):
                    def open_payment():
                        from hotel.views.components.booking_payment import show_booking_payment
                        try:
                            if not self.c.user:
                                try:
                                    self.c.booking_payment_status(booking['code'])
                                except PermissionError:
                                    self.c.request_guest_payment_otp(booking['code'],phone_var.get())
                                    otp=form_dialog(self,'Xác minh email của đơn',[('otp','OTP gửi tới email đặt phòng','')])
                                    if otp is None: return
                                    self.c.verify_guest_payment_otp(booking['code'],phone_var.get(),otp['otp'])
                            show_booking_payment(self,self.c,booking['code'],on_verified=lambda _: lookup())
                        except Exception as exc: error(self,exc)
                    solid_button(result,'Thanh toán / kiểm tra đối soát →',open_payment).pack(anchor='w',pady=(10,0))
                if booking.get('has_invoice'):
                    def download_invoice():
                        path = filedialog.asksaveasfilename(
                            parent=self, defaultextension='.pdf',
                            initialfile=f"hoa_don_{booking['code']}.pdf",
                            filetypes=[('PDF', '*.pdf')])
                        if path:
                            self.c.export_invoice(booking['invoice_id'], path, code=code_var.get(), phone=phone_var.get())
                            success(self, 'Đã tải hóa đơn PDF:\n' + path)
                    solid_button(result, 'Tải hóa đơn PDF ↗', download_invoice, light=True).pack(anchor='w', pady=(10, 0))
            except Exception as exc:
                for child in result.winfo_children():
                    child.destroy()
                text(result, str(exc), 10, '#a33b32', WHITE, wraplength=600).pack(anchor='w')

        solid_button(card, 'Tra cứu →', lookup).pack(anchor='w', pady=(20, 0))
        if booking_code and phone:
            lookup()
        self._footer()
