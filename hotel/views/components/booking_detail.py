"""Shared reservation summary: presentation only, using authorized controller results."""
import tkinter as tk
from tkinter import ttk
from datetime import date
from hotel.views import operations_theme as ops
from hotel.views.components import theme as customer_theme
from hotel.views.components.widget_helpers import center_dialog, pretty

STATUS = {
    'pending': ('#fff3d9','#865c18'), 'confirmed': ('#e4f3e9','#246443'),
    'checked_in': ('#e3eefb','#245784'), 'checked_out': ('#edf2f6','#405a6e'),
    'cancelled': ('#fbe8e8','#9c4242'), 'expired': ('#edf0f3','#606c78'),
    'no_show': ('#fbe8e8','#9c4242'),
}
STAFF_STATUS = {
    'pending': (ops.WARNING_TINT, ops.WARNING), 'confirmed': (ops.SUCCESS_TINT, ops.SUCCESS),
    'checked_in': (ops.GOLD_LIGHT, ops.NAVY), 'checked_out': (ops.PANEL_TINT, ops.MUTED),
    'cancelled': (ops.DANGER_TINT, ops.DANGER), 'expired': (ops.PANEL_TINT, ops.MUTED),
    'no_show': (ops.DANGER_TINT, ops.DANGER),
}
PAYMENT = {'awaiting':'Chờ thanh toán','submitted':'Chờ đối soát','verified':'Đã xác minh',
           'rejected':'Chưa xác minh','expired':'Hết hạn','cancelled':'Đã hủy',
           'late_received':'Đã nhận tiền đến muộn, chờ hoàn','late_refunded':'Đã hoàn tiền đến muộn'}

def display_date(raw):
    try: return date.fromisoformat(str(raw)).strftime('%d/%m/%Y')
    except ValueError: return str(raw or '—')

def detail_content(parent, data, row=None):
    staff = ops.is_staff_theme(parent)
    palette = ops if staff else customer_theme
    background, edge, font = palette.BACKGROUND, palette.EDGE, palette.FONT
    ink, muted, navy, white = palette.INK, palette.MUTED, palette.NAVY, palette.WHITE
    row = row or {}
    box = tk.Frame(parent, bg=white, highlightbackground=edge, highlightthickness=1, padx=16, pady=14)
    box.pack(fill='x', pady=(8, 12))
    top = tk.Frame(box,bg=white); top.pack(fill='x')
    tk.Label(top,text=data['code'],bg=white,fg=navy,font=(font,17,'bold')).pack(side='left')
    status=data['status']; bg,fg=(STAFF_STATUS if staff else STATUS).get(status,('#edf0f3',muted))
    tk.Label(top,text=pretty(status),bg=bg,fg=fg,font=(font,10,'bold'),padx=10,pady=5).pack(side='right')
    if status in ('pending','confirmed','checked_in','checked_out'):
        progress=tk.Frame(box,bg=white);progress.pack(fill='x',pady=(12,8))
        steps=['pending','confirmed','checked_in','checked_out']; current=steps.index(status)
        done_bg, done_fg = (ops.GOLD_LIGHT, ops.NAVY) if staff else ('#e7f1ec', '#246443')
        for i,label in enumerate(('Đặt phòng','Xác nhận','Lưu trú','Hoàn tất')):
            tk.Label(progress,text=('✓ ' if i<current else '● ' if i==current else '○ ')+label,
                     bg=done_bg if i<=current else background,fg=done_fg if i<=current else muted,
                     font=(font,9,'bold'),pady=7).grid(row=0,column=i,sticky='ew',padx=2)
            progress.columnconfigure(i,weight=1,uniform='steps')
    grid=tk.Frame(box,bg=white);grid.pack(fill='x',pady=8)
    items=[('Khách hàng',data['customer']),('Phòng',data['room']),('Ngày nhận',display_date(data['checkin'])),('Ngày trả',display_date(data['checkout']))]
    if row.get('phone'): items.append(('Điện thoại',row['phone']))
    if row.get('guests'): items.append(('Số khách',row['guests']))
    items.append(('Loại phòng', data['room_type']))
    for i,(label,val) in enumerate(items):
        cell=tk.Frame(grid,bg=background,padx=10,pady=7);cell.grid(row=i//2,column=i%2,sticky='nsew',padx=3,pady=3)
        tk.Label(cell,text=label,bg=background,fg=muted,font=(font,9)).pack(anchor='w')
        tk.Label(cell,text=str(val),bg=background,fg=ink,font=(font,11,'bold'),wraplength=260,justify='left').pack(anchor='w')
        grid.columnconfigure(i%2,weight=1,uniform='detail')
    tk.Label(box,text='Thanh toán',bg=white,fg=navy,font=(font,12,'bold')).pack(anchor='w',pady=(8,4))
    amounts=[('Tiền đã nhận qua đặt cọc',data.get('deposit'))]
    if data.get('online_payment'):
        amounts.extend([('Đối soát tiền phòng',PAYMENT.get(data.get('online_payment_state'),'—')),('Tổng tiền phòng',data.get('room_total'))])
    elif row.get('estimate'): amounts.append(('Tiền phòng dự kiến',row['estimate']))
    if data.get('has_invoice'):
        amounts.extend([('Tổng hóa đơn',data.get('total_amount')),('Còn phải thu',data.get('due'))])
    elif data.get('online_payment_state')=='verified':
        amounts.extend([('Tiền phòng còn phải thu',data.get('room_balance_due')),('Tiền thừa',data.get('room_excess'))])
    else: amounts.append(('Tình trạng',data.get('payment_status')))
    for label,val in amounts:
        if val is None: continue
        line=tk.Frame(box,bg=white);line.pack(fill='x',pady=3)
        tk.Label(line,text=label,bg=white,fg=muted,font=(font,10)).pack(side='left')
        tk.Label(line,text=str(val),bg=white,fg=navy,font=(font,10,'bold'),wraplength=280,justify='right').pack(side='right')
    return box

def staff_detail(view, row, on_work=None):
    data=view.c.lookup(row['code'],row['phone'])
    dialog=tk.Toplevel(view);dialog.title('Chi tiết đặt phòng · '+data['code']);dialog.transient(view.winfo_toplevel())
    dialog.configure(bg=ops.BACKGROUND);dialog.geometry('660x650');dialog.minsize(500,420)
    footer=ttk.Frame(dialog,padding=8);footer.pack(side='bottom',fill='x')
    ttk.Button(footer,text='Đóng',command=dialog.destroy).pack(side='right')
    if on_work is not None:
        def work():
            dialog.destroy();on_work()
        ttk.Button(footer,text='Mở đơn để xử lý',style='Accent.TButton',command=work).pack(side='left')
    if data.get('has_invoice'):
        def invoice():
            dialog.destroy();view._desk_invoice_id=data['invoice_id'];view._on_nav('invoices')
        ttk.Button(footer,text='Mở hóa đơn',style='Accent.TButton',command=invoice).pack(side='right',padx=6)
    canvas=tk.Canvas(dialog,bg=ops.BACKGROUND,highlightthickness=0);scroll=ttk.Scrollbar(dialog,orient='vertical',command=canvas.yview)
    scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
    frame=tk.Frame(canvas,bg=ops.BACKGROUND,padx=12);win=canvas.create_window(0,0,window=frame,anchor='nw')
    frame.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width))
    detail_content(frame,data,row)
    center_dialog(dialog, 820, 700)
    return dialog
