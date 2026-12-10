"""Customer checkout presentation; booking and prices remain controller-owned."""
from datetime import date
from decimal import Decimal
import tkinter as tk
from hotel.views.components.presentation import display_datetime
from tkinter import ttk, filedialog, messagebox
from hotel.views.customer.theme import BACKGROUND, WHITE, NAVY, DEEP, INK, MUTED, EDGE, GOLD_LIGHT, FONT, text, solid_button, rounded_field
from hotel.views.components.widget_helpers import booking_date_entry, refresh_booking_dates, error

GREEN = '#147653'


def money(value):
    return f'{Decimal(str(value)):,.0f}'.replace(',', '.') + ' VNĐ'


def card(parent):
    return tk.Frame(parent, bg=WHITE, padx=16, pady=14, highlightbackground=EDGE, highlightthickness=1)


def line(parent):
    tk.Frame(parent, bg=EDGE, height=1).pack(fill='x', pady=10)


def heading(parent, title, bg=WHITE, size=18):
    tk.Label(parent, text=title, bg=bg, fg=NAVY, font=('Georgia', size), anchor='w', justify='left').pack(fill='x', pady=(0, 8))


def pair(parent, name, value, strong=False):
    row = tk.Frame(parent, bg=WHITE); row.pack(fill='x', pady=3)
    text(row, str(name), 10, MUTED, WHITE, wraplength=180, justify='left').pack(side='left', anchor='w')
    text(row, display_datetime(value), 11 if strong else 10, DEEP if strong else INK, WHITE, 'bold' if strong else 'normal', wraplength=165, justify='right').pack(side='right', anchor='e')


def steps(parent, active):
    bar = card(parent); bar.pack(fill='x', pady=(0, 20))
    for i, name in enumerate(('Kiểm tra phòng', 'Thông tin khách hàng', 'Thanh toán', 'Hoàn tất'), 1):
        col = tk.Frame(bar, bg=WHITE); col.grid(row=0, column=i-1, sticky='ew', padx=4)
        bar.columnconfigure(i-1, weight=1, uniform='steps')
        color = GREEN if i < active or active == 4 else DEEP if i == active else '#ede7e5'
        tk.Label(col, text='✓' if i < active or active == 4 else str(i), fg=WHITE if i <= active else MUTED, bg=color, font=(FONT, 10, 'bold'), width=3, pady=5).pack(side='left')
        text(col, name, 10, DEEP if i <= active else MUTED, WHITE, 'bold' if i == active else 'normal', wraplength=115, justify='left').pack(side='left', padx=7)


def page(view, step, title, desc):
    view._remember_page('booking' if step < 4 else 'booking_success'); view._clear()
    view._checkout_step = step
    p = tk.Frame(view.content, bg=BACKGROUND, padx=36, pady=24); p.pack(fill='x')
    steps(p, step); heading(p, title, BACKGROUND, 25)
    text(p, desc, 10, MUTED, BACKGROUND, wraplength=840, justify='left').pack(anchor='w', pady=(0, 18))
    return p


def layout(p):
    box = tk.Frame(p, bg=BACKGROUND); box.pack(fill='x')
    box.columnconfigure(0, weight=3, uniform='checkout'); box.columnconfigure(1, weight=2, uniform='checkout')
    left = tk.Frame(box, bg=BACKGROUND); left.grid(row=0, column=0, sticky='new', padx=(0, 12))
    right = card(box); right.grid(row=0, column=1, sticky='new')
    return left, right


def values(view):
    return {key: var.get().strip() for key, var in view._booking_fields.items()}


def refresh_quote(view):
    v = values(view); ids = view._checkout_ids
    q = view.c.quote_rooms(ids, v['checkin'], v['checkout'], v['guests'])
    # Read per-room prices from the existing catalogue; use aggregate quote as authority.
    records = {int(r['id']): r for r in view.c.public_room_catalog(v['checkin'], v['checkout'])}
    if not all(i in records and records[i]['bookable'] for i in ids):
        raise ValueError('Có phòng không còn khả dụng. Vui lòng chọn lại phòng.')
    rooms = [records[i] for i in ids]
    view._checkout_rooms, view._checkout_quote = rooms, q
    return rooms, q


