"""Customer account workspace. No database writes outside existing controller actions."""
import re
import tkinter as tk
from tkinter import ttk, filedialog
from datetime import date
from hotel.models.common import hotel_today
from hotel.views.customer.theme import BACKGROUND, DEEP, EDGE, FONT, INK, MUTED, NAVY, WHITE, GOLD_LIGHT, solid_button, text
from hotel.views.components.widget_helpers import error, success, booking_date_entry
from hotel.views.components.booking_detail import display_date, STATUS, PAYMENT
from hotel.views.components.service_details import show_booking_services

LABELS = {'pending':'Chờ xác nhận','confirmed':'Đã xác nhận','checked_in':'Đang lưu trú','checked_out':'Hoàn thành','cancelled':'Đã hủy','no_show':'Không đến','expired':'Hết hạn'}


def frame(p, bg=WHITE, **kw): return tk.Frame(p, bg=bg, **kw)
def card(p, **kw): return frame(p, highlightbackground=EDGE, highlightthickness=1, padx=14, pady=12, **kw)
def heading(p, title, size=22):
    return tk.Label(p,text=title,fg=NAVY,bg=p.cget('bg'),font=('Georgia',size),anchor='w',justify='left')
def line(p): frame(p,EDGE,height=1).pack(fill='x',pady=8)
def note(p,s): text(p,s,10,MUTED,p.cget('bg'),wraplength=570,justify='left').pack(anchor='w',pady=4)
def pair(p,k,v):
    if v is None: return
    r=frame(p,p.cget('bg'));r.pack(fill='x',pady=3)
    text(r,k,10,MUTED,r.cget('bg'),wraplength=180,justify='left').pack(side='left')
    text(r,str(v),10,NAVY,r.cget('bg'),'bold',wraplength=250,justify='right').pack(side='right')
def status(p,key):
    bg,fg=STATUS.get(key,(BACKGROUND,MUTED))
    return tk.Label(p,text=LABELS.get(key,key or '—'),bg=bg,fg=fg,font=(FONT,9,'bold'),padx=8,pady=4)
def action(p,caption,fn,light=True):
    b=solid_button(p,caption,fn,light=light);b.configure(padx=9,pady=6);return b

def call(view, fn, default=None):
    try: return fn()
    except Exception as exc: error(view,exc);return default

def workspace(view,tab,title,desc='',page='account',subpage=''):
    user=view.c.user
    if not user or user.get('role')!='customer':
        view.app.show_login();return None
    view._remember_page(page);view._clear();view._account_subpage=subpage
    wrap=frame(view.content,BACKGROUND,padx=28,pady=22);wrap.pack(fill='x')
    wrap.columnconfigure(0,weight=0,minsize=206);wrap.columnconfigure(1,weight=1)
    sidebar=card(wrap,width=206);sidebar.grid(row=0,column=0,sticky='new',padx=(0,18))
    name=str(user.get('name') or 'Khách hàng');initials=''.join(w[0].upper() for w in name.split()[-2:])
    tk.Label(sidebar,text=initials,bg=DEEP,fg=WHITE,font=(FONT,17,'bold'),padx=10,pady=7).pack(anchor='w')
    text(sidebar,name,11,NAVY,WHITE,'bold',wraplength=170,justify='left').pack(anchor='w',pady=(7,2))
    text(sidebar,user.get('email') or 'Khách hàng',9,MUTED,WHITE,wraplength=170,justify='left').pack(anchor='w');line(sidebar)
    for key,label,fn in [('overview','Tổng quan',view.show_account),('bookings','Đặt phòng của tôi',view.show_lookup),('services','Dịch vụ của tôi',lambda:view.show_account('services')),('invoices','Hóa đơn và thanh toán',lambda:view.show_account('invoices')),('stays','Lịch sử lưu trú',lambda:view.show_account('stays')),('notices','Thông báo',lambda:view.show_account('notices')),('profile','Thông tin cá nhân',lambda:view.show_account('profile')),('security','Bảo mật tài khoản',lambda:view.show_account('security'))]:
        tk.Button(sidebar,text=label,command=fn,anchor='w',bg=GOLD_LIGHT if key==tab else WHITE,fg=DEEP if key==tab else INK,activebackground=BACKGROUND,bd=0,relief='flat',font=(FONT,10,'bold' if key==tab else 'normal'),padx=9,pady=9,cursor='hand2').pack(fill='x')
    line(sidebar);action(sidebar,'Đăng xuất',view._confirm_logout).pack(fill='x')
    body=frame(wrap,BACKGROUND);body.grid(row=0,column=1,sticky='nsew')
    heading(body,title,24).pack(fill='x');note(body,desc)
    return body

