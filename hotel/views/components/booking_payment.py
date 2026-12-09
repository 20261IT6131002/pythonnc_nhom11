"""Shared VNPay online prepayment window for regular bookings, chatbot and lookup."""
from decimal import Decimal
import tkinter as tk
from tkinter import ttk, filedialog
import webbrowser
from hotel.views.components.widget_helpers import error

NAVY = '#064879'
WHITE = '#ffffff'
MUTED = '#526b80'
GREEN = '#087b52'
WARN = '#b45532'


def show_booking_payment(parent, controller, code, on_verified=None):
    from hotel.services.vnpay import VNPayCallbackServer

    data = controller.booking_payment_status(code)
    dlg = tk.Toplevel(parent)
    dlg.title('GrandStay · Thanh toán đặt phòng VNPay')
    dlg.transient(parent.winfo_toplevel())
    dlg.configure(bg=WHITE)
    from hotel.views.components.widget_helpers import center_dialog
    center_dialog(dlg, 630, 690)
    dlg.minsize(510, 520)

    header = tk.Frame(dlg, bg=NAVY, padx=22, pady=16)
    header.pack(fill='x')
    tk.Label(header, text='Thanh toán an toàn qua VNPay', bg=NAVY, fg=WHITE, font=('Segoe UI', 15, 'bold')).pack(anchor='w')
    tk.Label(header, text='GrandStay · Thanh toán trực tuyến qua cổng VNPay (tự động xác nhận)',
             bg=NAVY, fg='#d7e3ee', font=('Segoe UI', 10)).pack(anchor='w')

    body = tk.Frame(dlg, bg=WHITE, padx=24, pady=14)
    body.pack(fill='both', expand=True)

    def label(text, bold=False, color=NAVY):
        w = tk.Label(body, text=text, bg=WHITE, fg=color,
                     font=('Segoe UI', 11, 'bold' if bold else 'normal'),
                     justify='left', wraplength=500)
        w.pack(anchor='w', pady=3)
        return w

    label(f"Mã tham chiếu: {code} · Phòng {data['room']}", True)
    label(f"{data['checkin']} → {data['checkout']} · {data['guests']} khách")

    def fmt(value):
        return f'{Decimal(value):,.0f} VND'

    label('Tiền phòng: ' + fmt(data['room_amount']))
    label('Giảm giá: ' + fmt(data['discount']))
    label('Số tiền cần thanh toán: ' + fmt(data['amount']), True, GREEN)

    if data['state'] == 'verified':
        label('Tiền phòng hiện tại: ' + fmt(data.get('current_total', data['amount'])))
        label('Đã thu: ' + fmt(data.get('net_paid', '0')) + ' · Còn thiếu: ' + fmt(data.get('balance_due', '0')))
        label('Tiền thừa (nếu có): ' + fmt(data.get('excess', '0')))

    timer = label('', True, WARN)
    status = label('', True)

    info_box = tk.Frame(body, bg='#f4f7fa', padx=14, pady=12, highlightbackground='#dce4ec', highlightthickness=1)
    info_box.pack(fill='x', pady=8)
    info_text = tk.Label(
        info_box,
        text='• Hệ thống chỉ nhận thanh toán trực tuyến qua cổng VNPay (không thanh toán trực tiếp tại quầy).\n'
             '• Nhấn nút bên dưới để mở trình duyệt đến VNPay Sandbox; sau khi hoàn tất, đơn sẽ tự động xác nhận.',
        bg='#f4f7fa', fg=MUTED, font=('Segoe UI', 9), justify='left', wraplength=480,
    )
    info_text.pack(anchor='w')

    callback_server = None

    def stop_server():
        nonlocal callback_server
        srv = callback_server
        callback_server = None
        if srv is not None:
            srv.close()

    def close_dialog():
        stop_server()
        if dlg.winfo_exists():
            dlg.destroy()

    dlg.protocol('WM_DELETE_WINDOW', close_dialog)
    dlg.bind('<Destroy>', lambda e: stop_server() if e.widget is dlg else None)

    def handle_vnpay_return(params):
        res = controller.complete_vnpay_payment(code, params)
        st = res.get('state')
        if st == 'verified':
            return (True, 'Thanh toán VNPay thành công!',
                    f"Đơn {code} đã được xác nhận thanh toán {Decimal(res['amount']):,.0f} VND.")
        if st == 'late_received':
            return (False, 'Giao dịch đến sau khi hết hạn giữ chỗ',
                    f"Đơn {code} đã hết thời gian giữ phòng 15 phút. Khoản tiền đã được ghi nhận, vui lòng liên hệ lễ tân để xử lý.")
        return (False, 'Thanh toán chưa hoàn tất',
                res.get('review_note') or 'Giao dịch không thành công. Bạn có thể thử thanh toán lại trong thời gian giữ chỗ.')

    def pay_vnpay():
        nonlocal callback_server
        try:
            if callback_server is None:
                callback_server = VNPayCallbackServer(handle_vnpay_return)
                callback_server.start()
            prepared = controller.start_vnpay_payment(code, callback_server.return_url)
            apply(prepared['snapshot'])
            status.config(text='Đang chờ thanh toán trên trình duyệt VNPay...', fg=NAVY)
            webbrowser.open(prepared['url'])
        except Exception as exc:
            error(dlg, exc)

    actions = tk.Frame(body, bg=WHITE)
    actions.pack(fill='x', pady=8)
    btn = tk.Button(actions, text='Thanh toán qua VNPay →', command=pay_vnpay,
                    bg='#ef531b', fg=WHITE, bd=0, padx=16, pady=12, font=('Segoe UI', 10, 'bold'), cursor='hand2')
    btn.pack(side='left')

    def copy_code():
        dlg.clipboard_clear()
        dlg.clipboard_append(code)

    ttk.Button(actions, text='Sao chép mã', command=copy_code).pack(side='left', padx=8)
    ttk.Button(actions, text='Đóng', command=close_dialog).pack(side='right')

    def receipt():
        path = filedialog.asksaveasfilename(parent=dlg, defaultextension='.pdf',
                                            initialfile=f'phieu_thu_{code}.pdf',
                                            filetypes=[('PDF', '*.pdf')])
        if path:
            try:
                controller.export_booking_payment_receipt(code, path)
            except Exception as exc:
                error(dlg, exc)

    receipt_button = ttk.Button(body, text='Tải phiếu thu PDF', command=receipt)
    label('Không thanh toán khi đơn hết hạn. Nếu giao dịch trừ tiền sau khi hết hạn giữ chỗ, liên hệ lễ tân để xử lý.', False, MUTED)

    delivered = False

    def apply(item):
        nonlocal delivered
        st = item['state']
        seconds = item['seconds']
        vnp_ready = bool(item.get('vnpay_configured', True))
        timer.config(text=(f'Giữ phòng còn {seconds // 60:02d}:{seconds % 60:02d}' if st in ('awaiting', 'submitted', 'rejected') else ''))
        labels = {
            'awaiting': 'Chờ thanh toán qua VNPay',
            'submitted': 'Đã khởi tạo phiên VNPay · Chờ hoàn tất trên trình duyệt',
            'rejected': item.get('review_note') or 'Thanh toán chưa thành công · Vui lòng thử lại',
            'verified': f'✓ ĐẶT PHÒNG THÀNH CÔNG · Mã: {code}',
            'expired': 'Hết hạn giữ phòng · Không thanh toán thêm',
            'cancelled': 'Đơn đã hủy',
            'late_received': 'Đã nhận tiền VNPay sau hạn · Liên hệ lễ tân để xử lý',
            'late_refunded': 'Đã xử lý tiền chuyển đến muộn',
        }
        status.config(text=labels.get(st, st), fg=GREEN if st == 'verified' else (WARN if st in ('rejected', 'expired', 'late_received') else NAVY))

        from hotel.views.grandstay_ui import payment_banner
        payment_banner(status, st, code)
        can_pay = st in ('awaiting', 'rejected') and vnp_ready
        if not vnp_ready and st in ('awaiting', 'rejected'):
            info_text.config(text='Cổng VNPay chưa được cấu hình (thiếu VNPAY_TMN_CODE / VNPAY_HASH_SECRET trong .env).', fg=WARN)
        btn.config(
            state='normal' if can_pay else 'disabled',
            text='Thanh toán lại qua VNPay →' if st == 'rejected' else 'Thanh toán qua VNPay →',
        )
        if not can_pay and st in ('verified', 'expired', 'cancelled', 'late_received', 'late_refunded'):
            if info_box.winfo_ismapped():
                info_box.pack_forget()
        elif not info_box.winfo_ismapped():
            info_box.pack(fill='x', pady=8, before=actions)

        if st == 'verified' and item.get('deposit_id') and not receipt_button.winfo_ismapped():
            receipt_button.pack(anchor='w', pady=5)
        if st == 'verified' and not delivered:
            delivered = True
            stop_server()
            if on_verified:
                on_verified(item)
        return st

    def poll():
        if not dlg.winfo_exists():
            return
        try:
            st = apply(controller.booking_payment_status(code))
            if st not in ('verified', 'cancelled', 'late_refunded'):
                dlg.after(1000, poll)
        except Exception as exc:
            status.config(text='Không thể kiểm tra trạng thái: ' + str(exc))
            btn.config(state='disabled')
            dlg.after(3000, poll)

    apply(data)
    if data['state'] not in ('verified', 'expired', 'cancelled'):
        dlg.after(1000, poll)
    dlg.lift()
    return dlg
