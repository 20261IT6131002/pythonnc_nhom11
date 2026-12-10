"""Focused reception workflows. All business writes go through existing controllers."""
from datetime import date, timedelta
from decimal import Decimal
import tkinter as tk
from tkinter import ttk, messagebox

from hotel.models.common import hotel_today
from hotel.controllers.utils import vnd
from hotel.views.operations_theme import (ACCENT, BACKGROUND, EDGE, MUTED, NAVY, WHITE,
    SUCCESS, WARNING, FONT, PANEL_TINT, text)
from hotel.views.components.widget_helpers import (add_tree, pretty, form_dialog,
    booking_date_entry, refresh_booking_dates, choice_id, table_values, apply_tree_sort)
from hotel.views.components.presentation import display_datetime
from hotel.views.components.scrolling import scroll_panel


def button(p, title, fn, primary=False):
    return ttk.Button(p, text=title, command=fn, style='Accent.TButton' if primary else 'TButton')


def card(p, **kw):
    return tk.Frame(p, bg=WHITE, highlightbackground=EDGE, highlightthickness=1, **kw)


def clear(p):
    for w in p.winfo_children(): w.destroy()


def label(p, value, size=10, fg=MUTED, bold=False, **kw):
    return text(p, str(value), size, fg, WHITE, 'bold' if bold else 'normal', **kw)


def fields(p, pairs):
    for name, value in pairs:
        line=tk.Frame(p,bg=WHITE);line.pack(fill='x',pady=3)
        label(line,name,9,wraplength=95,justify='left').pack(side='left',anchor='n')
        label(line,value if value not in ('',None) else '—',10,NAVY,True,wraplength=145,justify='right').pack(side='right',anchor='n')


def selected_row(view):
    if not view.tree or not view.tree.selection(): return None
    iid=view.tree.selection()[0]
    return next((r for r in view.rows if str(r['id'])==iid),None)


def table(p, cols, rows, *, multi=False):
    t=add_tree(p,cols,rows,height=9)
    t.configure(selectmode='extended' if multi else 'browse')
    # Neutral rows; operational status stays in its own column.
    for tag in set(t.item(i,'tags')[0] for i in t.get_children()):
        t.tag_configure(tag,background=WHITE)
    for index,i in enumerate(t.get_children()):
        tag='v18_even' if index%2==0 else 'v18_odd'
        t.item(i,tags=(tag,))
    t.tag_configure('v18_even',background=WHITE)
    t.tag_configure('v18_odd',background='#fcf9f7')
    return t


def refresh_table(view, fresh, cols, show):
    t=view.tree
    if t is None or not t.winfo_exists() or fresh==view.rows:return
    old=selected_row(view);selected=str(old['id']) if old else None
    view.rows=fresh
    wanted={str(r['id']) for r in fresh}
    for iid in t.get_children():
        if iid not in wanted:t.delete(iid)
    for i,r in enumerate(fresh):
        iid=str(r['id']);values=table_values(cols,r)
        if t.exists(iid):t.item(iid,values=values);t.move(iid,'',i)
        else:t.insert('','end',iid=iid,values=values,tags=('v18_even' if i%2==0 else 'v18_odd',))
    apply_tree_sort(t)
    current=next((r for r in fresh if str(r['id'])==selected),None)
    if old != current:show()


def split(p):
    shell=tk.Frame(p,bg=BACKGROUND);shell.pack(fill='both',expand=True,pady=(8,0))
    shell.columnconfigure(0,weight=1,minsize=300);shell.columnconfigure(1,weight=0,minsize=285);shell.rowconfigure(0,weight=1)
    left=card(shell,padx=9,pady=9);left.grid(row=0,column=0,sticky='nsew',padx=(0,7))
    right=card(shell,padx=9,pady=9);right.grid(row=0,column=1,sticky='nsew');right.configure(width=285)
    right.grid_propagate(False);right.pack_propagate(False)
    actions=tk.Frame(right,bg=WHITE);actions.pack(side='bottom',fill='x')
    detail=scroll_panel(right,WHITE)
    return left,detail,actions


def tabbar(p, options, current, select):
    bar=tk.Frame(p,bg=BACKGROUND);bar.pack(fill='x',pady=(0,6))
    for i,(key,title) in enumerate(options):
        bar.columnconfigure(i,weight=1,uniform='tasks')
        button(bar,title,lambda k=key:select(k),key==current).grid(row=0,column=i,sticky='ew',padx=2)
    return bar


