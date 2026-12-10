"""Operations dashboard. No direct database writes; use existing controller and workflows."""
import tkinter as tk
from tkinter import ttk
from datetime import date,timedelta
from collections import Counter
from hotel.models.common import hotel_today
from hotel.views.components.widget_helpers import date_entry, pretty
from hotel.views.components.scrolling import scroll_panel
from hotel.views.admin.modern_workspace import frame,card,label,button,BG,WHITE,INK,MUTED,EDGE,TEAL,FONT

STATES={'dirty':('Chờ dọn','#fff2da','#926016'),'available':('Trống','#e9f7ef','#23734c'),'reserved':('Đã đặt','#fff2da','#926016'),'occupied':('Có khách','#e6f2fb','#1c6593'),'inactive':('Ngừng bán','#edf0f3','#66717b')}

def board(view,embedded=False):
    from hotel.views.receptionist.frontdesk import open_booking
    from hotel.views.components.booking_detail import staff_detail
    if not embedded:
        view._push_current_page();view._current_page_callback=view._room_map_page
        for w in view.body.winfo_children():w.destroy()
    view.tree,view.rows=None,[]
    admin=bool(getattr(view,'admin',False))
    day=tk.StringVar(value=hotel_today().isoformat());state=tk.StringVar(value='Tất cả');floor=tk.StringVar(value='Tất cả tầng');query=tk.StringVar()
    def safe(fn):return lambda:view._safe(fn)
    def open_queue(key,row=None):
        if admin:
            from hotel.views.admin.admin_workspace import open_bookings
            open_bookings(view,'all');return
        if row:
            view._desk_query=row['code'];view._desk_selected=str(row['id']);view._desk_filter=key;view._on_nav('bookings')
        else:open_booking(view,key)
    top=frame(view.body,BG);top.pack(fill='x',pady=(0,8))
    label(top,'Quầy vận hành',17,INK,BG,True).pack(side='left');label(top,'  ·  '+hotel_today().strftime('%d/%m/%Y'),10,MUTED,BG).pack(side='left')
    button(top,'Làm mới',safe(lambda:load())).pack(side='right')
    if not admin:button(top,'+ Đặt phòng tại quầy',safe(view._available_rooms_page),True).pack(side='right',padx=7)
    totals = {}
    if embedded:
        summary = frame(view.body, BG)
        summary.pack(fill='x', pady=(0, 8))
        for column, (key, (caption, tint, foreground)) in enumerate(STATES.items()):
            tile = frame(summary, tint, padx=12, pady=5)
            tile.grid(row=0, column=column, sticky='ew', padx=3)
            summary.columnconfigure(column, weight=1, uniform='summary')
            label(tile, caption, 10, foreground, tint).pack(side='left')
            totals[key] = label(tile, '0', 15, foreground, tint, True)
            totals[key].pack(side='right')
    quick=frame(view.body,BG);quick.pack(fill='x',pady=(0,8))
    for i,(name,key) in enumerate([('Nhận phòng','arrivals'),('Trả phòng','departures'),('Đơn online','online'),('Đơn tại quầy / cũ','walkin')]):
        if not admin:button(quick,name,lambda k=key:open_queue(k),i==0).pack(side='left',padx=(0,5))
    if not admin:
        button(quick,'Dịch vụ',lambda:(setattr(view,'service_order_filters',{'status':'open'}),view._on_nav('service_orders'))).pack(side='right')
    filters=card(view.body,padx=10,pady=8);filters.pack(fill='x',pady=(0,8))
    label(filters,'Ngày',10,MUTED).pack(side='left');date_entry(filters,day,10,min_date=hotel_today).pack(side='left',padx=4)
    button(filters,'Xem ngày',safe(lambda:load())).pack(side='left')
    ttk.Combobox(filters,textvariable=state,values=['Tất cả']+[v[0] for v in STATES.values()],width=12,state='readonly').pack(side='left',padx=5)
    floors=ttk.Combobox(filters,textvariable=floor,values=['Tất cả tầng'],width=11,state='readonly');floors.pack(side='left',padx=4)
    ttk.Entry(filters,textvariable=query,width=16).pack(side='left',padx=5);label(filters,'Tìm phòng / khách',9,MUTED).pack(side='left')
    shell=frame(view.body,BG);shell.pack(fill='both',expand=True);shell.rowconfigure(0,weight=1)
    for i,(weight,minsize) in enumerate([(2,148),(6,230),(3,190)]):shell.columnconfigure(i,weight=weight,minsize=minsize)
    left=card(shell,padx=8,pady=9);left.grid(row=0,column=0,sticky='nsew',padx=(0,5));center=frame(shell,BG);center.grid(row=0,column=1,sticky='nsew',padx=3);right=card(shell,padx=9,pady=9);right.grid(row=0,column=2,sticky='nsew',padx=(5,0))
    label(left,'Lịch hôm nay',14,bold=True).pack(anchor='w',pady=(0,5));queue=scroll_panel(left,WHITE)
    legend=frame(center,BG);legend.pack(fill='x');grid=scroll_panel(center,BG)
    label(right,'Chi tiết phòng',14,bold=True).pack(anchor='w',pady=(0,6));actions=frame(right);actions.pack(side='bottom',fill='x');detail=scroll_panel(right,WHITE)
    rooms=[];records={};overview={};loaded_day=day.get();chosen=None;loading=False
    def show(room):
        nonlocal chosen
        chosen=room['id']
        for w in detail.winfo_children()+actions.winfo_children():w.destroy()
        title,bg,fg=STATES[room['status']]
        label(detail,'Phòng '+str(room['number']),23,bold=True).pack(anchor='w');label(detail,title,10,fg,bg,True,padx=8,pady=5).pack(anchor='w',pady=5)
        label(detail,room['type'],12,bold=True,wraplength=165,justify='left').pack(anchor='w');label(detail,f"Tầng {room['floor']} · {room['capacity']} khách",10,MUTED).pack(anchor='w',pady=5)
        if room['status']=='dirty':
            def cleaned():
                from tkinter import messagebox
                if messagebox.askyesno('Dọn phòng','Xác nhận đã dọn sạch phòng?',parent=view):
                    view.c.mark_room_ready(room['id']);load()
            button(actions,'Đã dọn xong',safe(cleaned),True).pack(fill='x')
        if room.get('booking_code'):
            r=records.get(room['booking_code'])
            if not r:label(detail,'Đơn đã thay đổi. Hãy làm mới.',10,MUTED,wraplength=160).pack(anchor='w');return
            info=view.c.lookup(r['code'],r['phone'])
            for k,v in [('Khách lưu trú',r['customer']),('Mã đặt phòng',r['code']),('Nhận phòng',r['checkin']),('Trả phòng',r['checkout']),('Thanh toán',info.get('payment_status')),('Còn phải thu',info.get('due') if info.get('has_invoice') else info.get('room_balance_due'))]:
                if v is not None:label(detail,k,9,MUTED).pack(anchor='w',pady=(8,0));label(detail,v,11,bold=True,wraplength=165,justify='left').pack(anchor='w')
            def work():open_queue('all',r)
            button(actions,'Mở đơn xử lý →',safe(work),True).pack(fill='x',pady=3);button(actions,'Xem chi tiết',safe(lambda:staff_detail(view,r,on_work=work if not admin else None))).pack(fill='x',pady=3)
        elif room['status']=='available' and not admin:
            def book():
                end=(date.fromisoformat(loaded_day)+timedelta(days=1)).isoformat();view._staff_booking_search=(loaded_day,end,'1');view._book(room_id=room['id'])
            button(actions,'Đặt phòng tại quầy',safe(book),True).pack(fill='x',pady=4)
        else:label(detail,'Không có đơn cần xử lý.',10,MUTED,wraplength=160).pack(anchor='w',pady=8)
    def draw(*_):
        if loading:return
        for w in grid.winfo_children():w.destroy()
        needle=query.get().strip().casefold();visible=[r for r in rooms if (state.get()=='Tất cả' or STATES[r['status']][0]==state.get()) and (floor.get()=='Tất cả tầng' or floor.get()==f"Tầng {r['floor']}") and needle in ' '.join(str(r.get(k,'')) for k in ('number','customer','booking_code','type')).casefold()]
        for f in sorted({r['floor'] for r in visible}):
            group=[r for r in visible if r['floor']==f];header=frame(grid,BG);header.pack(fill='x',pady=(7,4));label(header,f'Tầng {f}',12,INK,BG,True).pack(side='left');label(header,f'{len(group)} phòng',9,MUTED,BG).pack(side='right')
            cells=frame(grid,BG);cells.pack(fill='x')
            for col in range(2):cells.columnconfigure(col,weight=1,uniform='room')
            for i,r in enumerate(group):
                t,bg,fg=STATES[r['status']];b=tk.Button(cells,text=f"{r['number']}    {t}\n{r['type']}\n{r.get('customer') or 'Chưa có khách'}",bg=bg,fg=fg,activebackground=bg,activeforeground=INK,font=(FONT,10),anchor='w',justify='left',wraplength=145,padx=8,pady=12,bd=0,highlightthickness=1,highlightbackground=EDGE,cursor='hand2',command=safe(lambda r=r:show(r)));b.grid(row=i//2,column=i%2,sticky='nsew',padx=3,pady=3)
        if not visible:label(grid,'Không có phòng phù hợp.',11,MUTED,BG).pack(pady=20)
        match=next((r for r in visible if r['id']==chosen),None)
        if match:show(match)
        else:
            for w in detail.winfo_children()+actions.winfo_children():w.destroy()
            label(detail,'Chọn phòng để xem khách, ngày lưu trú và thanh toán.',11,MUTED,wraplength=165,justify='left').pack(anchor='w',pady=12)
    def load():
        nonlocal rooms,records,overview,loaded_day,loading
        new_rooms=view.c.room_map(day.get());new_records={r['code']:r for r in view.c.table('bookings')};new_overview=view.c.frontdesk_overview()
        rooms,records,overview,loaded_day=new_rooms,new_records,new_overview,day.get()
        loading=True
        try:
            vals=['Tất cả tầng']+[f'Tầng {f}' for f in sorted({r['floor'] for r in rooms})];floors.configure(values=vals)
            if floor.get() not in vals:floor.set(vals[0])
        finally:loading=False
        for w in queue.winfo_children()+legend.winfo_children():w.destroy()
        for name,key in [('Chờ nhận phòng','arrivals'),('Đến hạn trả','departures'),('Chờ thanh toán','pending')]:
            items=overview.get(key,[]);label(queue,f'{name} ({len(items)})',10,TEAL,bold=True).pack(anchor='w',pady=(8,4))
            for r in items:button(queue,f"{r['customer']}\nPhòng {r['room']}",lambda r=r,k=key:open_queue(k,r),anchor='w').pack(fill='x',pady=3)
            if not items:label(queue,'Không có đơn',9,MUTED).pack(anchor='w')
        counts=Counter(r['status'] for r in rooms)
        for i,(k,(t,bg,fg)) in enumerate(STATES.items()):
            if embedded:
                totals[k].configure(text=str(counts[k]))
            else:
                label(legend,f'{t} {counts[k]}',9,fg,bg,True,padx=4,pady=5).grid(row=i//2,column=i%2,sticky='ew',padx=2,pady=2)
                legend.columnconfigure(i%2,weight=1)
        draw()
    for var in (state,floor,query):var.trace_add('write',lambda *_:view._safe(draw))
    load()


def work_page(view,panel,row,transition,checkout,details,reopen):
    data=view.c.lookup(row['code'],row['phone']);status=row['status'];panel.pack_forget();page=frame(view.body,BG);page.pack(fill='both',expand=True)
    def close():
        if page.winfo_exists():page.destroy()
        if panel.winfo_exists():panel.pack(fill='both',expand=True)
    def run(fn):close();view._safe(fn)
    heading=frame(page,BG);heading.pack(fill='x',pady=(0,8));button(heading,'← Danh sách',close).pack(side='left');label(heading,{'confirmed':'Nhận phòng / Check-in','checked_in':'Thanh toán / Check-out','pending':'Thanh toán tiền phòng'}.get(status,'Chi tiết đặt phòng'),18,INK,BG,True).pack(side='left',padx=10)
    footer=card(page,padx=10,pady=8);footer.pack(side='bottom',fill='x');button(footer,'Chi tiết đầy đủ',lambda:run(details)).pack(side='left')
    body=scroll_panel(page,BG);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2)
    left=frame(body,BG);left.grid(row=0,column=0,sticky='nsew',padx=(0,8));right=card(body,padx=14,pady=14);right.grid(row=0,column=1,sticky='new')
    info=card(left,padx=14,pady=14);info.pack(fill='x',pady=(0,8));label(info,'01  Thông tin đặt phòng',15,bold=True).pack(anchor='w')
    def fields(p,items):
        for k,v in items:
            if v is None:continue
            f=frame(p);f.pack(fill='x',pady=5);label(f,k,10,MUTED).pack(side='left');label(f,v,11,bold=True,wraplength=195,justify='right').pack(side='right')
    fields(info,[('Mã đơn',data['code']),('Khách hàng',data['customer']),('Số điện thoại',row.get('phone')),('Phòng',data['room']),('Ngày nhận',data['checkin']),('Ngày trả',data['checkout']),('Nguồn','Online' if data.get('online_payment') else 'Tại quầy / đơn cũ'),('Trạng thái',pretty(status))])
    task=card(left,padx=14,pady=14);task.pack(fill='x');label(task,'02  Thao tác nghiệp vụ',15,bold=True).pack(anchor='w',pady=(0,6))
    label(right,'Tổng quan thanh toán',15,bold=True).pack(anchor='w');fields(right,[('Tình trạng',data.get('payment_status')),('Tiền đã nhận',data.get('deposit')),('Tiền phòng',data.get('room_total')),('Tổng hóa đơn',data.get('total_amount')),('Còn phải thu',data.get('due') if data.get('has_invoice') else data.get('room_balance_due'))])
    def action(title,fn):button(task,title,lambda:run(fn)).pack(fill='x',pady=3)
    if status=='confirmed':
        checked=tk.BooleanVar();primary=button(footer,'Xác nhận nhận phòng',lambda:run(lambda:transition('checked_in','Nhận phòng')),True);primary.pack(side='right');primary.configure(state='disabled');ttk.Checkbutton(task,text='Đã kiểm tra giấy tờ và phòng sẵn sàng',variable=checked,command=lambda:primary.configure(state='normal' if checked.get() else 'disabled')).pack(anchor='w',pady=8);action('Đổi ngày',view._reschedule_booking);action('Không đến',lambda:transition('no_show','Đánh dấu không đến'))
    elif status=='checked_in':
        label(task,'Kiểm tra chi phí phát sinh trước khi chốt hóa đơn.',10,MUTED,wraplength=280).pack(anchor='w',pady=8);action('Dịch vụ & chi phí',view._booking_service_details);action('Chuyển phòng',view._transfer_booking_room);action('Gia hạn',view._reschedule_booking);button(footer,'Thanh toán & trả phòng',lambda:run(checkout),True).pack(side='right')
    elif status=='pending':
        if data.get('online_payment'):label(task,'Chờ VNPay xác minh tự động. Không cần lễ tân duyệt.',10,MUTED,wraplength=280).pack(anchor='w')
        else:button(footer,'Thu đủ tiền phòng',lambda:run(lambda:view._collect_room_payment(row)),True).pack(side='right')
    if status in ('pending','confirmed'):action('Hủy đơn',lambda:transition('cancelled','Hủy đặt phòng'))