def summary(parent, view, rooms, quote):
    heading(parent, 'Tóm tắt đơn đặt phòng', size=17); line(parent)
    v = values(view)
    dates = tk.Frame(parent, bg=WHITE); dates.pack(fill='x')
    for i, (caption, key) in enumerate((('Ngày nhận phòng', 'checkin'), ('Ngày trả phòng', 'checkout'))):
        b = tk.Frame(dates, bg=BACKGROUND, padx=10, pady=9); b.grid(row=0, column=i, sticky='ew', padx=3); dates.columnconfigure(i, weight=1)
        text(b, caption, 10, MUTED, BACKGROUND).pack(anchor='w'); text(b, display_datetime(v[key]), 11, NAVY, BACKGROUND, 'bold').pack(anchor='w')
    pair(parent, 'Số đêm lưu trú', len(quote['nights'])); pair(parent, 'Số lượng khách', v['guests']); pair(parent, 'Số phòng đã chọn', len(rooms)); pair(parent, 'Tổng sức chứa', str(sum(r['capacity'] for r in rooms))+' khách'); line(parent)
    for r in rooms:
        pair(parent, f"{r['type']} · P.{r['number']}", money(r['stay_total']))
    line(parent); pair(parent, 'Tổng tiền phòng', money(quote['total']), True)
    text(parent, 'Số tiền cuối cùng do hệ thống xác nhận khi tạo đơn.', 10, MUTED, WHITE, wraplength=280, justify='left').pack(anchor='w', pady=(8, 0))
    tk.Label(parent, text='Thanh toán trực tuyến 100% qua VNPay. Khách chủ động hủy hoặc không đến: không hoàn tiền phòng.', bg=BACKGROUND, fg=DEEP, font=(FONT, 10), padx=10, pady=9, wraplength=280, justify='left').pack(fill='x', pady=10)


def begin(view, room):
    try:
        if 'search_checkin' not in room and getattr(view, '_current_page', None) == 'rooms': view._validate_search_snapshot()
        count = int(room.get('search_guests', view.guests.get()))
        if not 1 <= count <= room['capacity']: raise ValueError('Phòng không đủ sức chứa. Hãy chọn nhiều phòng hoặc điều chỉnh số khách.')
        ids = list(dict.fromkeys(int(i) for i in (room.get('room_ids') or [room['id']])))
        start = room.get('search_checkin', view.start.get()); end = room.get('search_checkout', view.end.get())
        if not view.c.user or view.c.user['role'] != 'customer':
            view.app.pending_booking_room = dict(room, search_guests=str(count), search_checkin=start, search_checkout=end)
            view.app.show_login(); return
        account = view.c.user
        view._booking_room = room; view._checkout_ids = ids; view._checkout_code = None; view._checkout_busy = False
        view._booking_fields = {k: tk.StringVar(master=view, value=str(x or '')) for k, x in dict(name=account['name'], phone=account.get('phone'), email=account.get('email'), guests=count, checkin=start, checkout=end, notes='').items()}
        refresh_booking_dates(view._booking_fields['checkin'], view._booking_fields['checkout'])
        view._booking_account = True
        refresh_quote(view)
        review(view)
    except Exception as exc: error(view, exc)


def back(view):
    if getattr(view, '_checkout_step', 1) == 2:
        return review(view)
    return change_rooms(view)


def change_rooms(view):
    v = values(view)
    for key, var in [('checkin',view.start), ('checkout',view.end), ('guests',view.guests)]: var.set(v[key])
    view.type_name.set('Tất cả')
    view._search_snapshot = (v['checkin'], v['checkout'], v['guests'], 'Tất cả')
    view._selected_rooms = {r['id']:r for r in getattr(view, '_checkout_rooms', []) if r['id'] in view._checkout_ids}
    view._render_room_list('search', restore=True)


