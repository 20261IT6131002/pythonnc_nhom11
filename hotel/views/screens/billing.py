from __future__ import annotations
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from hotel.views.operations_theme import ACCENT, BACKGROUND, DANGER, EDGE, INK, MUTED, NAVY, PANEL_TINT, WHITE, text
from hotel.views.components.widget_helpers import add_tree, center_dialog, choice_id, form_dialog, success


class BillingScreenMixin:
    def _review_online_payment(self):
        rows = self.c.online_payment_queue()
        if not rows:
            raise ValueError('Không có yêu cầu thanh toán online chờ đối soát.')
        choices=[f"{r['booking_id']} - {r['code']} / {r['customer']} / {r['state']}" for r in rows]
        selected=form_dialog(self,'Yêu cầu thanh toán online',[('booking','Chọn đơn',choices[0],choices)])
        if selected is None: return
        item=next(r for r in rows if r['booking_id']==choice_id(selected['booking']))
        if item['state']=='expired':
            values=form_dialog(self,'Đơn hết hạn · Đối soát khoản tiền đến muộn',[('action','Kết quả','Chưa nhận tiền',['Chưa nhận tiền','Đã nhận chuyển khoản']),('amount','Số tiền thực nhận',''),('reference','Mã giao dịch',item['reference']),('note','Ghi chú xử lý','')])
            if values is not None:
                approve = values['action']=='Đã nhận chuyển khoản'
                if approve and not messagebox.askyesno('Xác nhận','Đã kiểm tra tiền thực nhận? Đơn sẽ hủy, không giữ lại phòng. Giao dịch đến muộn cần liên hệ lễ tân xử lý ngoài hệ thống.',parent=self): return
                self.c.review_booking_payment(item['booking_id'],approve,values['amount'],values['reference'],values['note'])
                self._done('Đã ghi nhận khoản tiền đến muộn. Lễ tân xử lý trực tiếp với khách ngoài hệ thống.' if approve else 'Đã lưu kết quả đối soát.')
            return
        values=form_dialog(self,'Đối soát thanh toán tiền phòng',[
            ('code','Mã đơn',item['code'],[item['code']]),
            ('required','Số tiền cần thu',item['amount'],[item['amount']]),
            ('method','Hình thức',item['method'],[item['method']]),
            ('claimed','Mã khách gửi',item['reference'],[item['reference']]),
            ('action','Kết quả kiểm tra','Chưa kiểm tra',['Chưa kiểm tra','Đã nhận đủ tiền','Từ chối']),
            ('amount','Số tiền thực nhận (VND)',''),
            ('reference','Mã giao dịch/phiếu thu đối soát',''),
            ('note','Lý do từ chối','')])
        if values is None or values['action']=='Chưa kiểm tra': return
        approve=values['action']=='Đã nhận đủ tiền'
        if approve and not messagebox.askyesno('Xác nhận đối soát','Bạn đã kiểm tra ngân hàng hoặc tiền mặt thực nhận? Chỉ xác nhận khi tiền thực sự đã về.',parent=self): return
        result=self.c.review_booking_payment(item['booking_id'],approve,values['amount'],values['reference'],values['note'])
        self._done('Đã xác minh thanh toán và xác nhận đặt phòng.' if result['state']=='verified' else 'Đã lưu kết quả đối soát.')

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
                           ('Giảm giá', info['discount_amount']),
                           ('TỔNG CỘNG', info['total_amount']),
                           ('Đã đặt cọc', info['deposit_total']),
                           ('Đã thanh toán thêm', info['payment_total']),
                           ('Thực tế đã thu', info['net_paid']),
                           ('CÒN THIẾU', info['due'])]:
            is_bold = label in ('TỔNG CỘNG', 'CÒN THIẾU', 'Thực tế đã thu')
            tint = PANEL_TINT if is_bold else WHITE
            line = tk.Frame(summary, bg=tint, padx=8, pady=2)
            line.pack(fill='x', pady=2)
            text(line, label, 10, NAVY if is_bold else INK, tint, 'bold' if is_bold else 'normal').pack(side='left')
            color = DANGER if (label == 'CÒN THIẾU' and not info.get('is_paid', val in ('0 ₫', '0 VND'))) else (ACCENT if is_bold else INK)
            text(line, val, 10, color, tint, 'bold' if is_bold else 'normal').pack(side='right')

        # Lịch sử các khoản thanh toán
        text(body, 'Lịch sử thanh toán & đặt cọc', 11, NAVY, BACKGROUND, 'bold').pack(anchor='w', pady=(6, 4))
        tree_frame = ttk.Frame(body, style='Page.TFrame')
        tree_frame.pack(fill='both', expand=True)
        tx_rows = []
        for d in info['deposits']:
            tx_rows.append({'id': f"DEP-{d['id']}", 'type': 'Tiền cọc', 'amount': d['amount'],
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
        """Mở form thu tiền đặt cọc."""
        # Lấy danh sách booking chưa thanh toán hoặc đang active
        choices = [f"{b['id']} - {b['code']} / {b['customer']} (P.{b['room']})"
                   for b in self.c.table('bookings') if b['status'] in ('pending', 'confirmed', 'checked_in')]
        if not choices:
            raise ValueError('Không có đơn đặt phòng nào cần thu cọc.')
        try:
            default_amount = str(int(self.c.suggested_deposit(choice_id(choices[0]))))
        except Exception:
            default_amount = ''
        values = form_dialog(self, 'Ghi nhận thu tiền đặt cọc',
            [('booking', 'Đơn đặt phòng', choices[0], choices),
             ('amount', 'Số tiền cọc (VND)', default_amount),
             ('method', 'Hình thức thu', 'cash', ['cash', 'bank_transfer', 'card_manual']),
             ('reference', 'Mã giao dịch / Ngân hàng', ''),
             ('notes', 'Ghi chú', '')])
        if values is not None:
            booking_id = choice_id(values['booking'])
            deposit_id = self.c.record_deposit(booking_id, values['amount'], values['method'],
                                               values['reference'], values['notes'])
            self._done(f"Đã ghi nhận đặt cọc thành công! (Mã phiếu: DEP-{deposit_id})")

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