def finish(view): view._footer();view._fit_page()

def ledger(view,booking_id): return call(view,lambda:view.c.booking_service_details(booking_id))
def invoice(view,code,inv_id):
    path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f'hoa_don_{code}.pdf',filetypes=[('PDF','*.pdf')])
    if path:
        try: view.c.export_invoice(inv_id,path);success(view,'Đã tải hóa đơn PDF: '+path)
        except Exception as exc: error(view,exc)
def payment(view,code):
    from hotel.views.components.booking_payment import show_booking_payment
    call(view,lambda:show_booking_payment(view,view.c,code,on_verified=lambda _:view.show_lookup(code)))
def receipt(view,code):
    path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f'phieu_thu_{code}.pdf',filetypes=[('PDF','*.pdf')])
    if path:
        try: view.c.export_booking_payment_receipt(code,path);success(view,'Đã tải phiếu thu PDF: '+path)
        except Exception as exc: error(view,exc)

def photo(view,p,data,covers,height=110,width=150):
    # Only a matching room-type cover from the catalog; never an unrelated image.
    typ=data.get('room_type');path=covers.get(typ) if typ else None
    holder=frame(p,BACKGROUND,width=width,height=height);holder.pack(side='left',fill='y',padx=(0,12));holder.pack_propagate(False)
    if path: text(holder,'Ảnh hạng phòng',9,MUTED,BACKGROUND).pack(side='bottom',fill='x')
    view._room_picture(holder,{'image_path':path},height)
def covers(view):
    try:return {x['name']:x.get('image_path') for x in view.c.public_types()}
    except Exception:return {}

def booking_card(view,parent,row,data,photos):
    box=card(parent);box.pack(fill='x',pady=6)
    photo(view,box,data,photos,112,150)
    info=frame(box);info.pack(side='left',fill='both',expand=True)
    top=frame(info);top.pack(fill='x');text(top,row['code'],10,DEEP,WHITE,'bold').pack(side='left');status(top,data.get('status',row['status'])).pack(side='right')
    heading(info,(data.get('room_type') or 'Phòng nghỉ').replace('\n',' · ')+' · '+str(row['room']),15).pack(anchor='w',fill='x')
    note(info,f"Nhận {display_date(row['checkin'])}  •  Trả {display_date(row['checkout'])}")
    line(info);bottom=frame(info);bottom.pack(fill='x')
    left=frame(bottom);left.pack(side='left',fill='x',expand=True)
    if data.get('room_total') is not None: text(left,'Tiền phòng: '+str(data['room_total']),11,DEEP,WHITE,'bold').pack(anchor='w')
    if data.get('online_payment_state'): text(left,PAYMENT.get(data['online_payment_state'],data['online_payment_state']),9,MUTED,WHITE).pack(anchor='w')
    action(bottom,'Xem chi tiết',lambda:view.show_lookup(row['code'])).pack(side='right')