def review(view):
    p = page(view, 1, 'Kiểm tra phòng đã chọn', 'Rà soát danh sách phòng, sức chứa và ngày lưu trú trước khi nhập thông tin khách hàng.')
    left, right = layout(p)
    controls = card(left); controls.pack(fill='x', pady=(0, 10)); f = view._booking_fields
    row = tk.Frame(controls, bg=WHITE); row.pack(fill='x')
    for i,(label,key) in enumerate((('Ngày nhận','checkin'),('Ngày trả','checkout'),('Số khách','guests'))):
        cell=tk.Frame(row,bg=WHITE);cell.grid(row=0,column=i,sticky='ew',padx=4);row.columnconfigure(i,weight=1)
        text(cell,label,10,NAVY,WHITE,'bold').pack(anchor='w')
        if key=='guests': rounded_field(cell,f[key],choices=range(1,31),visible_rows=10).pack(fill='x')
        else: booking_date_entry(cell,f[key],f['checkin'],f['checkout'],10,field=rounded_field).pack(fill='x')
    solid_button(controls,'Cập nhật lịch và báo giá',lambda: review(view),light=True).pack(anchor='e',pady=(8,0))
    try: rooms, quote = refresh_quote(view)
    except Exception as exc:
        text(right,str(exc),11,MUTED,WHITE,wraplength=290,justify='left').pack(anchor='w')
        solid_button(right,'Chọn lại phòng',lambda:change_rooms(view)).pack(fill='x',pady=10)
        view._footer(); return
    for r in rooms:
        box=card(left);box.pack(fill='x',pady=(0,10))
        photo=tk.Frame(box,bg=BACKGROUND,width=130,height=118);photo.pack(side='left',fill='y',padx=(0,12));photo.pack_propagate(False);view._room_picture(photo,r,118)
        info=tk.Frame(box,bg=WHITE);info.pack(side='left',fill='both',expand=True)
        heading(info,f"{r['type']} · P.{r['number']}",size=15)
        text(info,f"Tối đa {r['capacity']} khách · Tầng {r['floor']}",10,MUTED,WHITE).pack(anchor='w')
        text(info,f"{r['price']} / đêm TB",10,MUTED,WHITE).pack(anchor='w',pady=3)
        text(info,money(r['stay_total']),12,DEEP,WHITE,'bold').pack(anchor='w')
        buttons=tk.Frame(info,bg=WHITE);buttons.pack(fill='x',pady=(6,0))
        solid_button(buttons,'Thay đổi phòng',lambda:change_rooms(view),light=True).pack(side='left')
        def remove(rid=r['id']):
            view._checkout_ids.remove(rid)
            if not view._checkout_ids: change_rooms(view)
            else: review(view)
        solid_button(buttons,'Xóa',remove,light=True).pack(side='right')
    summary(right,view,rooms,quote)
    def proceed():
        try: refresh_quote(view); customer(view)
        except Exception as exc: error(view,exc)
    solid_button(right,'Tiếp tục đặt phòng →',proceed).pack(fill='x')
    solid_button(left,'← Chọn thêm / thay đổi phòng',lambda:change_rooms(view),light=True).pack(anchor='w')
    view._footer()