def searchbar(p, placeholder, initial, submit, extra=None):
    bar=card(p,padx=9,pady=7);bar.pack(fill='x')
    label(bar,placeholder,9).pack(anchor='w')
    line=tk.Frame(bar,bg=WHITE);line.pack(fill='x',pady=(4,0))
    var=tk.StringVar(value=initial)
    entry=ttk.Entry(line,textvariable=var);entry.pack(side='left',fill='x',expand=True)
    button(line,'Tra cứu',lambda:submit(var.get()),True).pack(side='left',padx=5)
    def reset():var.set('');submit('')
    button(line,'Xóa lọc',reset).pack(side='left')
    if extra:button(line,extra[0],extra[1]).pack(side='right',padx=(5,0))
    entry.bind('<Return>',lambda _:submit(var.get()))
    return var


BOOKING_TABS=[('arrivals','Nhận phòng'),('departures','Trả phòng'),('pending','Chờ thu tiền'),('all','Tra cứu / lịch sử')]


def booking_code(value):
    return str(value or '').strip().casefold()


def booking_match(row, mode, query, today):
    status=row['status']; needle=booking_code(query)
    if needle and needle != booking_code(row.get('code')): return False
    if mode=='arrivals':return status=='confirmed' and (bool(needle) or row['checkin']<=today)
    if mode=='departures':return status=='checked_in' # includes early checkout
    if mode=='pending':return status=='pending' or (status=='confirmed' and Decimal(str(row.get('room_payment_due') or 0))>0)
    return True


