"""Customer stay history, profile, password and notifications; existing controller only."""
from datetime import date, datetime, timedelta
import tkinter as tk
from tkinter import ttk
from hotel.models.common import hotel_today, hotel_local_time
from hotel.views.customer import account_ui as a
from hotel.views.customer.theme import BACKGROUND, DEEP, EDGE, FONT, INK, MUTED, NAVY, WHITE, GOLD_LIGHT, text
from hotel.views.components.widget_helpers import error, success, booking_date_entry

PERIODS=('Tất cả thời gian','30 ngày gần đây','90 ngày gần đây')

def _actual(value):
    try:
        return hotel_local_time(datetime.fromisoformat(str(value))) if value else None
    except (ValueError,TypeError):return None

def _field(p,label,value):
    text(p,label,10,MUTED,p.cget('bg')).pack(anchor='w',pady=(0,4))
    w=tk.Entry(p,font=(FONT,11),fg=INK,readonlybackground=BACKGROUND,relief='flat',highlightbackground=EDGE,highlightthickness=1)
    w.insert(0,str(value if value is not None and value!='' else 'Chưa có dữ liệu'))
    w.configure(state='readonly');w.pack(fill='x',ipady=8)

def _filter(p, specs):
    box=a.card(p);box.pack(fill='x',pady=(8,10));values={}
    for i,(key,label,opts,initial) in enumerate(specs):
        box.columnconfigure(i,weight=2 if opts is None else 1)
        cell=a.frame(box);cell.grid(row=0,column=i,sticky='ew',padx=3)
        text(cell,label,9,MUTED,WHITE).pack(anchor='w',pady=(0,4))
        v=tk.StringVar(master=cell,value=initial);values[key]=v
        w=ttk.Entry(cell,textvariable=v,width=14) if opts is None else ttk.Combobox(cell,textvariable=v,values=opts,state='readonly',width=14)
        w.pack(fill='x',ipady=4)
    return values

