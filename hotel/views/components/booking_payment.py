"""Shared payment window for regular bookings, chatbot and lookup."""
from decimal import Decimal
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from hotel.views.components.widget_helpers import error

NAVY='#18354e'
WHITE='#ffffff'
MUTED='#526b80'
GREEN='#147b55'


def show_booking_payment(parent, controller, code, on_verified=None):
    data = controller.booking_payment_status(code)
    dlg = tk.Toplevel(parent)
    dlg.title('GrandStay · Thanh toán đặt phòng')
    dlg.transient(parent.winfo_toplevel())
    dlg.configure(bg=WHITE)
    dlg.geometry('570x680')
    dlg.minsize(510,620)
    header = tk.Frame(dlg,bg=NAVY,padx=22,pady=16)
    header.pack(fill='x')
    tk.Label(header,text='THANH TOÁN ĐẶT PHÒNG',bg=NAVY,fg=WHITE,font=('Segoe UI',16,'bold')).pack(anchor='w')
    tk.Label(header,text='GrandStay · Xác minh giao dịch trước khi xác nhận đơn',bg=NAVY,fg='#d7e3ee',font=('Segoe UI',10)).pack(anchor='w')
    body = tk.Frame(dlg,bg=WHITE,padx=24,pady=14)
    body.pack(fill='both',expand=True)
    def label(text, bold=False, color=NAVY):
        w=tk.Label(body,text=text,bg=WHITE,fg=color,font=('Segoe UI',11,'bold' if bold else 'normal'),justify='left',wraplength=500)
        w.pack(anchor='w',pady=3)
        return w
    label(f"Mã tham chiếu: {code} · Phòng {data['room']}",True)
    label(f"{data['checkin']} → {data['checkout']} · {data['guests']} khách")
    def fmt(value): return f'{Decimal(value):,.0f} VND'
    label('Tiền phòng: '+fmt(data['room_amount']))
    label('Giảm giá: '+fmt(data['discount']))
    label('Số tiền yêu cầu ban đầu: '+fmt(data['amount']),True,GREEN)
    if data['state'] == 'verified':
        label('Tiền phòng hiện tại: '+fmt(data.get('current_total',data['amount'])))
        label('Đã thu: '+fmt(data.get('net_paid','0'))+' · Còn thiếu: '+fmt(data.get('balance_due','0')))
        label('Tiền thừa (nếu có): '+fmt(data.get('excess','0')))
    timer=label('',True,'#b45532')
    status=label('',True)
    form=tk.Frame(body,bg=WHITE)
    form.pack(fill='x',pady=8)
    has_bank=all(data[k] for k in ('bank_name','bank_account','bank_holder'))
    method=tk.StringVar(value=data['method'] or ('bank_transfer' if has_bank else 'cash'))
    ref=tk.StringVar(value=data['reference'])
    ttk.Radiobutton(form,text='Chuyển khoản ngân hàng',variable=method,value='bank_transfer',state='normal' if has_bank else 'disabled').pack(anchor='w')
    ttk.Radiobutton(form,text='Thanh toán trực tiếp tại quầy',variable=method,value='cash').pack(anchor='w')
    bank_info=tk.Label(form,bg=WHITE,fg=MUTED,justify='left',wraplength=490,font=('Segoe UI',10))
    bank_info.pack(anchor='w',pady=5)
    ttk.Label(form,text='Mã giao dịch ngân hàng (sau khi thực sự chuyển tiền)').pack(anchor='w')
    entry=ttk.Entry(form,textvariable=ref)
    entry.pack(fill='x',pady=5)
    def method_changed(*_):
        if method.get()=='bank_transfer':
            bank_info.config(text=f"Ngân hàng: {data['bank_name']}\nSTK: {data['bank_account']} · {data['bank_holder']}\nNội dung chuyển khoản: {code}")
            entry.config(state='normal')
        else:
            bank_info.config(text='Đến quầy lễ tân để nộp tiền. Hệ thống chỉ xác nhận khi nhân viên kiểm tra đã nhận đủ tiền.' if has_bank else 'Chưa cấu hình tài khoản ngân hàng. Vui lòng thanh toán trực tiếp tại quầy.')
            entry.config(state='disabled')
    method.trace_add('write',method_changed)
    method_changed()
    actions=tk.Frame(body,bg=WHITE)
    actions.pack(fill='x',pady=8)
    def submit():
        if method.get()=='bank_transfer' and not messagebox.askyesno('Gửi yêu cầu đối soát','Bạn đã thực sự chuyển khoản đúng số tiền và nhập đúng mã giao dịch chưa? Hệ thống chưa ghi nhận đã thanh toán.',parent=dlg):
            return
        try:
            apply(controller.submit_booking_payment(code,method.get(),ref.get()))
        except Exception as exc: error(dlg,exc)
    btn=tk.Button(actions,text='Gửi yêu cầu đối soát',command=submit,bg=NAVY,fg=WHITE,bd=0,padx=15,pady=9,font=('Segoe UI',10,'bold'))
    btn.pack(side='left')
    def copy_code():
        dlg.clipboard_clear(); dlg.clipboard_append(code)
    ttk.Button(actions,text='Sao chép mã',command=copy_code).pack(side='left',padx=8)
    ttk.Button(actions,text='Đóng',command=dlg.destroy).pack(side='right')
    def receipt():
        path=filedialog.asksaveasfilename(parent=dlg,defaultextension='.pdf',initialfile=f'phieu_thu_{code}.pdf',filetypes=[('PDF','*.pdf')])
        if path:
            try: controller.export_booking_payment_receipt(code,path)
            except Exception as exc: error(dlg,exc)
    receipt_button=ttk.Button(body,text='Tải phiếu thu PDF',command=receipt)
    label('Không chuyển tiền khi đơn hết hạn. Nếu đã chuyển nhưng chưa được xác nhận, liên hệ lễ tân để đối soát hoặc xử lý hoàn tiền.',False,MUTED)
    delivered=False
    def apply(item):
        nonlocal delivered
        st=item['state']; seconds=item['seconds']
        timer.config(text=(f'Giữ phòng còn {seconds//60:02d}:{seconds%60:02d}' if st in ('awaiting','submitted','rejected') else ''))
        labels={'awaiting':'Chờ thanh toán','submitted':'Đã gửi yêu cầu · Chờ lễ tân đối soát (chưa thanh toán thành công)',
                'rejected':'Chưa xác minh: '+item['review_note'],'verified':'✓ ĐẶT PHÒNG THÀNH CÔNG · Mã: '+code,
                'expired':'Hết hạn giữ phòng · Không chuyển tiền thêm','cancelled':'Đơn đã hủy','late_received':'Đã nhận tiền sau hạn · Chờ lễ tân hoàn tiền','late_refunded':'Đã hoàn tiền chuyển đến muộn'}
        status.config(text=labels.get(st,st),fg=GREEN if st=='verified' else NAVY)
        late_report=st=='expired' and not item.get('submitted') and has_bank
        active=st in ('awaiting','rejected') or late_report
        if late_report and method.get()!='bank_transfer':
            method.set('bank_transfer')
        btn.config(state='normal' if active else 'disabled',text='Báo đã chuyển tiền trước đó' if late_report else 'Gửi yêu cầu đối soát')
        if not active:
            form.pack_forget()
        elif not form.winfo_ismapped():
            form.pack(fill='x',pady=8,before=actions)
            method_changed()
        if st=='verified' and item.get('deposit_id') and not receipt_button.winfo_ismapped():
            receipt_button.pack(anchor='w',pady=5)
        if st=='verified' and not delivered:
            delivered=True
            if on_verified: on_verified(item)
        return st
    def poll():
        if not dlg.winfo_exists(): return
        try:
            st=apply(controller.booking_payment_status(code))
            if st not in ('verified','cancelled','late_refunded'): dlg.after(1000,poll)
        except Exception as exc:
            status.config(text='Không thể kiểm tra trạng thái: '+str(exc))
            btn.config(state='disabled')
            dlg.after(3000,poll)
    apply(data)
    if data['state'] not in ('verified','expired','cancelled'): dlg.after(1000,poll)
    dlg.lift()
    return dlg