def customer(view):
    p = page(view,2,'Thông tin khách hàng','Thông tin người đặt được lấy từ tài khoản hiện tại. Kiểm tra thông tin và yêu cầu trước khi thanh toán.')
    left,right=layout(p); form=card(left);form.pack(fill='x')
    heading(form,'Thông tin người đặt phòng');line(form)
    f=view._booking_fields
    for label,key in [('Họ và tên','name'),('Email','email'),('Số điện thoại','phone')]:
        text(form,label,10,INK,WHITE,'bold').pack(anchor='w',pady=(5,3))
        ttk.Entry(form,textvariable=f[key],state='readonly').pack(fill='x',ipady=6)
    text(form,'Thông tin này được hệ thống lấy từ hồ sơ tài khoản. Cập nhật hồ sơ nếu cần thay đổi.',10,MUTED,WHITE,wraplength=385,justify='left').pack(anchor='w',pady=8)
    line(form);heading(form,'Thông tin lưu trú',size=16)
    text(form,'Yêu cầu đặc biệt / ghi chú (tùy chọn)',10,INK,WHITE,'bold').pack(anchor='w',pady=(10,3))
    notes=tk.Text(form,height=4,wrap='word',font=(FONT,10),fg=INK,bg=BACKGROUND,bd=0,highlightthickness=1,highlightbackground=EDGE);notes.pack(fill='x');notes.insert('1.0',f['notes'].get())
    def save_notes(): f['notes'].set(notes.get('1.0','end-1c'))
    notes.bind('<KeyRelease>',lambda _:save_notes());notes.bind('<FocusOut>',lambda _:save_notes())
    line(form)
    text(form,'Thanh toán 100% tiền phòng trực tuyến qua VNPay. Đơn chỉ xác nhận khi giao dịch được xác minh. Khách hủy/không đến không hoàn tiền phòng.',10,MUTED,WHITE,wraplength=390,justify='left').pack(anchor='w')
    actions=tk.Frame(form,bg=WHITE);actions.pack(fill='x',pady=(14,0))
    solid_button(actions,'← Quay lại',lambda:(save_notes(),review(view)),light=True).pack(side='left')
    view._checkout_submit_button=solid_button(actions,'Tiếp tục thanh toán →',lambda:(save_notes(),submit(view)));view._checkout_submit_button.pack(side='right')
    try: rooms, quote=refresh_quote(view);summary(right,view,rooms,quote)
    except Exception as exc: text(right,str(exc),10,MUTED,WHITE,wraplength=280).pack(anchor='w');view._checkout_submit_button.configure(state='disabled')
    view._footer()


def submit(view):
    if getattr(view,'_checkout_busy',False) or getattr(view,'_checkout_code',None): return
    view._checkout_busy=True
    button=getattr(view,'_checkout_submit_button',None)
    if button and button.winfo_exists(): button.configure(state='disabled')
    try:
        if not view.c.user or view.c.user.get('role')!='customer': raise PermissionError('Vui lòng đăng nhập lại trước khi đặt phòng.')
        v=values(view);rooms,q=refresh_quote(view);ids=view._checkout_ids
        detail='\n'.join(f"{r['day']}: {money(r['amount'])}" for r in q['nights'][:14])
        if len(q['nights'])>14: detail+='\n…'
        if not messagebox.askyesno('Kiểm tra giá phòng',f"{detail}\nTổng tiền phòng: {money(q['total'])}\nKhách chủ động hủy hoặc không đến: không hoàn lại tiền phòng đã thanh toán.\nBạn đồng ý và tiếp tục?",parent=view): return
        v.update(room_id=ids[0],nightly_price=str(q['average']),total=str(q['total']))
        if len(ids)>1: v['room_ids']=ids.copy()
        code=view.c.book(v,online_payment=True);view._checkout_code=code
        # The order already exists even if opening the payment window fails.
        view.show_lookup(code)
        from hotel.views.components.booking_payment import show_booking_payment
        holder={}
        def verified(item):
            if item.get('state')!='verified': return
            def finish():
                dlg=holder.get('dialog')
                if dlg is not None and dlg.winfo_exists(): dlg.destroy()
                if view.winfo_exists(): completed(view,code,item)
            view.after_idle(finish)
        holder['dialog']=show_booking_payment(view,view.c,code,on_verified=verified,checkout=True)
    except Exception as exc:
        error(view,exc)
        if getattr(view,'_checkout_code',None):
            try: view.show_lookup(view._checkout_code)
            except Exception: pass
    finally:
        view._checkout_busy=False
        if button and button.winfo_exists() and not view._checkout_code: button.configure(state='normal')