def bookings(view):
    mode=getattr(view,'_desk_filter','arrivals')
    mode={'confirmed':'arrivals','checked_in':'departures','online':'all','walkin':'all'}.get(mode,mode)
    if mode not in dict(BOOKING_TABS): mode='all'
    query=getattr(view,'_desk_query','')
    today=hotel_today().isoformat()
    rows=[dict(r,status=r.get('effective_status',r['status'])) for r in view.c.table('bookings')]
    def switch(k):
        view._desk_filter=k;view._desk_query='';view._desk_selected='';view.render('bookings')
    tabbar(view.body,BOOKING_TABS,mode,switch)
    def search(q):
        q=q.strip()
        view._desk_query=q;view._desk_selected=''
        # Exact booking code can be found even if it belongs in another queue.
        exact=next((r for r in rows if booking_code(q) and booking_code(r['code'])==booking_code(q)),None)
        if exact and not booking_match(exact,mode,q,today):
            view._desk_filter={'confirmed':'arrivals','checked_in':'departures','pending':'pending'}.get(exact['status'],'all')
        else:view._desk_filter=mode
        view.render('bookings')
    search_var=searchbar(view.body,'Nhập mã đặt phòng',query,
              search)
    left,detail,actions=split(view.body)
    view.rows=[r for r in rows if booking_match(r,mode,query,today)]
    if mode=='departures':view.rows.sort(key=lambda r:(r['checkout']>today,r['checkout'],r['code']))
    elif mode=='arrivals':view.rows.sort(key=lambda r:(r['checkin'],r['code']))
    labels={'arrivals':'Khách đến hạn nhận phòng (tra cứu mã để tìm cả lịch tương lai)',
            'departures':'Khách đang lưu trú — đến hạn trả được xếp trước',
            'pending':'Đơn chưa thu đủ tiền phòng', 'all':'Tất cả đơn và lịch sử'}
    head=tk.Frame(left,bg=WHITE);head.pack(fill='x')
    count_label=label(head,f"{labels[mode]} · {len(view.rows)} đơn",10,NAVY,True,wraplength=300,justify='left');count_label.pack(side='left')
    button(head,'Làm mới',lambda:view.render('bookings')).pack(side='right')
    cols=[('code','Mã đặt',125),('customer','Khách',145),('room','Phòng',65),('checkin' if mode=='arrivals' else 'checkout','Ngày nhận' if mode=='arrivals' else 'Ngày trả',96)]
    if mode in ('all','pending'):cols.append(('state_label','Trạng thái',115))
    for r in view.rows:r['state_label']='Chờ thanh toán' if r['status']=='pending' else pretty(r['status'])
    view.tree=table(left,cols,view.rows)
    if not view.rows:label(left,'Không tìm thấy đơn phù hợp. Kiểm tra lại mã đặt phòng.',10).pack(anchor='w',pady=6)
    def action(title,fn,primary=False):return button(actions,title,lambda:view._safe(fn),primary)
    def refresh_selected():
        r=selected_row(view)
        if r:view._desk_selected=str(r['id'])
        view.render('bookings')
    def change(r,target,caption,*,allow_early=False):
        if target=='checked_in':
            try:view.c.set_booking_status(r['id'],target,enforce_schedule=True)
            except ValueError as exc:
                if 'Chỉ được nhận phòng' not in str(exc) or not messagebox.askyesno('Nhận phòng sớm',f'{exc}\nXác nhận nhận sớm và phụ phí theo cấu hình?',parent=view):raise
                view.c.set_booking_status(r['id'],target,enforce_schedule=True,allow_early=True)
        else:view.c.set_booking_status(r['id'],target,enforce_schedule=True,allow_early=allow_early)
        view._desk_filter='departures' if target=='checked_in' else 'all'
        view._desk_query=r['code'];view._desk_selected=str(r['id']);view._done(caption)
    def open_services(r):
        view.service_order_filters={'query':r['code'],'status':'open'};view._on_nav('service_orders')
    def checkout(r,info):
        if info['has_invoice']:
            if info['payment_status']!='Đã thanh toán đủ':
                invoice=view.c.get_invoice_details(info['invoice_id'])
                amount=Decimal(invoice['due_raw'])
                if amount<=0:refresh_selected();return
                methods={'Tiền mặt':'cash','Chuyển khoản':'bank_transfer','Thẻ tại quầy':'card_manual'}
                vals=form_dialog(view,'Thu khoản còn thiếu',[
                    ('amount','Số tiền phải thu (VNĐ)',format(amount,'f')),
                    ('method','Phương thức','Tiền mặt',list(methods)),
                    ('reference','Mã giao dịch (nếu có)','')],locked_fields=('amount',),submit_label='Xác nhận số tiền')
                if vals is None:return
                method=methods[vals['method']]
                if method!='cash' and not vals['reference'].strip():raise ValueError('Nhập mã giao dịch thực tế.')
                if not messagebox.askyesno('Xác nhận thực thu',f'Đã thực nhận đủ {vnd(amount)}? Không thu lại tiền đã thanh toán.',parent=view):return
                view.c.pay(info['invoice_id'],format(amount,'f'),method,vals['reference'])
                refresh_selected();return
            early=r['checkout']>today
            prompt=f"Trả phòng cho {r['code']} · Phòng {r['room']}?"
            if early:prompt+='\nTrả phòng sớm: không hoàn lại tiền phòng.'
            if not messagebox.askyesno('Xác nhận trả phòng',prompt,parent=view):return
            try:change(r,'checked_out','Đã trả phòng.',allow_early=early)
            except ValueError as exc:
                if 'Chỉ được trả phòng' not in str(exc) or not messagebox.askyesno('Trả phòng ngoài giờ',f'{exc}\nXác nhận trả phòng, không hoàn tiền?',parent=view):raise
                change(r,'checked_out','Đã trả phòng.',allow_early=True)
            return
        preview=view.c.checkout_preview(r['id'])
        prompt=f"Chốt hóa đơn {r['code']}?\nPhụ phí trả muộn dự kiến: {vnd(preview['late_fee'])}.\nTiền phòng và dịch vụ đã thu sẽ được cấn trừ."
        if r['checkout']>today:prompt+='\nTrả phòng sớm: giữ nguyên giá đã đặt, không hoàn tiền.'
        if messagebox.askyesno('Chốt hóa đơn',prompt,parent=view):
            view.c.make_invoice(r['id']);refresh_selected()
    def detail_action(r):
        from hotel.views.components.booking_detail import staff_detail
        staff_detail(view,r)
    def show(_event=None):
        clear(detail);clear(actions);r=selected_row(view)
        if not r:label(detail,'Chọn một đơn để xem thông tin và bước tiếp theo.',11,wraplength=245).pack(anchor='w',pady=8);return
        view._desk_selected=str(r['id'])
        info=view.c.lookup(r['code'],r['phone']);status=info['status']
        label(detail,'Phòng '+str(r['room']),19,NAVY,True,wraplength=245).pack(anchor='w')
        label(detail,'Chờ thanh toán' if status=='pending' else pretty(status),10,SUCCESS if status in ('confirmed','checked_in','checked_out') else WARNING,True).pack(anchor='w')
        fields(detail,[('Mã đặt phòng',r['code']),('Khách hàng',r['customer']),('Số điện thoại',r['phone']),('Nhận / trả',f"{display_datetime(r['checkin'])} → {display_datetime(r['checkout'])}"),('Số khách',r.get('guests')),('Tiền phòng',info['room_total']),('Tiền phòng đã thu',info['deposit']),('Thanh toán',info['payment_status'])])
        primary=None
        if status in ('pending','confirmed') and (status=='pending' or Decimal(str(r.get('room_payment_due') or 0))>0):
            if info.get('online_payment') and info.get('online_payment_state')!='verified':
                label(detail,'Chờ VNPay xác minh. Không thu tiền tại quầy thay thế.',10,WARNING,wraplength=245).pack(anchor='w',pady=5)
            else:primary=action('Thu đủ tiền phòng',lambda:view._collect_room_payment(r),True)
        elif status=='confirmed':
            checked=tk.BooleanVar(value=False);ready=tk.BooleanVar(value=False)
            primary=action('Xác nhận khách đã đến',lambda:change(r,'checked_in','Đã nhận phòng.'),True)
            primary.configure(state='disabled')
            room_numbers={x.strip() for x in str(r['room']).split(',')}
            dirty_rooms=[x for x in view.c.room_map() if x['number'] in room_numbers and x.get('needs_cleaning')]
            if dirty_rooms:
                label(detail,'Phòng chờ dọn: '+', '.join(x['number'] for x in dirty_rooms),10,WARNING,True,wraplength=245).pack(anchor='w',pady=5)
                action('Mở sơ đồ dọn phòng',view._room_map_page).pack(fill='x')
            def enable():primary.configure(state='normal' if not dirty_rooms and checked.get() and ready.get() and r['checkin']<=hotel_today().isoformat()<r['checkout'] else 'disabled')
            if r['checkout']<=today:label(detail,'Đã quá hạn lưu trú. Cần xử lý lịch trước khi nhận phòng.',10,WARNING,wraplength=245).pack(anchor='w',pady=5)
            if r['checkin']>today:label(detail,'Chưa đến ngày nhận phòng. Nếu cần nhận sớm hơn ngày đặt, đổi lịch và kiểm tra giá trước.',10,WARNING,wraplength=245).pack(anchor='w',pady=5)
            ttk.Checkbutton(actions,text='Đã đối chiếu giấy tờ và mã đặt',variable=checked,command=enable).pack(anchor='w',pady=(8,2))
            ttk.Checkbutton(actions,text='Phòng sẵn sàng bàn giao',variable=ready,command=enable).pack(anchor='w')
        elif status=='checked_in':
            if r['checkout']>today:label(detail,'Trả sớm: không hoàn tiền phòng.',10,WARNING,True,wraplength=245).pack(anchor='w',pady=5)
            if info['has_invoice']:
                fields(detail,[('Tổng hóa đơn',info['total_amount']),('Còn phải thu',info['due'])])
                primary=action('Xác nhận trả phòng' if info['payment_status']=='Đã thanh toán đủ' else 'Thu khoản còn thiếu',lambda:checkout(r,info),True)
            else:
                ledger=view.c.booking_service_details(r['id'])
                fields(detail,[('Dịch vụ đã ghi phí',ledger['service_total']),('Đã thu (tạm tính)',ledger['paid']),('Còn lại (tạm tính)',ledger['due'])])
                outstanding=view.c.service_orders(booking_id=r['id'],status='open')
                if outstanding:
                    label(detail,f'{len(outstanding)} dịch vụ chưa xử lý xong. Cần hoàn tất/hủy hợp lệ trước khi chốt.',10,WARNING,True,wraplength=245).pack(anchor='w',pady=5)
                    primary=action('Xử lý dịch vụ còn mở',lambda:open_services(r),True)
                else:primary=action('Kiểm tra & chốt hóa đơn',lambda:checkout(r,info),True)
        if primary:primary.pack(fill='x',pady=(3,3))
        action('Xem chi tiết đặt phòng',lambda:detail_action(r)).pack(fill='x',pady=2)
        # Secondary operations remain available but no longer compete with the main action.
        if status in ('pending','confirmed','checked_in'):
            menu=ttk.Menubutton(actions,text='Thao tác khác ▾');m=tk.Menu(menu,tearoff=0);menu.configure(menu=m)
            def add(title,fn):m.add_command(label=title,command=lambda:view._safe(fn))
            if status in ('confirmed','checked_in'):add('Đổi ngày / gia hạn',view._reschedule_booking)
            if status=='checked_in':add('Chuyển phòng',view._transfer_booking_room);add('Dịch vụ và chi phí',view._booking_service_details)
            if status=='confirmed':add('Đánh dấu không đến',view._mark_no_show)
            if status in ('confirmed','checked_in'):add('Danh sách người lưu trú',view._booking_guests)
            if status in ('pending','confirmed'):
                def cancel():
                    if messagebox.askyesno('Hủy đặt phòng','Xác nhận hủy? Tiền phòng đã thu không hoàn lại.',parent=view):change(r,'cancelled','Đã hủy đơn.')
                add('Hủy đặt phòng',cancel)
            menu.pack(fill='x',pady=2)
    view.tree.bind('<<TreeviewSelect>>',lambda _:view._safe(show))
    exact=next((str(r['id']) for r in view.rows if booking_code(query) and booking_code(r['code'])==booking_code(query)),None)
    iid=exact or getattr(view,'_desk_selected','')
    if iid and view.tree.exists(iid):view.tree.selection_set(iid);view.tree.see(iid)
    elif len(view.rows)==1:view.tree.selection_set(view.tree.get_children()[0])
    show()
    def auto_refresh():
        nonlocal rows
        rows=[dict(r,status=r.get('effective_status',r['status'])) for r in view.c.table('bookings')]
        fresh=[r for r in rows if booking_match(r,mode,query,hotel_today().isoformat())]
        if mode=='departures':fresh.sort(key=lambda r:(r['checkout']>today,r['checkout'],r['code']))
        elif mode=='arrivals':fresh.sort(key=lambda r:(r['checkin'],r['code']))
        for r in fresh:r['state_label']='Chờ thanh toán' if r['status']=='pending' else pretty(r['status'])
        refresh_table(view, fresh, cols, show)
        count_label.configure(text=f'{labels[mode]} · {len(fresh)} đơn')
    view._task_refresh=auto_refresh


