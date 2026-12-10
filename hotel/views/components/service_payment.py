"""A service-specific VNPay dialog; do not close while awaiting the bank return."""
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser
from hotel.services.vnpay import VNPayCallbackServer
from hotel.views.components.widget_helpers import error


def show_service_payment(parent, controller, oid, refresh):
    dlg=tk.Toplevel(parent);dlg.title('GrandStay · Thanh toán dịch vụ');dlg.geometry('530x390');dlg.transient(parent.winfo_toplevel())
    data=controller.service_payment_status(oid)
    tk.Label(dlg,text=f'Thanh toán dịch vụ DV-{oid}',font=('Georgia',20),bg='#650f0d',fg='white',pady=18).pack(fill='x')
    tk.Label(dlg,text=f"Tổng tiền: {float(data['amount']):,.0f} VNĐ",font=('Segoe UI',16,'bold'),fg='#650f0d',pady=10).pack()
    status=tk.StringVar(master=dlg,value='Vui lòng hoàn tất VNPay trên trình duyệt.')
    tk.Label(dlg,textvariable=status,wraplength=460,pady=10).pack()
    server=None
    def handle(params):
        result=controller.complete_service_payment(oid,params)
        ok=result['state']=='paid'
        return ok, 'Đã thanh toán' if ok else 'Chưa thanh toán', 'Quay lại ứng dụng GrandStay để xem trạng thái.'
    def start():
        nonlocal server
        try:
            if server is None:
                server=VNPayCallbackServer(handle);server.start()
            prepared=controller.start_service_payment(oid,server.return_url)
            if prepared['url']:webbrowser.open(prepared['url'])
            button.configure(state='disabled')
        except Exception as exc:error(dlg,exc)
    button=tk.Button(dlg,text='Thanh toán 100% qua VNPay',bg='#650f0d',fg='white',font=('Segoe UI',11,'bold'),command=start,pady=9);button.pack(fill='x',padx=30,pady=8)
    def close():
        if server:server.close()
        if dlg.winfo_exists():dlg.destroy()
        refresh()
    def request_close():
        if controller.service_payment_status(oid)['state']=='processing':
            if not messagebox.askyesno('Đang chờ ngân hàng','Đóng cửa sổ có thể làm mất phản hồi VNPay. Không thanh toán lại nếu đã bị trừ tiền. Bạn vẫn muốn đóng?',parent=dlg):return
        close()
    dlg.protocol('WM_DELETE_WINDOW',request_close)
    ttk.Button(dlg,text='Quay lại',command=request_close).pack()
    def poll():
        if not dlg.winfo_exists():return
        try:
            item=controller.service_payment_status(oid);state=item['state']
            status.set({'paid':'Đã xác minh thanh toán 100%.','processing':'Đang chờ kết quả ngân hàng. Không đóng cửa sổ hoặc thanh toán lại.','failed':'Ngân hàng xác nhận giao dịch không thành công. Có thể thử lại.','awaiting':'Vui lòng thanh toán qua VNPay.','expired':'Yêu cầu đã hết hạn hoặc bị hủy; vui lòng đăng ký lại.'}.get(state,state))
            remaining=item.get('expires_in')
            if state in ('awaiting','failed') and remaining is not None:
                status.set(status.get()+f' Còn {remaining//60:02d}:{remaining%60:02d}.')
            button.configure(state='normal' if state in ('awaiting','failed') and item['status']=='confirmed' and (remaining is None or remaining>0) else 'disabled')
            if state=='paid':close();return
        except Exception as exc:status.set(str(exc))
        dlg.after(1200,poll)
    poll()