def account(view,tab='overview'):
    user=view.c.user or {};titles={'overview':'Xin chào, '+str(user.get('name') or 'Khách hàng'),'services':'Dịch vụ của tôi','invoices':'Hóa đơn và thanh toán','stays':'Lịch sử lưu trú','notices':'Trung tâm thông báo','profile':'Thông tin cá nhân','security':'Bảo mật tài khoản'}
    descs={'stays':'Xem lại kỳ lưu trú đã hoàn thành. Đặt lại phòng sẽ kiểm tra ngày mới và giá hiện tại.', 'profile':'Quản lý hồ sơ cá nhân. Hóa đơn đã phát hành giữ thông tin theo nghiệp vụ hiện có.', 'security':'Cập nhật mật khẩu để bảo vệ tài khoản và thông tin lưu trú.', 'notices':'Theo dõi cập nhật về đặt phòng, dịch vụ và thanh toán.'}
    p=workspace(view,tab,titles.get(tab,titles['overview']),descs.get(tab,'Quản lý chuyến đi, dịch vụ và tài khoản GrandStay Hotel.'),subpage=tab if tab in descs else '')
    if p is None:return
    if tab=='overview':
        profile=call(view,view.c.own_customer_profile);rows=call(view,view.c.customer_history);invs=call(view,view.c.own_invoices)
        metric=frame(p,BACKGROUND);metric.pack(fill='x',pady=10)
        # Do not equate stays started with stays completed. Outstanding invoices are not all outstanding charges.
        unpaid='—'
        if invs is not None:
            # Controller vnd() formats integer VND using comma thousands separators.
            amounts=[str(i.get('due','')).strip() for i in invs]
            if all(re.fullmatch(r'[0-9,]+\s*₫',v) for v in amounts):
                unpaid=f"{sum(int(v.replace(',', '').replace('₫','').strip()) for v in amounts):,} ₫"
        values=[('Tổng lượt đặt phòng',profile.get('booking_count','—') if profile else '—'),('Lưu trú hoàn thành',sum(r['status']=='checked_out' for r in rows) if rows is not None else '—'),('Tổng đã thanh toán',profile.get('paid_total','—') if profile else '—'),('Còn thiếu hóa đơn',unpaid)]
        for i,(k,v) in enumerate(values):
            metric.columnconfigure(i,weight=1,uniform='accountmetrics');c=card(metric);c.grid(row=0,column=i,sticky='nsew',padx=3);text(c,k,9,MUTED,WHITE,wraplength=140,justify='left').pack(anchor='w');text(c,str(v),15,DEEP,WHITE,'bold',wraplength=150).pack(anchor='w',pady=(6,0))
        note(p,'Khoản còn thiếu chỉ tính hóa đơn đã phát hành; chi phí lưu trú chưa chốt xem tại từng đơn.')
        quick=card(p);quick.pack(fill='x',pady=7)
        for i,(name,fn) in enumerate([('Đặt phòng mới',view.show_rooms),('Xem đặt phòng',view.show_lookup),('Danh mục dịch vụ',view.show_services),('Xem hóa đơn',lambda:view.show_account('invoices')),('Trò chuyện AI',view.ask)]):
            action(quick,name,fn,i!=0).grid(row=i//3,column=i%3,sticky='ew',padx=3,pady=3);quick.columnconfigure(i%3,weight=1)
        if rows is not None:
            cols=frame(p,BACKGROUND);cols.pack(fill='x',pady=8)
            upcoming=sorted([r for r in rows if r['status']=='confirmed' and r['checkin']>=str(hotel_today())],key=lambda r:r['checkin'])
            current=[r for r in rows if r['status']=='checked_in'];photos=covers(view)
            for i,(label,items) in enumerate([('Đặt phòng sắp tới',upcoming),('Lượt lưu trú hiện tại',current)]):
                cols.columnconfigure(i,weight=1,uniform='staycards');c=card(cols);c.grid(row=0,column=i,sticky='nsew',padx=4);heading(c,label,15).pack(anchor='w');line(c)
                if not items: note(c,'Chưa có lượt lưu trú phù hợp.');continue
                r=items[0];d=call(view,lambda:view.c.lookup(r['code']),{});ph=frame(c,BACKGROUND,height=135);ph.pack(fill='x');ph.pack_propagate(False);view._room_picture(ph,{'image_path':photos.get(d.get('room_type'))},135)
                status(c,r['status']).pack(anchor='w',pady=6);note(c,r['code']);heading(c,'Phòng '+str(r['room']),15).pack(anchor='w');note(c,display_date(r['checkin'])+' – '+display_date(r['checkout']));action(c,'Xem chi tiết',lambda code=r['code']:view.show_lookup(code)).pack(anchor='w',pady=4)
                if i==1:
                    costs=ledger(view,r['id'])
                    if costs:
                        line(c);pair(c,'Dịch vụ đã ghi phí',costs.get('service_total'));pair(c,'Còn lại tạm tính',costs.get('due'))
                    action(c,'Dịch vụ và chi phí',lambda rid=r['id']:call(view,lambda:show_booking_services(view,view.c,rid))).pack(anchor='w')
        notices(view,p,limit=3)
    elif tab=='invoices':
        from hotel.views.customer.invoice_ui import invoice_list
        invoice_list(view,p)
    elif tab=='services':
        from hotel.views.customer.services import my_services
        my_services(view,p)
    elif tab in ('stays','profile','security','notices'):
        from hotel.views.customer import personal_ui
        {'stays':personal_ui.stays,'profile':personal_ui.profile,'security':personal_ui.security,'notices':personal_ui.notifications}[tab](view,p)
    finish(view)

def notices(view,p,limit=None):
    c=card(p);c.pack(fill='x',pady=8);heading(c,'Thông báo gần đây' if limit else 'Thông báo của bạn',16).pack(anchor='w');rows=call(view,view.c.notifications)
    if rows is not None and not rows:note(c,'Chưa có thông báo.')
    for r in (rows or [])[:limit]:
        box=frame(c,BACKGROUND,padx=10,pady=7);box.pack(fill='x',pady=4);text(box,r['title'],11,NAVY,BACKGROUND,'bold',wraplength=540,justify='left').pack(anchor='w');note(box,r['body']);note(box,r['date'])
        if not r['read']:
            def mark(r=r):
                try:view.c.mark_notification(r['id']);view.show_account('overview' if limit else 'notices')
                except Exception as exc:error(view,exc)
            action(box,'Đánh dấu đã đọc',mark).pack(anchor='e')
    if limit:action(c,'Xem tất cả thông báo',lambda:view.show_account('notices')).pack(anchor='e')

def bookings(view,code=''):
    if code:return detail(view,code)
    saved=getattr(view,'_account_list_state',{}) if getattr(view,'_account_subpage','') in ('detail','change') and view._current_page=='lookup' else {}
    p=workspace(view,'bookings','Đặt phòng của tôi','Theo dõi toàn bộ đơn đặt phòng và tình trạng thanh toán.',page='lookup',subpage='list')
    if p is None:return
    rows=call(view,view.c.customer_history)
    if rows is None:finish(view);return
    photos=covers(view);cache={};selected=tk.StringVar(master=p,value=saved.get('status',''));query=tk.StringVar(master=p,value=saved.get('query',''));period=tk.StringVar(master=p,value=saved.get('period','Tất cả thời gian'));index=[saved.get('index',0)]
    tabs=frame(p,BACKGROUND);tabs.pack(fill='x',pady=8)
    for i,(k,label) in enumerate([('','Tất cả'),*LABELS.items()]):
        tk.Radiobutton(tabs,text=label,variable=selected,value=k,indicatoron=False,bg=WHITE,fg=NAVY,selectcolor=GOLD_LIGHT,activebackground=BACKGROUND,relief='flat',bd=0,padx=7,pady=6,font=(FONT,9),command=lambda:reset()).grid(row=i//4,column=i%4,sticky='ew',padx=2,pady=2);tabs.columnconfigure(i%4,weight=1)
    bar=card(p);bar.pack(fill='x',pady=6)
    text(bar,'Tìm mã đơn / phòng',10,MUTED,WHITE).pack(side='left',padx=(0,6));ttk.Entry(bar,textvariable=query,width=14).pack(side='left',fill='x',expand=True,ipady=4);combo=ttk.Combobox(bar,textvariable=period,state='readonly',values=['Tất cả thời gian','Sắp tới','Đã qua'],width=17);combo.pack(side='right',padx=(8,0),ipady=3)
    results=frame(p,BACKGROUND);results.pack(fill='x');pager=frame(p,BACKGROUND);pager.pack(fill='x',pady=8)
    def draw():
        for holder in (results,pager):
            for w in holder.winfo_children():w.destroy()
        today=str(hotel_today());q=query.get().strip().casefold();chosen=[r for r in rows if (not selected.get() or r['status']==selected.get()) and (not q or q in str(r['code']).casefold() or q in str(r['room']).casefold()) and (period.get()=='Tất cả thời gian' or (period.get()=='Sắp tới' and r['checkin']>=today) or (period.get()=='Đã qua' and r['checkout']<today))]
        pages=max(1,(len(chosen)+5)//6);index[0]=max(0,min(index[0],pages-1))
        if not chosen:note(results,'Không có đơn đặt phòng phù hợp.')
        for r in chosen[index[0]*6:index[0]*6+6]:
            k=r['code']
            if k not in cache:
                try:cache[k]=view.c.lookup(k)
                except Exception:cache[k]={}
            booking_card(view,results,r,cache[k],photos)
        text(pager,f'{len(chosen)} đơn · Trang {index[0]+1}/{pages}',10,MUTED,BACKGROUND).pack(side='left')
        def move(delta):index[0]+=delta;draw()
        nxt=action(pager,'Sau ›',lambda:move(1));nxt.pack(side='right');nxt.configure(state='normal' if index[0]+1<pages else 'disabled')
        prev=action(pager,'‹ Trước',lambda:move(-1));prev.pack(side='right',padx=5);prev.configure(state='normal' if index[0] else 'disabled')
        view._account_list_state=dict(status=selected.get(),query=query.get(),period=period.get(),index=index[0])
        view.after_idle(view._fit_page)
    def reset(*_):index[0]=0;draw()
    query.trace_add('write',reset);combo.bind('<<ComboboxSelected>>',reset);draw()
    action(p,'Liên kết đơn đã đặt tại quầy',view.request_old_history).pack(anchor='w',pady=7);finish(view)

def detail(view,code, origin=None):
    if not view.c.user or view.c.user.get('role')!='customer':view.app.show_login();return
    d=call(view,lambda:view.c.lookup(code))
    if not d:return bookings(view)
    p=workspace(view,'bookings','Chi tiết đặt phòng #'+d['code'],'Thông tin lưu trú và chi phí được lấy từ đơn đặt phòng của bạn.',page='lookup',subpage='detail')
    if p is None:return
    view._account_detail_code=d['code'];view._stay_detail_origin=origin=='stays'
    action(p,'‹ Quay lại lịch sử lưu trú' if origin=='stays' else '‹ Quay lại đặt phòng của tôi',lambda:view.show_account('stays') if origin=='stays' else view.show_lookup()).pack(anchor='w',pady=5)
    top=card(p);top.pack(fill='x',pady=6);heading(top,'Tiến trình lưu trú',16).pack(side='left');status(top,d.get('status')).pack(side='right')
    state=d.get('status');steps=['pending','confirmed','checked_in','checked_out']
    if state in steps:
        track=card(p);track.pack(fill='x',pady=5)
        for i,k in enumerate(steps):
            track.columnconfigure(i,weight=1,uniform='progress');tk.Label(track,text=('✓ ' if i<steps.index(state) else '● ' if i==steps.index(state) else '○ ')+LABELS[k],bg=GOLD_LIGHT if i<=steps.index(state) else BACKGROUND,fg=DEEP if i<=steps.index(state) else MUTED,font=(FONT,9),pady=8).grid(row=0,column=i,sticky='ew',padx=2)
    cols=frame(p,BACKGROUND);cols.pack(fill='x',pady=8)
    for i in range(2):cols.columnconfigure(i,weight=1,uniform='detailcols')
    who=card(cols);who.grid(row=0,column=0,sticky='nsew',padx=(0,5));heading(who,'Thông tin người đặt',15).pack(anchor='w');line(who);pair(who,'Khách hàng',d.get('customer'))
    # The booking lookup does not expose historical contact snapshots. Do not substitute account contacts.
    stay=card(cols);stay.grid(row=0,column=1,sticky='nsew',padx=(5,0));heading(stay,'Thời gian lưu trú',15).pack(anchor='w');line(stay);pair(stay,'Nhận phòng',display_date(d['checkin']));pair(stay,'Trả phòng',display_date(d['checkout']))
    try:pair(stay,'Số đêm',(date.fromisoformat(d['checkout'])-date.fromisoformat(d['checkin'])).days)
    except ValueError:pass
    cost=card(p);cost.pack(fill='x',pady=8);heading(cost,'Phòng đã đặt & chi phí thanh toán',16).pack(anchor='w');line(cost)
    room=frame(cost);room.pack(fill='x');photo(view,room,d,covers(view),85,115);info=frame(room);info.pack(side='left',fill='both',expand=True);heading(info,'Phòng '+str(d['room']),15).pack(anchor='w');note(info,d.get('room_type') or '');pair(info,'Tiền phòng',d.get('room_total'));line(cost)
    data=ledger(view,d['id']) if d.get('id') is not None else None
    if data:
        for k,label in [('room_total','Tiền phòng'),('service_total','Dịch vụ đã ghi phí'),('discount','Giảm giá'),('paid','Đã thanh toán'),('due','Còn phải trả' if data.get('invoice_id') else 'Còn lại tạm tính')]:pair(cost,label,data.get(k))
    else:
        pair(cost,'Tiền đã nhận qua đặt cọc',d.get('deposit'));pair(cost,'Còn phải thu hóa đơn',d.get('due'));pair(cost,'Tiền phòng còn phải thu',d.get('room_balance_due'))
    if d.get('online_payment'):pair(cost,'Đối soát thanh toán',PAYMENT.get(d.get('online_payment_state'),d.get('online_payment_state')))
    actions=card(p);actions.pack(fill='x',pady=8);buttons=[]
    if state in ('pending','confirmed','checked_in'):buttons.append(('Soạn yêu cầu thay đổi',lambda:change(view,d)))
    if state in ('pending','confirmed'):buttons.append(('Yêu cầu hủy phòng',lambda:cancel_request(view,d['code'])))
    if d.get('id') is not None:buttons.append(('Dịch vụ và chi phí',lambda:call(view,lambda:show_booking_services(view,view.c,d['id']))))
    if d.get('online_payment'):buttons.append(('Thanh toán / đối soát',lambda:payment(view,d['code'])))
    if d.get('online_payment_state')=='verified':buttons.append(('Tải phiếu thu',lambda:receipt(view,d['code'])))
    if d.get('has_invoice') and d.get('invoice_id'):buttons.append(('Tải hóa đơn PDF',lambda:invoice(view,d['code'],d['invoice_id'])))
    buttons.append(('Hỗ trợ AI',view.ask))
    for i,(label,fn) in enumerate(buttons):action(actions,label,fn).grid(row=i//2,column=i%2,sticky='ew',padx=3,pady=3);actions.columnconfigure(i%2,weight=1)
    finish(view)

def change(view,d):
    # No customer change-request endpoint in V4: compose a draft only, never impersonate staff.
    p=workspace(view,'bookings','Yêu cầu thay đổi đặt phòng','Soạn nội dung để liên hệ lễ tân. Chưa gửi yêu cầu vào hệ thống.',page='lookup',subpage='change')
    if p is None:return
    view._account_detail_code=d['code'];action(p,'‹ Quay lại chi tiết',lambda:view.show_lookup(d['code'])).pack(anchor='w',pady=6)
    summary=card(p);summary.pack(fill='x',pady=8);heading(summary,d['code']+' · Phòng '+str(d['room']),16).pack(anchor='w');note(summary,display_date(d['checkin'])+' – '+display_date(d['checkout']))
    box=card(p);box.pack(fill='x',pady=8);kind=tk.StringVar(master=box,value='Đổi ngày lưu trú');start=tk.StringVar(master=box,value=max(str(hotel_today()),d['checkin']));end=tk.StringVar(master=box,value=d['checkout'])
    from datetime import timedelta
    if end.get()<=start.get():end.set(str(date.fromisoformat(start.get())+timedelta(days=1)))
    text(box,'Loại yêu cầu',10,NAVY,WHITE,'bold').pack(anchor='w');selector=ttk.Combobox(box,textvariable=kind,values=['Đổi ngày lưu trú','Đổi phòng'],state='readonly');selector.pack(fill='x',ipady=5,pady=5)
    dates=frame(box);dates.pack(fill='x',pady=8)
    for i,(caption,var) in enumerate([('Ngày nhận mong muốn',start),('Ngày trả mong muốn',end)]):
        cell=frame(dates);cell.grid(row=0,column=i,sticky='ew',padx=4);dates.columnconfigure(i,weight=1);text(cell,caption,10,NAVY,WHITE).pack(anchor='w');booking_date_entry(cell,var,start,end,16).pack(fill='x',pady=4)
    def toggle(*_):
        if kind.get()=='Đổi ngày lưu trú':dates.pack(fill='x',pady=8,before=reasonlabel)
        else:dates.pack_forget()
    reasonlabel=text(box,'Lý do / phòng mong muốn',10,NAVY,WHITE,'bold');reasonlabel.pack(anchor='w');reason=tk.Text(box,height=5,wrap='word',font=(FONT,10),highlightbackground=EDGE,highlightthickness=1,bd=0);reason.pack(fill='x',pady=6);selector.bind('<<ComboboxSelected>>',toggle)
    note(box,'Chi phí phát sinh: cần lễ tân kiểm tra. Chưa có báo giá thay đổi dành cho khách hàng.')
    note(box,'Bản nháp không thay đổi đơn, không giữ phòng mới và không hủy đặt phòng.')
    def copy():
        r=reason.get('1.0','end-1c').strip()
        if not r:error(view,ValueError('Vui lòng nhập lý do.'));return
        msg=f"Mã đặt phòng: {d['code']}\nLoại yêu cầu: {kind.get()}\n"
        if kind.get()=='Đổi ngày lưu trú':
            try:
                a,b=date.fromisoformat(start.get()),date.fromisoformat(end.get())
                if a<hotel_today() or b<=a:raise ValueError('Ngày lưu trú không hợp lệ.')
            except ValueError as exc:error(view,exc);return
            msg+=f'Ngày nhận mong muốn: {start.get()}\nNgày trả mong muốn: {end.get()}\n'
        msg+='Lý do: '+r;view.clipboard_clear();view.clipboard_append(msg);success(view,'Đã sao chép bản nháp. Hãy gửi cho lễ tân qua kênh liên hệ của khách sạn. Chưa gửi vào hệ thống.')
    row=frame(box);row.pack(fill='x',pady=8);action(row,'Hủy bỏ',lambda:view.show_lookup(d['code'])).pack(side='left');action(row,'Sao chép yêu cầu',copy,False).pack(side='right');finish(view)


# Cancellation request is a separate view. No staff-only calls or writes.
def cancel_request(view, code):
    if not view.c.user or view.c.user.get('role') != 'customer':
        view.app.show_login()
        return
    d = call(view, lambda: view.c.lookup(code))
    if not d:
        return
    if d.get('status') not in ('pending', 'confirmed'):
        error(view, ValueError('Đơn không còn ở trạng thái có thể soạn yêu cầu hủy trước khi nhận phòng. Vui lòng liên hệ lễ tân.'))
        return view.show_lookup(code)

    p = workspace(view, 'bookings', 'Yêu cầu hủy phòng',
                  'Kiểm tra thông tin đơn và chính sách hoàn tiền trước khi liên hệ lễ tân.',
                  page='lookup', subpage='cancel')
    if p is None:
        return
    code = d['code']
    view._account_detail_code = code
    back = lambda: view.show_lookup(code)
    action(p, '‹ Quay lại chi tiết đặt phòng', back).pack(anchor='w', pady=(2, 10))

    # Full-width summary, all values from the authorized booking lookup / ledger.
    summary = card(p)
    summary.pack(fill='x', pady=(0, 10))
    top = frame(summary)
    top.pack(fill='x')
    heading(top, 'Thông tin đặt phòng', 16).pack(side='left')
    status(top, d.get('status')).pack(side='right')
    line(summary)
    pair(summary, 'Mã đặt phòng', code)
    pair(summary, 'Thông tin phòng', 'Phòng ' + str(d['room']))
    if d.get('room_type'):
        pair(summary, 'Hạng phòng', d['room_type'])
    try:
        nights = (date.fromisoformat(d['checkout']) - date.fromisoformat(d['checkin'])).days
        duration = f' ({nights} đêm)'
    except (ValueError, TypeError):
        duration = ''
    pair(summary, 'Thời gian lưu trú', display_date(d['checkin']) + ' – ' + display_date(d['checkout']) + duration)
    line(summary)
    data = ledger(view, d['id']) if d.get('id') is not None else None
    pair(summary, 'Tiền phòng theo đơn', d.get('room_total') or (data or {}).get('room_total') or 'Chưa có thông tin')
    pair(summary, 'Đã thu ròng trên đơn', (data or {}).get('paid') if (data or {}).get('paid') is not None else 'Chưa xác định')
    if d.get('online_payment'):
        pair(summary, 'Trạng thái thanh toán', PAYMENT.get(d.get('online_payment_state'), d.get('online_payment_state') or 'Chưa xác định'))

    # The finance policy is configurable. Customer has no refund-quote API.
    warn_bg, warn_edge, warn_ink = '#fff8e8', '#e2c68d', '#805516'
    warning = frame(p, warn_bg, highlightbackground=warn_edge, highlightthickness=1, padx=14, pady=12)
    warning.pack(fill='x', pady=(0, 10))
    text(warning, '⚠  Lưu ý về chính sách hủy phòng', 11, warn_ink, warn_bg, 'bold').pack(anchor='w')
    description = text(warning,
        'Việc hủy có thể phát sinh phí hoặc làm giảm số tiền được hoàn. Mức hoàn phụ thuộc thời điểm hủy, chính sách hiện hành và khoản tiền thực nhận. Vui lòng xác nhận với lễ tân trước khi quyết định.',
        10, warn_ink, warn_bg, justify='left', wraplength=480)
    description.pack(fill='x', anchor='w', pady=(6, 0))
    description.bind('<Configure>', lambda e: description.configure(wraplength=max(100, e.width-8)) if int(description.cget('wraplength')) != max(100, e.width-8) else None)

    box = card(p)
    box.pack(fill='x', pady=(0, 10))
    text(box, 'Lý do hủy phòng', 11, NAVY, WHITE, 'bold').pack(anchor='w')
    reason = tk.Text(box, height=5, width=1, wrap='word', font=(FONT, 10), fg=INK,
                     bg='#fcf9f7', highlightbackground=EDGE, highlightcolor=DEEP,
                     highlightthickness=1, bd=0, padx=9, pady=9, undo=True)
    reason.pack(fill='x', pady=(7, 10))
    acknowledged = tk.BooleanVar(master=box, value=False)
    check = tk.Checkbutton(box, variable=acknowledged, text='Tôi hiểu việc hủy có thể phát sinh phí và cần lễ tân xác nhận mức hoàn tiền.',
                           bg=WHITE, fg=INK, activebackground=WHITE, activeforeground=INK,
                           selectcolor=WHITE, highlightthickness=0, bd=0, font=(FONT,10),
                           anchor='w', justify='left', wraplength=480)
    check.pack(fill='x', anchor='w')
    check.bind('<Configure>', lambda e: check.configure(wraplength=max(100, e.width-32)) if int(check.cget('wraplength')) != max(100, e.width-32) else None)
    note(box, 'Chỉ soạn và sao chép nội dung. Chưa gửi yêu cầu, chưa hủy đơn và chưa thực hiện hoàn tiền.')
    row = frame(box)
    row.pack(fill='x', pady=(8, 0))
    action(row, 'Giữ nguyên đặt phòng', back, False).pack(side='left')

    def copy():
        why = reason.get('1.0', 'end-1c').strip()
        if not why or not acknowledged.get():
            return
        # Recheck authorization and state in case the reservation changed while editing.
        fresh = call(view, lambda: view.c.lookup(code))
        if not fresh:
            return
        if fresh.get('status') not in ('pending', 'confirmed'):
            error(view, ValueError('Trạng thái đơn đã thay đổi. Vui lòng kiểm tra lại chi tiết đặt phòng.'))
            return back()
        if any(fresh.get(k) != d.get(k) for k in ('room', 'checkin', 'checkout', 'room_total', 'online_payment_state')):
            error(view, ValueError('Thông tin đơn đã thay đổi. Vui lòng kiểm tra lại trước khi soạn yêu cầu.'))
            return cancel_request(view, code)
        message = (f'Mã đặt phòng: {code}\nLoại yêu cầu: Hủy phòng\n'
                   f"Phòng: {fresh['room']}\nNhận phòng: {fresh['checkin']}\nTrả phòng: {fresh['checkout']}\n"
                   f'Lý do: {why}\nVui lòng xác nhận điều kiện hủy, phí hủy và số tiền được hoàn (nếu có).')
        view.clipboard_clear()
        view.clipboard_append(message)
        success(view, 'Đã sao chép bản nháp yêu cầu hủy. Hãy gửi cho lễ tân qua kênh liên hệ của khách sạn. Đơn chưa bị hủy; chưa gửi vào hệ thống.')

    submit = action(row, 'Sao chép yêu cầu hủy', copy)
    submit.pack(side='right')
    def refresh(*_):
        ready = acknowledged.get() and bool(reason.get('1.0', 'end-1c').strip())
        submit.configure(state='normal' if ready else 'disabled')
    def modified(_):
        if reason.edit_modified():
            reason.edit_modified(False)
            refresh()
    check.configure(command=refresh)
    reason.bind('<<Modified>>', modified)
    refresh()
    finish(view)
