from __future__ import annotations
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from hotel.views.operations_theme import ACCENT, BACKGROUND, DANGER, EDGE, INK, MUTED, NAVY, PANEL_TINT, WHITE, text
from hotel.views.components.widget_helpers import add_tree, center_dialog, choice_id, form_dialog, success


class BillingScreenMixin:
    def _invoice(self):
        row = self._chosen()
        preview=self.c.checkout_preview(row['id'])
        if preview['late_fee'] and not messagebox.askyesno('Phụ phí trả muộn',f"Chốt hóa đơn kèm phụ phí trả muộn {preview['late_fee']:,.0f}đ?",parent=self): return
        invoice_id = self.c.make_invoice(row['id'])
        self._done(f'Đã chốt hóa đơn số {invoice_id}. Sang mục Hóa đơn để thu tiền.')

    def _payment(self):
        row = self._chosen()
        values = form_dialog(self, 'Ghi nhận thanh toán hóa đơn',
            [('amount', 'Số tiền thanh toán (VND)', ''),
             ('method', 'Hình thức', 'cash', ['cash', 'bank_transfer', 'card_manual']),
             ('reference', 'Mã tham chiếu / Số hóa đơn ngân hàng', '')])
        if values is not None:
            self.c.pay(row['id'], values['amount'], values['method'], values['reference'])
            self._done('Đã ghi nhận thanh toán thành công vào hệ thống.')

    def _invoice_pdf(self):
        row = self._chosen()
        path = filedialog.asksaveasfilename(parent=self, defaultextension='.pdf',
            initialfile=f"hoa_don_{row['code']}.pdf", filetypes=[('PDF', '*.pdf')])
        if path:
            self.c.export_invoice(row['id'], path)
            success(self, 'Đã lưu hóa đơn PDF tại:\n' + path)

    def _invoice_email(self):
        row = self._chosen()
        values = form_dialog(self, f"Gửi hóa đơn đơn #{row['code']} qua Email",
            [('email', 'Email người nhận', row.get('customer_email', ''))])
        if values is not None:
            sent_to = self.c.send_invoice_email(row['id'], values.get('email'))
            success(self, f"Đã đưa hóa đơn PDF vào hàng đợi gửi tới: {sent_to}")

    def _invoice_details(self):
        row = self._chosen()
        info = self.c.get_invoice_details(row['id'])

        win = tk.Toplevel(self)
        win.title(f"Chi tiết tài chính hóa đơn #{info['id']} - Đơn {info['code']}")
        win.configure(bg=BACKGROUND)
        win.transient(self.winfo_toplevel())

        body = ttk.Frame(win, padding=20, style='Page.TFrame')
        body.pack(fill='both', expand=True)

        text(body, f"Hóa đơn #{info['id']} · Đơn {info['code']}", 17, NAVY, BACKGROUND, 'bold').pack(anchor='w')
        text(body, f"Khách hàng: {info['customer']}  |  Phòng: {info['room']}", 10, MUTED, BACKGROUND).pack(anchor='w', pady=(2, 14))

        summary = tk.Frame(body, bg=WHITE, highlightthickness=1, highlightbackground=EDGE, padx=14, pady=12)
        summary.pack(fill='x', pady=(0, 14))
        for label, val in [('Tiền phòng', info['room_amount']),
                           ('Tiền dịch vụ', info['services_amount']),
                           ('Điều chỉnh giá lịch sử', info['discount_amount']),
                           ('TỔNG CỘNG', info['total_amount']),
                           ('Đã thu tiền phòng', info['deposit_total']),
                           ('Đã thanh toán thêm', info['payment_total']),
                           ('Thực tế đã thu', info['net_paid']),
                           ('CÒN THIẾU', info['due'])]:
            if label == 'Điều chỉnh giá lịch sử' and val in (None, '', '0 ₫', '0 đ', '0 VND', '0'):
                continue
            is_bold = label in ('TỔNG CỘNG', 'CÒN THIẾU', 'Thực tế đã thu')
            tint = PANEL_TINT if is_bold else WHITE
            line = tk.Frame(summary, bg=tint, padx=8, pady=2)
            line.pack(fill='x', pady=2)
            text(line, label, 10, NAVY if is_bold else INK, tint, 'bold' if is_bold else 'normal').pack(side='left')
            color = DANGER if (label == 'CÒN THIẾU' and not info.get('is_paid', val in ('0 ₫', '0 VND'))) else (ACCENT if is_bold else INK)
            text(line, val, 10, color, tint, 'bold' if is_bold else 'normal').pack(side='right')

        # Lịch sử các khoản thanh toán
        text(body, 'Lịch sử thanh toán', 11, NAVY, BACKGROUND, 'bold').pack(anchor='w', pady=(6, 4))
        tree_frame = ttk.Frame(body, style='Page.TFrame')
        tree_frame.pack(fill='both', expand=True)
        tx_rows = []
        for d in info['deposits']:
            tx_rows.append({'id': f"DEP-{d['id']}", 'type': 'Tiền phòng đã thu', 'amount': d['amount'],
                            'method': d['method'], 'date': d['date'], 'note': d['reference'] or d['status']})
        for p in info['payments']:
            tx_rows.append({'id': f"PAY-{p['id']}", 'type': 'Thanh toán', 'amount': p['amount'],
                            'method': p['method'], 'date': p['date'], 'note': p['reference'] or '-'})

        add_tree(tree_frame, [('id', 'Mã GD', 75), ('type', 'Loại', 85),
                              ('amount', 'Số tiền', 115), ('method', 'Hình thức', 90),
                              ('date', 'Thời gian', 130), ('note', 'Ghi chú', 130)],
                 tx_rows, height=7)

        btn_box = ttk.Frame(body, style='Page.TFrame')
        btn_box.pack(fill='x', pady=(14, 0))
        ttk.Button(btn_box, text='Đóng', command=win.destroy).pack(side='right')
        center_dialog(win, 700, 620)
        win.grab_set()

    def _record_deposit(self):
        rows = [b for b in self.c.table('bookings') if b['status'] in ('pending', 'confirmed', 'checked_in')]
        if not rows: raise ValueError('Không có đơn cần thu tiền phòng.')
        choices = [f"{b['id']} - {b['code']} / {b['customer']}" for b in rows]
        chosen = form_dialog(self, 'Chọn đơn thu đủ tiền phòng', [('booking', 'Đơn đặt phòng', choices[0], choices)])
        if chosen is not None:
            self._collect_room_payment(next(b for b in rows if b['id'] == choice_id(chosen['booking'])))

    def _deposit_pdf(self):
        row = self._chosen()
        path = filedialog.asksaveasfilename(parent=self, defaultextension='.pdf',
            initialfile=f"phieu_coc_{row['code']}.pdf", filetypes=[('PDF', '*.pdf')])
        if path:
            self.c.export_deposit_receipt(row['id'], path)
            success(self, 'Đã xuất phiếu cọc PDF:\n' + path)

    def _deposit_email(self):
        row = self._chosen()
        values = form_dialog(self, f"Gửi phiếu thu cọc đơn #{row['code']}",
            [('email', 'Email khách hàng', row.get('customer_email', ''))])
        if values is not None:
            sent_to = self.c.send_deposit_email(row['id'], values.get('email'))
            success(self, f"Đã đưa phiếu cọc vào hàng đợi gửi tới: {sent_to}")