def stays(view,p):
    rows=a.call(view,view.c.customer_history)
    if rows is None:return
    profile=a.call(view,view.c.own_customer_profile,{}) or {}
    history={r['id']:r for r in profile.get('history',[])}
    completed=[]
    for r in rows:
        if r.get('status')!='checked_out':continue
        d=a.call(view,lambda r=r:view.c.lookup(r['code']),{}) or {}
        h=history.get(r['id'],{})
        completed.append((r,d,_actual(h.get('checked_in_at')),_actual(h.get('checked_out_at'))))
    types=sorted({d['room_type'] for _,d,_,_ in completed if d.get('room_type') and '\n' not in d['room_type']})
    saved=getattr(view,'_stay_filters',{});all_types='Tất cả loại phòng'
    v=_filter(p,[('query','Tìm mã đặt phòng / phòng',None,saved.get('query','')),('period','Thời gian',PERIODS,saved.get('period',PERIODS[0])),('type','Loại phòng',[all_types,*types],saved.get('type',all_types) if saved.get('type') in types else all_types)])
    result=a.frame(p,BACKGROUND);result.pack(fill='x');photos=a.covers(view);index=[0]
    def draw(*_):
        for w in result.winfo_children():w.destroy()
        q=v['query'].get().strip().casefold();period=v['period'].get();typ=v['type'].get();today=hotel_today()
        selected=[]
        for r,d,ci,co in completed:
            if q and q not in (str(r.get('code'))+' '+str(r.get('room'))).casefold():continue
            if typ!=all_types and d.get('room_type')!=typ:continue
            if period!=PERIODS[0]:
                # Do not treat scheduled checkout as actual if timestamp is missing.
                if not co or not today-timedelta(days=30 if period==PERIODS[1] else 90)<=co.date()<=today:continue
            selected.append((r,d,ci,co))
        selected.sort(key=lambda x: x[3].isoformat() if x[3] else str(x[0].get('checkout','')),reverse=True)
        pages=max(1,(len(selected)+5)//6);index[0]=max(0,min(index[0],pages-1))
        if not selected:a.note(result,'Chưa có kỳ lưu trú hoàn thành phù hợp.')
        for r,d,ci,co in selected[index[0]*6:index[0]*6+6]:
            box=a.card(result);box.pack(fill='x',pady=6);a.photo(view,box,d,photos,140,170)
            info=a.frame(box);info.pack(side='left',fill='both',expand=True)
            top=a.frame(info);top.pack(fill='x');text(top,r['code'],10,DEEP,WHITE,'bold').pack(side='left');a.status(top,'checked_out').pack(side='right')
            a.heading(info,(d.get('room_type') or 'Phòng nghỉ').replace('\n',' · ')+' · Phòng '+str(r['room']),15).pack(fill='x')
            if d.get('total_amount') is not None:a.pair(info,'Tổng hóa đơn lưu trú',d['total_amount'])
            a.line(info)
            a.note(info,'Nhận / trả thực tế: '+(ci.strftime('%d/%m/%Y %H:%M') if ci else 'Chưa ghi nhận')+' – '+(co.strftime('%d/%m/%Y %H:%M') if co else 'Chưa ghi nhận'))
            try:nights=(date.fromisoformat(r['checkout'])-date.fromisoformat(r['checkin'])).days;a.note(info,f'Số đêm theo đơn: {nights}')
            except (ValueError,KeyError):pass
            actions=a.frame(info);actions.pack(fill='x',pady=(5,0))
            a.action(actions,'Xem chi tiết',lambda code=r['code']:a.detail(view,code,origin='stays')).pack(side='left',padx=(0,3))
            if d.get('invoice_id'):
                from hotel.views.customer.invoice_ui import detail as invoice_detail
                a.action(actions,'Xem hóa đơn',lambda iid=d['invoice_id']:invoice_detail(view,iid)).pack(side='left',padx=3)
            a.action(actions,'Đặt lại phòng',lambda d=d:rebook(view,d),False).pack(side='right')
        bar=a.frame(result,BACKGROUND);bar.pack(fill='x',pady=5);text(bar,f'{len(selected)} lượt · Trang {index[0]+1}/{pages}',9,MUTED,BACKGROUND).pack(side='left')
        def move(delta):index[0]+=delta;draw()
        b=a.action(bar,'Sau ›',lambda:move(1));b.pack(side='right');b.configure(state='normal' if index[0]+1<pages else 'disabled')
        b=a.action(bar,'‹ Trước',lambda:move(-1));b.pack(side='right',padx=5);b.configure(state='normal' if index[0] else 'disabled')
        view._stay_filters={k:var.get() for k,var in v.items()};view.after_idle(view._fit_page)
    def reset(*_):index[0]=0;draw()
    for var in v.values():var.trace_add('write',reset)
    draw()

def rebook(view,data):
    dialog=tk.Toplevel(view);dialog.title('Chọn ngày lưu trú mới');dialog.transient(view.winfo_toplevel());dialog.configure(bg=WHITE)
    body=a.frame(dialog,padx=20,pady=16);body.pack(fill='both',expand=True)
    a.heading(body,'Đặt lại phòng',19).pack(anchor='w');a.note(body,'Giá và tình trạng phòng sẽ được kiểm tra lại theo ngày mới.')
    start=tk.StringVar(master=dialog,value=str(hotel_today()+timedelta(days=1)));end=tk.StringVar(master=dialog,value=str(hotel_today()+timedelta(days=3)));guests=tk.StringVar(master=dialog,value='2')
    for label,var in [('Ngày nhận phòng',start),('Ngày trả phòng',end)]:
        text(body,label,10,NAVY,WHITE).pack(anchor='w',pady=(8,3));booking_date_entry(body,var,start,end,24).pack(fill='x')
    text(body,'Số khách',10,NAVY,WHITE).pack(anchor='w',pady=(8,3));ttk.Combobox(body,textvariable=guests,values=tuple(range(1,31)),state='readonly').pack(fill='x')
    def search():
        try:
            ci=date.fromisoformat(start.get());co=date.fromisoformat(end.get());n=int(guests.get())
            if ci<hotel_today() or co<=ci or not 1<=n<=30:raise ValueError('Vui lòng chọn ngày và số khách hợp lệ.')
            names=[r['name'] for r in view.c.public_types()];typ=data.get('room_type')
        except Exception as exc:error(dialog,exc);return
        view.start.set(str(ci));view.end.set(str(co));view.guests.set(str(n));view.type_name.set(typ if typ in names else 'Tất cả');dialog.destroy();view.show_rooms()
    a.action(body,'Tìm phòng theo lịch mới',search,False).pack(fill='x',pady=(16,4));a.action(body,'Hủy',dialog.destroy).pack(fill='x')
    from hotel.views.components.widget_helpers import center_dialog
    center_dialog(dialog,420,0);dialog.grab_set();return dialog

def profile(view,p):
    user=a.call(view,view.c.get_current_user)
    if not user:return
    data=a.call(view,view.c.own_customer_profile)
    if data is None:return
    box=a.card(p);box.pack(fill='x',pady=10);top=a.frame(box);top.pack(fill='x')
    name=str(user.get('name') or data.get('name') or 'Khách hàng');initials=''.join(w[0].upper() for w in name.split()[-2:])
    tk.Label(top,text=initials,bg=DEEP,fg=WHITE,font=('Georgia',25),padx=16,pady=10).pack(side='left',padx=(0,13))
    info=a.frame(top);info.pack(side='left',fill='x',expand=True);a.heading(info,name,20).pack(fill='x');a.note(info,'Mã hồ sơ: '+str(data['id']) if data.get('id') is not None else 'Chưa có mã hồ sơ khách hàng')
    a.action(top,'Chỉnh sửa hồ sơ',view.edit_customer_profile,False).pack(side='right');a.line(box)
    grid=a.frame(box);grid.pack(fill='x');grid.columnconfigure(0,weight=1,uniform='profile');grid.columnconfigure(1,weight=1,uniform='profile')
    fields=[('Mã hồ sơ (chỉ đọc)',data.get('id')),('Ngày tạo tài khoản','Chưa được hệ thống lưu'),('Họ và tên',name),('Email tài khoản',user.get('email')),('Số điện thoại tài khoản',user.get('phone')),('Xác minh email','Đã xác minh' if user.get('email_verified') else 'Chưa xác minh'),('Ngày sinh',data.get('birth_date')),('Địa chỉ',data.get('address')),('Đơn vị',data.get('organization')),('Sở thích',data.get('preferences')),('Yêu cầu đặc biệt',data.get('special_requests'))]
    row=0;col=0
    for i,(label,value) in enumerate(fields):
        wide=i==2 or i==len(fields)-1
        if wide and col:row+=1;col=0
        cell=a.frame(grid);cell.grid(row=row,column=col,columnspan=2 if wide else 1,sticky='ew',padx=4,pady=7);_field(cell,label,value)
        if wide or col:row+=1;col=0
        else:col=1
    actions=a.card(p);actions.pack(fill='x',pady=5);a.heading(actions,'Quản lý tài khoản',15).pack(anchor='w')
    for i,(caption,fn) in enumerate([('Cập nhật số điện thoại',view.update_phone),('Bảo mật tài khoản',lambda:view.show_account('security')),('Áp dụng mã khuyến mãi',view.apply_customer_promotion),('Liên kết lịch sử tại quầy',view.request_old_history)]):
        a.action(actions,caption,fn).pack(anchor='w',pady=3)
    if not user.get('email_verified') and hasattr(view.app,'link_email'):
        def link():view.app.link_email();view.show_account('profile')
        a.action(actions,'Xác minh / liên kết email',link).pack(anchor='w',pady=3)
    a.note(actions,'Email đã xác minh và số điện thoại sử dụng quy trình bảo mật hiện có; không sửa trực tiếp trong biểu mẫu hồ sơ.')

def security(view,p):
    box=a.card(p);box.pack(fill='x',pady=8);a.heading(box,'Đổi mật khẩu',17).pack(anchor='w');a.line(box)
    fields=a.frame(box);fields.pack(fill='x',anchor='w');vars_={}
    for k,label in [('old','Mật khẩu hiện tại'),('new','Mật khẩu mới'),('confirm','Xác nhận mật khẩu mới')]:
        text(fields,label,10,NAVY,WHITE,'bold').pack(anchor='w',pady=(8,4));v=tk.StringVar(master=fields);vars_[k]=v
        row=a.frame(fields,WHITE,highlightbackground=EDGE,highlightthickness=1);row.pack(fill='x')
        entry=tk.Entry(row,textvariable=v,show='•',font=(FONT,11),relief='flat',bd=0,fg=INK,bg=WHITE);entry.pack(side='left',fill='x',expand=True,ipady=9,padx=8)
        def toggle(e=entry,b=None):e.configure(show='' if e.cget('show') else '•');b.configure(text='Ẩn' if not e.cget('show') else 'Hiện')
        b=tk.Button(row,text='Hiện',bg=WHITE,fg=DEEP,bd=0,cursor='hand2',padx=12);b.configure(command=lambda e=entry,b=b:toggle(e,b));b.pack(side='right')
        if k=='new':
            meter=ttk.Progressbar(fields,maximum=4,mode='determinate');meter.pack(fill='x',pady=(8,2));hint=text(fields,'Chưa nhập mật khẩu',9,MUTED,WHITE,wraplength=550,justify='left');hint.pack(anchor='w')
    feedback=text(fields,'',10,MUTED,WHITE,wraplength=550,justify='left');feedback.pack(anchor='w',pady=5)
    def refresh(*_):
        val=vars_['new'].get();old=vars_['old'].get();conf=vars_['confirm'].get();valid=8<=len(val)<=1024
        checks=[valid,any(c.isupper() for c in val),any(c.islower() for c in val),any(c.isdigit() for c in val)]
        meter.configure(value=sum(checks) if val else 0)
        hint.configure(text='  ·  '.join(('✓ ' if ok else '○ ')+label for ok,label in zip(checks,['8–1024 ký tự (bắt buộc)','Chữ hoa','Chữ thường','Chữ số']))+'\nChữ hoa, chữ thường và chữ số là khuyến nghị.')
        feedback.configure(text='Mật khẩu xác nhận không khớp.' if conf and conf!=val else 'Mật khẩu mới phải khác mật khẩu hiện tại.' if val and val==old else '')
        submit.configure(state='normal' if old and valid and val==conf and old!=val else 'disabled')
    def save():
        submit.configure(state='disabled')
        try:view.c.change_password(vars_['old'].get(),vars_['new'].get(),vars_['confirm'].get())
        except Exception as exc:error(view,exc);refresh();return
        for var in vars_.values():var.set('')
        success(view,'Đã cập nhật mật khẩu.');view.show_account('security')
    submit=a.action(fields,'Cập nhật mật khẩu',save,False);submit.pack(anchor='w',pady=8)
    for v in vars_.values():v.trace_add('write',refresh)
    refresh();logout=a.card(p);logout.pack(fill='x',pady=8);a.heading(logout,'Đăng xuất tài khoản',16).pack(anchor='w');a.note(logout,'Kết thúc phiên làm việc hiện tại một cách an toàn.');a.action(logout,'Đăng xuất ngay',view._confirm_logout).pack(anchor='e')

def notifications(view,p):
    rows=a.call(view,view.c.notifications)
    if rows is None:return
    if hasattr(view,'_refresh_notice_badge'):view._refresh_notice_badge(rows)
    choice=tk.StringVar(master=p,value=getattr(view,'_notice_filter','all'));tabs=a.frame(p,BACKGROUND);tabs.pack(fill='x',pady=8)
    unread=sum(not r['read'] for r in rows)
    def mark_all():
        try:
            for r in rows:
                if not r['read']:view.c.mark_notification(r['id'])
        except Exception as exc:error(view,exc)
        view.show_account('notices')
    all_btn=a.action(tabs,'Đánh dấu tất cả đã đọc',mark_all);all_btn.pack(side='right');all_btn.configure(state='normal' if unread else 'disabled')
    for k,label in [('all',f'Tất cả ({len(rows)})'),('unread',f'Chưa đọc ({unread})'),('read',f'Đã đọc ({len(rows)-unread})')]:
        tk.Radiobutton(tabs,text=label,variable=choice,value=k,indicatoron=False,bg=WHITE,fg=NAVY,selectcolor=GOLD_LIGHT,activebackground=BACKGROUND,bd=0,padx=10,pady=7,command=lambda:draw(),font=(FONT,10)).pack(side='left',padx=(0,4))
    if len(rows)==200:a.note(p,'Đang hiển thị tối đa 200 thông báo gần nhất. Đánh dấu tất cả áp dụng cho danh sách này.')
    result=a.frame(p,BACKGROUND);result.pack(fill='x')
    def mark(r):
        try:view.c.mark_notification(r['id'])
        except Exception as exc:error(view,exc);return
        view.show_account('notices')
    def draw():
        view._notice_filter=choice.get()
        for w in result.winfo_children():w.destroy()
        visible=[r for r in rows if choice.get()=='all' or (choice.get()=='read')==bool(r['read'])]
        if not visible:a.note(result,'Không có thông báo phù hợp.')
        for r in visible:
            box=a.card(result);box.pack(fill='x',pady=5)
            if not r['read']:box.configure(highlightbackground=DEEP)
            icon=tk.Label(box,text='●' if not r['read'] else '✓',bg=GOLD_LIGHT if not r['read'] else BACKGROUND,fg=DEEP,font=(FONT,16),width=2,pady=5);icon.pack(side='left',anchor='n',padx=(0,10))
            info=a.frame(box);info.pack(side='left',fill='both',expand=True);text(info,r['title'],11,NAVY,WHITE,'bold',wraplength=410,justify='left').pack(anchor='w');text(info,'Đã đọc' if r['read'] else 'Chưa đọc',9,MUTED if r['read'] else DEEP,WHITE).pack(anchor='w');body=str(r.get('body') or '');text(info,body if len(body)<=220 else body[:217]+'…',10,MUTED,WHITE,wraplength=410,justify='left').pack(anchor='w',pady=4);text(info,r.get('date',''),9,MUTED,WHITE).pack(anchor='w')
            actions=a.frame(box);actions.pack(side='right',padx=(6,0));a.action(actions,'Xem chi tiết',lambda r=r:notice_detail(view,r['id']),False).pack(fill='x',pady=2)
            if not r['read']:a.action(actions,'Đánh dấu đã đọc',lambda r=r:mark(r)).pack(fill='x',pady=2)
        view.after_idle(view._fit_page)
    draw()

def notice_detail(view,notice_id):
    rows=a.call(view,view.c.notifications)
    if rows is None:return
    r=next((r for r in rows if r['id']==notice_id),None)
    if r is None:return view.show_account('notices')
    if not r['read']:
        try:view.c.mark_notification(notice_id);r=dict(r,read=True)
        except Exception as exc:error(view,exc);return
    p=a.workspace(view,'notices','Chi tiết thông báo',subpage='notice_detail')
    if p is None:return
    a.action(p,'‹ Quay lại thông báo',lambda:view.show_account('notices')).pack(anchor='w',pady=5)
    box=a.card(p);box.pack(fill='x',pady=6);a.heading(box,r['title'],17).pack(fill='x');a.note(box,r.get('date',''));a.line(box);a.note(box,r.get('body',''));a.pair(box,'Trạng thái','Đã đọc' if r['read'] else 'Chưa đọc')
    # A code may reference a booking or something else. Only link a matching owned booking.
    code=r.get('code');history=a.call(view,view.c.customer_history,[]) if code else []
    if code and any(x['code']==code for x in history or []):a.action(box,'Xem đặt phòng liên quan',lambda:view.show_lookup(code),False).pack(anchor='w',pady=8)
    if hasattr(view,'_refresh_notice_badge'):view._refresh_notice_badge()
    a.finish(view)
