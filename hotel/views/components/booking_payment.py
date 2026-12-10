"""Shared VNPay online prepayment window for regular bookings, chatbot and lookup."""
from decimal import Decimal
import tkinter as tk
from hotel.views.components.presentation import display_datetime
from tkinter import ttk, filedialog, messagebox
import webbrowser
from hotel.views.components.widget_helpers import error

NAVY = '#4e2221'
WHITE = '#ffffff'
MUTED = '#805b5a'
GREEN = '#147b55'
WARN = '#b45532'


def show_booking_payment(parent, controller, code, on_verified=None, *, checkout=False):
    from hotel.services.vnpay import VNPayCallbackServer

    data = controller.booking_payment_status(code)
    dlg = tk.Toplevel(parent)
    dlg.title('GrandStay · Thanh toán đặt phòng VNPay')
    dlg.transient(parent.winfo_toplevel())
    dlg.configure(bg=WHITE)
    if checkout:
        w=min(1040, dlg.winfo_screenwidth()-60); h=min(660, dlg.winfo_screenheight()-90)
        dlg.geometry(f'{w}x{h}+{(dlg.winfo_screenwidth()-w)//2}+{max(0,(dlg.winfo_screenheight()-h)//2-20)}')
        dlg.minsize(min(760,w),min(480,h))
    else:
        dlg.geometry('570x640')
        dlg.minsize(510, 580)

    header = tk.Frame(dlg, bg=NAVY, padx=22, pady=16)
    header.pack(fill='x')
    tk.Label(header, text='THANH TOÁN ĐẶT PHÒNG · VNPAY', bg=NAVY, fg=WHITE, font=('Segoe UI', 15, 'bold')).pack(anchor='w')
    tk.Label(header, text='GrandStay · Thanh toán trực tuyến qua cổng VNPay (tự động xác nhận)',
             bg=NAVY, fg='#eee6e3', font=('Segoe UI', 10)).pack(anchor='w')

    if checkout:
        from hotel.views.customer.booking_flow import steps, card, heading, line
        from hotel.views.customer.theme import BACKGROUND
        outer=tk.Frame(dlg,bg=BACKGROUND);outer.pack(fill='both',expand=True)
        canvas=tk.Canvas(outer,bg=BACKGROUND,bd=0,highlightthickness=0,yscrollincrement=1)
        scroll=ttk.Scrollbar(outer,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
        panel=tk.Frame(canvas,bg=BACKGROUND,padx=24,pady=18);win=canvas.create_window(0,0,window=panel,anchor='nw')
        panel.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width))
        def wheel(e):
            delta=-60 if getattr(e,'num',None)==4 else 60 if getattr(e,'num',None)==5 else -int(e.delta/2)
            canvas.yview_scroll(delta,'units')
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):dlg.bind(event,wheel,add='+')
        steps(panel,3);heading(panel,'Thanh toán đơn đặt phòng',BACKGROUND,25)
        tk.Label(panel,text='Đơn chỉ được xác nhận sau khi hệ thống xác minh thanh toán.',bg=BACKGROUND,fg=MUTED,font=('Segoe UI',10),anchor='w').pack(fill='x',pady=(0,14))
        columns=tk.Frame(panel,bg=BACKGROUND);columns.pack(fill='x');columns.columnconfigure(0,weight=3,uniform='pay');columns.columnconfigure(1,weight=2,uniform='pay')
        body=card(columns);body.grid(row=0,column=0,sticky='new',padx=(0,12));summary=card(columns);summary.grid(row=0,column=1,sticky='new')
        heading(body,'Phương thức thanh toán',size=17);line(body)
        heading(summary,'Chi tiết thanh toán',size=17);line(summary)
    else:
        body = tk.Frame(dlg, bg=WHITE, padx=24, pady=14)
        body.pack(fill='both', expand=True)
        summary=body

    def label(text, bold=False, color=NAVY, target=None):
        w = tk.Label(target if target is not None else body, text=text, bg=WHITE, fg=color,
                     font=('Segoe UI', 11, 'bold' if bold else 'normal'),
                     justify='left', wraplength=(280 if checkout and target is summary else 390 if checkout else 500))
        w.pack(anchor='w', pady=3)
        return w

    label(f"Mã tham chiếu: {code} · Phòng {data['room']}", True, target=summary)
    label(f"{display_datetime(data['checkin'])} → {display_datetime(data['checkout'])} · {data['guests']} khách", target=summary)

    def fmt(value):
        return f'{Decimal(value):,.0f} VND'

    label('Tiền phòng: ' + fmt(data['room_amount']), target=summary)
    if Decimal(data.get('discount', '0')):
        label('Điều chỉnh giá lịch sử: ' + fmt(data['discount']), target=summary)
    label('Số tiền cần thanh toán: ' + fmt(data['amount']), True, GREEN, target=summary)

    if data['state'] == 'verified':
        label('Tiền phòng hiện tại: ' + fmt(data.get('current_total', data['amount'])))
        label('Đã thu: ' + fmt(data.get('net_paid', '0')) + ' · Còn thiếu: ' + fmt(data.get('balance_due', '0')))
        label('Tiền thừa (nếu có): ' + fmt(data.get('excess', '0')))

    if checkout:
        tk.Label(body,text='VNPay · Thanh toán trực tuyến',bg='#faf6f3',fg=NAVY,font=('Segoe UI',12,'bold'),padx=12,pady=12,anchor='w').pack(fill='x',pady=(0,12))
    timer = label('', True, WARN)
    status = label('', True)

    info_box = tk.Frame(body, bg='#f4f7fa', padx=14, pady=12, highlightbackground='#ece6e5', highlightthickness=1)
    info_box.pack(fill='x', pady=8)
    info_text = tk.Label(
        info_box,
        text='• Hệ thống chỉ nhận thanh toán trực tuyến qua cổng VNPay (không thanh toán trực tiếp tại quầy).\n'
             '• Nhấn nút bên dưới để mở trình duyệt đến VNPay Sandbox; sau khi hoàn tất, đơn sẽ tự động xác nhận.',
        bg='#f4f7fa', fg=MUTED, font=('Segoe UI', 9), justify='left', wraplength=365 if checkout else 480,
    )
    info_text.pack(anchor='w')

    callback_server = None
    poll_job = None

    def stop_server():
        nonlocal callback_server
        srv = callback_server
        callback_server = None
        if srv is not None:
            srv.close()

    def close_dialog():
        try:
            waiting = controller.booking_payment_status(code)['state'] == 'submitted'
        except Exception:
            waiting = True
        if waiting and not messagebox.askyesno('Chờ ngân hàng', 'Đóng cửa sổ có thể làm mất phản hồi VNPay. Không thanh toán lại nếu chưa có kết quả. Bạn vẫn muốn đóng?', parent=dlg):
            return
        stop_server()
        if dlg.winfo_exists():
            dlg.destroy()

    dlg.protocol('WM_DELETE_WINDOW', close_dialog)
    def on_destroy(event):
        if event.widget is dlg:
            if poll_job is not None:
                try: dlg.after_cancel(poll_job)
                except tk.TclError: pass
            stop_server()
    dlg.bind('<Destroy>', on_destroy)

    def handle_vnpay_return(params):
        res = controller.complete_vnpay_payment(code, params)
        st = res.get('state')
        if st == 'verified':
            return (True, 'Thanh toán VNPay thành công!',
                    f"Đơn {code} đã được xác nhận thanh toán {Decimal(res['amount']):,.0f} VND.")
        if st == 'late_received':
            return (False, 'Giao dịch đến sau khi hết hạn giữ chỗ',
                    f"Đơn {code} đã hết thời gian giữ phòng 15 phút. Khoản tiền đã được ghi nhận để lưu lịch sử giao dịch ngoại lệ.")
        return (False, 'Thanh toán chưa hoàn tất',
                res.get('review_note') or 'Chưa xác định kết quả. Không thanh toán lại.')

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
                    bg=NAVY, fg=WHITE, bd=0, padx=16, pady=9, font=('Segoe UI', 10, 'bold'), cursor='hand2')
    btn.pack(fill='x',pady=(0,8)) if checkout else btn.pack(side='left')

    def copy_code():
        dlg.clipboard_clear()
        dlg.clipboard_append(code)

    secondary = tk.Frame(actions,bg=WHITE) if checkout else actions
    if checkout: secondary.pack(fill='x')
    ttk.Button(secondary, text='Sao chép mã', command=copy_code).pack(side='left', padx=8)
    ttk.Button(secondary, text='Về lịch sử đặt phòng' if checkout else 'Đóng', command=close_dialog).pack(side='right')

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
    label('Không thanh toán khi đơn hết hạn. Nếu giao dịch trừ tiền sau khi hết hạn giữ chỗ, liên hệ lễ tân để được hỗ trợ.', False, MUTED)

    delivered = False

    def apply(item):
        nonlocal delivered
        st = item['state']
        seconds = item['seconds']
        vnp_ready = bool(item.get('vnpay_configured', True))
        timer.config(text=(f'Giữ phòng còn {seconds // 60:02d}:{seconds % 60:02d}' if st in ('awaiting', 'submitted', 'rejected') else ''))
        labels = {
            'awaiting': 'Chờ thanh toán qua VNPay',
            'submitted': 'Chờ kết quả ngân hàng · Không thanh toán lại.',
            'rejected': item.get('review_note') or 'Thanh toán chưa thành công · Vui lòng thử lại',
            'verified': f'✓ ĐẶT PHÒNG THÀNH CÔNG · Mã: {code}',
            'expired': 'Hết hạn giữ phòng · Không thanh toán thêm',
            'cancelled': 'Đơn đã hủy',
            'late_received': 'Đã nhận tiền VNPay sau hạn · Liên hệ lễ tân',
            'late_refunded': 'Đã hoàn tiền chuyển đến muộn',
        }
        if st=='submitted' and seconds<=0:
            labels['submitted']='Hết hạn giữ phòng · Chưa có kết quả ngân hàng. Không thanh toán lại.'
        status.config(text=labels.get(st, st), fg=GREEN if st == 'verified' else (WARN if st in ('rejected', 'expired', 'late_received') else NAVY))

        can_pay = st in ('awaiting', 'rejected') and vnp_ready and seconds > 0 and (st!='rejected' or not item.get('reference') or (item.get('review_note') or '').startswith('VNPay xác nhận giao dịch lỗi.'))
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
        nonlocal poll_job
        poll_job = None
        if not dlg.winfo_exists():
            return
        try:
            st = apply(controller.booking_payment_status(code))
            if st not in ('verified', 'cancelled', 'late_refunded'):
                poll_job = dlg.after(1000, poll)
        except Exception as exc:
            status.config(text='Không thể kiểm tra trạng thái: ' + str(exc))
            btn.config(state='disabled')
            poll_job = dlg.after(3000, poll)

    apply(data)
    if data['state'] not in ('verified', 'expired', 'cancelled'):
        poll_job = dlg.after(1000, poll)
    dlg.lift()
    if checkout:
        dlg.grab_set()
    return dlg