def completed(view, code, item):
    # Never infer success from the button or browser redirect.
    try:
        live=view.c.booking_payment_status(code)
        if live.get('state')!='verified': view.show_lookup(code); return
    except Exception as exc: error(view,exc);view.show_lookup(code);return
    p=page(view,4,'Đặt phòng thành công!', 'Giao dịch thanh toán đã được hệ thống xác minh.')
    box=card(p);box.pack(fill='x',padx=65)
    tk.Label(box,text='✓',fg=WHITE,bg=GREEN,font=(FONT,23,'bold'),width=3,pady=7).pack(pady=(0,10))
    heading(box,'Đặt phòng đã tự động xác nhận',size=21);line(box)
    text(box,f"Mã đặt phòng: {code}  |  Phòng: {live['room']}",17,DEEP,WHITE,'bold',wraplength=650).pack(anchor='w',pady=8)
    text(box,'Không cần lễ tân duyệt lại. Xuất trình mã đặt phòng khi đến nhận phòng.',10,MUTED,WHITE,wraplength=650).pack(anchor='w',pady=3)
    try: booking=view.c.lookup(code)
    except Exception: booking={}
    meta=tk.Frame(box,bg=BACKGROUND,padx=9,pady=10);meta.pack(fill='x')
    for i,(caption,value) in enumerate((('Mã đặt phòng',code),('Khách hàng',booking.get('customer') or (view.c.user or {}).get('name','')),('Trạng thái đơn',{'confirmed':'Đã xác nhận','checked_in':'Đã nhận phòng','checked_out':'Đã trả phòng'}.get(live.get('booking_status'),live.get('booking_status',''))),('Thanh toán','Đã xác minh'))):
        col=tk.Frame(meta,bg=BACKGROUND);col.grid(row=0,column=i,sticky='nsew',padx=6);meta.columnconfigure(i,weight=1,uniform='meta')
        text(col,caption,10,MUTED,BACKGROUND).pack(anchor='w');text(col,value,11,DEEP,BACKGROUND,'bold',wraplength=155,justify='left').pack(anchor='w',pady=(4,0))
    split=tk.Frame(box,bg=WHITE);split.pack(fill='x',pady=14);split.columnconfigure(0,weight=1,uniform='complete');split.columnconfigure(1,weight=1,uniform='complete')
    rooms=card(split);rooms.grid(row=0,column=0,sticky='nsew',padx=(0,7));heading(rooms,'Danh sách phòng đã đặt',size=15)
    text(rooms,booking.get('room_type') or 'Phòng '+str(live['room']),11,INK,WHITE,wraplength=280,justify='left').pack(anchor='w')
    pair(rooms,'Số phòng / mã phòng',live['room']);line(rooms);pair(rooms,'Số tiền giao dịch',money(live['amount']),True)
    if 'net_paid' in live: pair(rooms,'Số tiền đã thu',money(live['net_paid']))
    if 'balance_due' in live: pair(rooms,'Còn thiếu',money(live['balance_due']))
    stay=card(split);stay.grid(row=0,column=1,sticky='nsew',padx=(7,0));heading(stay,'Chi tiết lưu trú',size=15)
    pair(stay,'Ngày nhận phòng',live['checkin']);pair(stay,'Ngày trả phòng',live['checkout']);pair(stay,'Số khách',live['guests']);pair(stay,'Số đêm',(date.fromisoformat(live['checkout'])-date.fromisoformat(live['checkin'])).days)
    tk.Label(box,text='Vui lòng xuất trình mã đặt phòng và giấy tờ tùy thân tại quầy lễ tân khi nhận phòng.',bg=BACKGROUND,fg=DEEP,font=(FONT,10),padx=10,pady=12,wraplength=620,justify='left').pack(fill='x',pady=12)
    def download():
        path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f'phieu_thu_{code}.pdf',filetypes=[('PDF','*.pdf')])
        if path:
            try: view.c.export_booking_payment_receipt(code,path)
            except Exception as exc: error(view,exc)
    def invoice():
        path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f'hoa_don_{code}.pdf',filetypes=[('PDF','*.pdf')])
        if path:
            try: view.c.export_invoice(booking['invoice_id'],path)
            except Exception as exc: error(view,exc)
    actions=tk.Frame(box,bg=WHITE);actions.pack(fill='x',pady=5)
    solid_button(actions,'Chi tiết đặt phòng',lambda:view.show_lookup(code),light=True).pack(side='left',padx=3)
    if booking.get('has_invoice'): solid_button(actions,'Hóa đơn PDF',invoice,light=True).pack(side='left',padx=3)
    if live.get('deposit_id'): solid_button(actions,'Tải phiếu thu PDF',download,light=True).pack(side='left',padx=3)
    solid_button(actions,'Về trang chủ',view.show_home).pack(side='right',padx=3)
    view._footer()