SERVICE_TABS=[('pending','Chờ xác nhận'),('confirmed','Chờ trả tiền'),('paid','Đã trả tiền'),('in_progress','Đang phục vụ'),('history','Lịch sử')]


def service_primary(row):
    status=row['status']
    if status=='pending':return 'confirm'
    if status=='confirmed':return 'wait' if row.get('source_label')=='Online' else 'collect'
    if status=='paid':return 'start'
    if status=='in_progress':return 'finish'
    return None


def services(view):
    saved=getattr(view,'service_order_filters',{})
    mode=saved.get('status','pending');query=saved.get('query','')
    if mode in ('completed','cancelled'):mode='history'
    if mode not in dict(SERVICE_TABS) and mode!='open':mode='pending'
    # Active queue is loaded independently so recent historical records cannot hide it.
    all_rows=view.c.service_orders(query=query,status='open')
    history=[]
    if mode=='history':
        history=sorted(view.c.service_orders(query=query,status='completed')+view.c.service_orders(query=query,status='cancelled'),key=lambda r:r['id'],reverse=True)[:500]
    def switch(k):
        view.service_order_filters={'status':k,'query':query};view._service_selected='';view.render('service_orders')
    tabs=[(k,name if k=='history' and mode!='history' else f"{name} ({len(history) if k=='history' else sum(r['status']==k for r in all_rows)})") for k,name in SERVICE_TABS]
    tab_widgets=tabbar(view.body,tabs,mode,switch)
    def search(q):
        view.service_order_filters={'status':'open' if q and mode!='history' else mode,'query':q};view._service_selected='';view.render('service_orders')
    def create():
        from hotel.views.components.service_forms import request_service_dialog, collect_service_cart
        result=request_service_dialog(view,view.c)
        if result is None:return
        view.service_order_filters={'status':'confirmed'};view._service_selected=str(result['ids'][0])
        view.render('service_orders')
        if collect_service_cart(view,view.c,result):
            view.service_order_filters={'status':'paid'};view._service_selected=str(result['ids'][0]);view._done('Đã thu đủ tiền các dịch vụ.')
    searchbar(view.body,'Tìm theo mã đơn / phòng / khách / dịch vụ',query,search,('+ Tạo tại quầy',lambda:view._safe(create)))
    left,detail,actions=split(view.body)
    view.rows=history if mode=='history' else (all_rows if mode=='open' else [r for r in all_rows if r['status']==mode])
    head=tk.Frame(left,bg=WHITE);head.pack(fill='x')
    count_label=label(head,f'{len(view.rows)} yêu cầu · '+('Đang xử lý' if mode=='open' else dict(SERVICE_TABS)[mode]),11,NAVY,True);count_label.pack(side='left')
    button(head,'Làm mới',lambda:view._safe(reload)).pack(side='right')
    cols=[('room','Phòng',55),('service','Dịch vụ',145),('status_label','Trạng thái',100),('amount','Thành tiền',90)]
    view.tree=table(left,cols,view.rows)
    if not view.rows:label(left,'Không có yêu cầu trong nhóm này.',10).pack(anchor='w',pady=8)
    label(left,'Tối đa 500 yêu cầu được tải trong mỗi nhóm truy vấn.',9,wraplength=350).pack(anchor='w',pady=(4,0))
    def reload():
        oid=getattr(view,'_service_selected','')
        current=selected_row(view)
        latest=next((r for r in view.c.service_orders(booking_id=current['booking_id'],query=query) if str(r['id'])==oid),None) if current else None
        if latest:
            dest='history' if latest['status'] in ('completed','cancelled') else latest['status']
            view.service_order_filters={'status':dest,'query':query}
        view.render('service_orders')
    def transition(r,target,next_mode,ask):
        if not messagebox.askyesno('Xác nhận nghiệp vụ',ask,parent=view):return
        view.c.set_service_order_status(r['id'],target)
        view.service_order_filters={'status':next_mode,'query':query};view._service_selected=str(r['id']);view._done('Đã cập nhật yêu cầu dịch vụ.')
    def show(_=None):
        clear(detail);clear(actions);r=selected_row(view)
        if not r:label(detail,'Chọn yêu cầu để xem bước tiếp theo.',11,wraplength=245).pack(anchor='w',pady=8);return
        view._service_selected=str(r['id'])
        label(detail,r['service'],15,NAVY,True,wraplength=245,justify='left').pack(anchor='w')
        label(detail,r['status_label'],10,SUCCESS if r['status'] in ('paid','completed') else WARNING,True).pack(anchor='w')
        fields(detail,[('Mã yêu cầu / phòng',f"DV-{r['id']} · {r['room']}"),('Khách / mã đặt',f"{r['customer']} · {r['code']}"),('Nguồn yêu cầu',r['source_label']),('Số lượng',r['quantity']),('Giờ hẹn (VN)',display_datetime(r['scheduled_at']) or 'Không cần hẹn'),('Tổng tiền',r['amount']),('Ghi chú',r['notes'])])
        if r.get('payment_deadline') and r['status']=='confirmed':
            label(detail,'Hạn thanh toán: '+display_datetime(r['payment_deadline']),10,WARNING,wraplength=245).pack(anchor='w',pady=4)
        kind=service_primary(r)
        def btn(title,fn,primary=False):button(actions,title,lambda:view._safe(fn),primary).pack(fill='x',pady=2)
        if kind=='confirm':
            btn('Xác nhận còn dịch vụ',lambda:transition(r,'confirmed','confirmed','Dịch vụ còn khả dụng và đúng lịch? Sau xác nhận khách mới thanh toán.'),True)
            btn('Từ chối / hủy yêu cầu',lambda:transition(r,'cancelled','history','Từ chối yêu cầu chưa thanh toán?'))
        elif kind=='collect':
            btn('Thu đủ tiền tại quầy',lambda:view._collect_service_payment(r),True)
            btn('Hủy yêu cầu',lambda:transition(r,'cancelled','history','Hủy yêu cầu chưa thanh toán?'))
        elif kind=='wait':
            label(detail,'Khách thanh toán qua VNPay trên ứng dụng. Lễ tân không thu thay.',10,WARNING,True,wraplength=245).pack(anchor='w',pady=5)
            btn('Cập nhật thanh toán',reload)
            btn('Từ chối / hủy yêu cầu',lambda:transition(r,'cancelled','history','Hủy yêu cầu chưa thanh toán? Giao dịch đang chờ ngân hàng sẽ bị chặn.'))
        elif kind=='start':btn('Bắt đầu phục vụ',lambda:transition(r,'in_progress','in_progress','Bắt đầu cung cấp dịch vụ đã thanh toán?'),True)
        elif kind=='finish':btn('Xác nhận hoàn thành',lambda:transition(r,'completed','history','Đã phục vụ xong? Không thu lại tiền dịch vụ.'),True)
        btn('Chi phí theo đơn',lambda:view._booking_service_details(from_order=True))
    view.tree.bind('<<TreeviewSelect>>',lambda _:view._safe(show))
    iid=getattr(view,'_service_selected','')
    if iid and view.tree.exists(iid):view.tree.selection_set(iid);view.tree.see(iid)
    elif len(view.rows)==1:view.tree.selection_set(view.tree.get_children()[0])
    show()
    def auto_refresh():
        active=view.c.service_orders(query=query,status='open')
        fresh=(sorted(view.c.service_orders(query=query,status='completed')+view.c.service_orders(query=query,status='cancelled'),key=lambda r:r['id'],reverse=True)[:500] if mode=='history' else active if mode=='open' else [r for r in active if r['status']==mode])
        refresh_table(view,fresh,cols,show)
        count_label.configure(text=f'{len(fresh)} yêu cầu · '+('Đang xử lý' if mode=='open' else dict(SERVICE_TABS)[mode]))
        for child,(k,name) in zip(tab_widgets.winfo_children(),SERVICE_TABS):
            child.configure(text=name if k=='history' and mode!='history' else f'{name} ({len(fresh) if k=="history" else sum(r["status"]==k for r in active)})')
    view._task_refresh=auto_refresh


