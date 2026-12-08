import tkinter as tk
from tkinter import filedialog, ttk

from hotel.views.components.booking_detail import detail_content, display_date
from hotel.views.customer.theme import WHITE, MUTED, solid_button, text
from hotel.views.components.widget_helpers import add_tree, error, success


class CustomerLookupMixin:
    def show_lookup(self, booking_code="", phone=""):
        if not self.c.user:
            self.app.show_login()
            return
        self._remember_page('lookup')
        self._clear()
        self._banner('GRANDSTAY', 'Lịch sử đặt phòng',
                     'Chọn mã đơn để xem các phòng đã đặt và chi tiết thanh toán.')
        section = self._section()
        try:
            rows = self.c.customer_history()
        except Exception as exc:
            error(self, exc)
            return
        if not rows:
            text(section, 'Tài khoản của bạn chưa có đơn đặt phòng nào.', 12, MUTED, WHITE).pack(anchor='w')
            solid_button(section, 'Tìm phòng', self.show_rooms).pack(anchor='w', pady=10)
        else:
            columns = [('code', 'Mã đơn', 145), ('room', 'Phòng đã đặt', 190),
                       ('checkin', 'Ngày nhận', 110), ('checkout', 'Ngày trả', 110),
                       ('status', 'Trạng thái', 130)]
            for row in rows:
                for key in ('checkin', 'checkout'):
                    row[key] = display_date(row[key])
            tree = add_tree(section, columns, rows, height=min(8, len(rows)), row_key='code')
            result = tk.Frame(section, bg=WHITE)
            result.pack(fill='x')

            def show_detail(*_):
                for child in result.winfo_children():
                    child.destroy()
                if not tree.selection():
                    return
                code = tree.selection()[0]
                try:
                    booking = self.c.lookup(code)
                    detail_content(result, booking)
                except Exception as exc:
                    error(self, exc)
                    return

                def payment():
                    from hotel.views.components.booking_payment import show_booking_payment
                    try:
                        show_booking_payment(self, self.c, code, on_verified=lambda _: self.show_lookup(code))
                    except Exception as exc:
                        error(self, exc)

                def invoice():
                    path = filedialog.asksaveasfilename(parent=self, defaultextension='.pdf',
                        initialfile=f'hoa_don_{code}.pdf', filetypes=[('PDF', '*.pdf')])
                    if path:
                        try:
                            self.c.export_invoice(booking['invoice_id'], path)
                            success(self, 'Đã tải hóa đơn PDF: ' + path)
                        except Exception as exc:
                            error(self, exc)

                if booking.get('online_payment'):
                    solid_button(result, 'Thanh toán / kiểm tra đối soát', payment).pack(anchor='w', pady=5)
                if booking.get('has_invoice'):
                    solid_button(result, 'Tải hóa đơn PDF', invoice, light=True).pack(anchor='w', pady=5)

            tree.bind('<<TreeviewSelect>>', show_detail)
            if booking_code and tree.exists(booking_code):
                tree.selection_set(booking_code)
                tree.see(booking_code)
        solid_button(section, 'Liên kết đơn đã đặt tại quầy', self.request_old_history,
                     light=True).pack(anchor='w', pady=12)
        self._footer()