def walkin(view):
    """Search actual inventory, quote selected rooms, then reuse the booking form."""
    filters=card(view.body,padx=10,pady=10);filters.pack(fill='x')
    label(filters,'01  Nhu cầu của khách',13,NAVY,True).pack(anchor='w')
    today=hotel_today()
    defaults=getattr(view,'_staff_booking_search',(str(today),str(today+timedelta(days=1)),'2'))
    start,end,guests=(tk.StringVar(value=str(v)) for v in defaults)
    refresh_booking_dates(start,end)
    line=tk.Frame(filters,bg=WHITE);line.pack(fill='x',pady=5)
    types=['Tất cả hạng phòng']+[name for _,name in view.c.choices('types')];kind=tk.StringVar(value=types[0])
    for i,(title,var) in enumerate([('Ngày nhận',start),('Ngày trả',end),('Số khách',guests),('Hạng phòng',kind)]):
        cell=tk.Frame(line,bg=WHITE);cell.grid(row=0,column=i,sticky='ew',padx=3);line.columnconfigure(i,weight=1)
        label(cell,title,9).pack(anchor='w')
        if i<2:booking_date_entry(cell,var,start,end,11).pack(fill='x')
        elif i==2:ttk.Spinbox(cell,from_=1,to=30,textvariable=var,width=5).pack(fill='x')
        else:ttk.Combobox(cell,textvariable=var,values=types,state='readonly',width=15).pack(fill='x')
    left,detail,actions=split(view.body)
    label(left,'02  Chọn phòng trống',13,NAVY,True).pack(anchor='w')
    label(left,'Giữ Ctrl để chọn nhiều phòng trong cùng một đơn.',9,wraplength=380).pack(anchor='w')
    results=tk.Frame(left,bg=WHITE);results.pack(fill='both',expand=True)
    found=[];searched=None
    def inputs():return (start.get(),end.get(),guests.get(),kind.get())
    def update(_=None):
        clear(detail);clear(actions)
        label(detail,'03  Báo giá & đặt phòng',13,NAVY,True).pack(anchor='w')
        if searched!=inputs():label(detail,'Nhu cầu đã thay đổi. Tìm phòng lại trước khi đặt.',10,WARNING,wraplength=245).pack(anchor='w');return
        ids=[int(i) for i in view.tree.selection()] if view.tree else []
        if not ids:label(detail,'Chọn phòng để xem tổng giá thực tế.',10,wraplength=245).pack(anchor='w');return
        selected=[r for r in found if r['id'] in ids]
        fields(detail,[('Phòng đã chọn',', '.join(r['number'] for r in selected)),('Tổng sức chứa',sum(r['capacity'] for r in selected)),('Số khách',guests.get())])
        try:quote=view.c.quote_rooms(ids,start.get(),end.get(),guests.get())
        except ValueError as exc:label(detail,str(exc),10,WARNING,wraplength=245).pack(anchor='w',pady=6);return
        fields(detail,[('Số đêm',len(quote['nights'])),('Phải thu 100%',vnd(quote['total']))])
        label(detail,'Không hoàn tiền khi hủy, không đến hoặc trả sớm.',10,WARNING,wraplength=245).pack(anchor='w',pady=8)
        def book():
            if searched!=inputs():raise ValueError('Vui lòng tìm phòng lại.')
            view._staff_booking_search=(start.get(),end.get(),guests.get())
            from hotel.views.receptionist.walkin_wizard import open_wizard
            open_wizard(view,ids,(start.get(),end.get(),guests.get()),quote,', '.join(r['number'] for r in selected))
        button(actions,'Nhập khách & thu tiền',lambda:view._safe(book),True).pack(fill='x')
    def load():
        nonlocal searched,found
        searched=None;found=[];view.tree=None;clear(results);update()
        # Search with one guest to allow combinations; quote validates total capacity.
        if not 1<=int(guests.get())<=30:raise ValueError('Số khách từ 1 đến 30.')
        if date.fromisoformat(start.get())<hotel_today() or date.fromisoformat(end.get())<=date.fromisoformat(start.get()):raise ValueError('Ngày lưu trú không hợp lệ.')
        found=view.c.available(start.get(),end.get(),1,room_type_id=choice_id(kind.get()) if kind.get()!=types[0] else None)
        searched=inputs();view.rows=found
        view.tree=table(results,[('number','Phòng',65),('type','Hạng phòng',145),('capacity','Sức chứa',78),('price','Giá TB/đêm',118)],found,multi=True)
        view.tree.bind('<<TreeviewSelect>>',lambda _:view._safe(update))
        label(results,f'{len(found)} phòng khả dụng trong toàn bộ kỳ lưu trú.',9).pack(anchor='w',pady=4)
        update()
    button(filters,'Tìm phòng trống',lambda:view._safe(load),True).pack(anchor='e')
    for var in (start,end,guests,kind):var.trace_add('write',lambda *_:view._safe(update))
    update()


def dashboard(view):
    from hotel.views.receptionist.frontdesk import open_booking
    data=view.c.frontdesk_overview()
    top=tk.Frame(view.body,bg=BACKGROUND);top.pack(fill='x',pady=(0,8))
    text(top,'Hôm nay · '+hotel_today().strftime('%d/%m/%Y'),11,MUTED,BACKGROUND).pack(side='left')
    button(top,'Làm mới',lambda:view.render('dashboard')).pack(side='right')
    button(top,'Phòng chờ dọn',view._room_map_page,True).pack(side='right',padx=5)
    tiles=tk.Frame(view.body,bg=BACKGROUND);tiles.pack(fill='x',pady=(0,8))
    def svc():view.service_order_filters={'status':'pending'};view._on_nav('service_orders')
    items=[('Nhận phòng',len(data['arrivals']),'Khách đến hạn nhận',lambda:open_booking(view,'arrivals')),
           ('Trả phòng',len(data['departures']),'Khách đến hạn trả',lambda:open_booking(view,'departures')),
           ('Đặt tại quầy','+', 'Tìm phòng cho khách mới',lambda:view._on_nav('walkin_booking')),
           ('Dịch vụ',len(data['services']),'Yêu cầu chưa hoàn thành',svc)]
    metric_labels=[]
    for i,(title,n,desc,fn) in enumerate(items):
        tiles.columnconfigure(i,weight=1,uniform='work');cell=card(tiles,padx=8,pady=8);cell.grid(row=0,column=i,sticky='nsew',padx=3)
        label(cell,title,11,NAVY,True).pack(anchor='w');metric=label(cell,n,22,ACCENT,True);metric.pack(anchor='w');metric_labels.append(metric)
        label(cell,desc,9,wraplength=125).pack(anchor='w');button(cell,'Mở xử lý',fn,True).pack(fill='x',pady=(5,0))
    panel=card(view.body,padx=10,pady=10);panel.pack(fill='both',expand=True)
    status_label=label(panel,f"Đang lưu trú: {len(data['staying'])} đơn · Phòng có khách: {data['occupied']}/{data['rooms']}",11,NAVY,True);status_label.pack(anchor='w')
    tabs=ttk.Notebook(panel);tabs.pack(fill='both',expand=True,pady=7)
    dash_tables={}
    for title,k in [('Cần nhận phòng','arrivals'),('Cần trả phòng','departures'),('Chờ thanh toán','pending')]:
        page=ttk.Frame(tabs,padding=5);tabs.add(page,text=f'{title} ({len(data[k])})')
        cols=[('code','Mã đặt',135),('customer','Khách hàng',160),('room','Phòng',75),('checkin' if k=='arrivals' else 'checkout','Ngày nhận' if k=='arrivals' else 'Ngày trả',110)]
        rows=data[k];t=table(page,cols,rows);dash_tables[k]=(t,cols,page,title,rows)
        def open_row(_=None,t=t,k=k,rows=rows):
            if t.selection():
                r=next(r for r in rows if str(r['id'])==t.selection()[0]);view._desk_filter=k;view._desk_query=r['code'];view._desk_selected=str(r['id']);view._on_nav('bookings')
            else:open_booking(view,k)
        t.bind('<Double-1>',open_row);button(page,'Mở đơn / danh sách',open_row).pack(anchor='e',pady=4)

    def auto_dashboard():
        fresh=view.c.frontdesk_overview()
        for widget,n in zip(metric_labels,[len(fresh['arrivals']),len(fresh['departures']),'+',len(fresh['services'])]):widget.configure(text=str(n))
        status_label.configure(text=f"Đang lưu trú: {len(fresh['staying'])} đơn · Phòng có khách: {fresh['occupied']}/{fresh['rooms']}")
        for k,(t,cols,page,title,rows) in dash_tables.items():
            if rows==fresh[k]:continue
            rows[:]=fresh[k];ids={str(r['id']) for r in rows}
            for iid in t.get_children():
                if iid not in ids:t.delete(iid)
            for i,r in enumerate(rows):
                iid=str(r['id']);vals=[pretty(r.get(c[0],'')) for c in cols]
                if t.exists(iid):t.item(iid,values=vals);t.move(iid,'',i)
                else:t.insert('','end',iid=iid,values=vals)
            tabs.tab(page,text=f'{title} ({len(rows)})')
    view._task_refresh=auto_dashboard
