"""Customer-only service cart. Uses the existing service order / payment lifecycle."""
from decimal import Decimal
from datetime import datetime
from hotel.models.common import hotel_local_time, utc_now
from uuid import uuid4
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageDraw, ImageTk
from hotel.models.common import hotel_today
from hotel.views.customer.theme import BACKGROUND, DEEP, EDGE, FONT, INK, MUTED, NAVY, WHITE, rounded_field, solid_button
from hotel.views.components.widget_helpers import error, date_entry
from hotel.views.components.service_media import service_picture
from hotel.views.components.presentation import matches


def icon(widget, kind, color=DEEP, size=20):
    im=Image.new('RGBA',(72,72)); d=ImageDraw.Draw(im); w=4
    if kind=='bell':
        d.line([(16,48),(20,43),(20,31)],fill=color,width=w);d.arc((20,12,52,49),180,360,fill=color,width=w);d.line([(52,30),(52,43),(56,48),(16,48)],fill=color,width=w);d.arc((29,47,43,60),0,180,fill=color,width=w);d.line((36,9,36,13),fill=color,width=w)
    elif kind=='cart':
        d.line([(7,15),(17,15),(26,45),(57,45),(65,24),(20,24)],fill=color,width=w,joint='curve');d.ellipse((26,52,36,62),outline=color,width=w);d.ellipse((48,52,58,62),outline=color,width=w)
    elif kind=='search':
        d.ellipse((10,10,46,46),outline=color,width=w);d.line((42,42,61,61),fill=color,width=w)
    elif kind=='plus':
        d.line((36,15,36,57),fill=color,width=w);d.line((15,36,57,36),fill=color,width=w)
    elif kind=='check':
        d.ellipse((8,8,64,64),outline=color,width=w);d.line([(19,35),(31,47),(53,23)],fill=color,width=w,joint='curve')
    elif kind=='clock':
        d.ellipse((8,8,64,64),outline=color,width=w);d.line([(36,18),(36,36),(47,43)],fill=color,width=w)
    else:
        d.rounded_rectangle((12,12,60,60),radius=7,outline=color,width=w);d.line((20,25,52,25),fill=color,width=w);d.line((20,36,52,36),fill=color,width=w);d.line((20,47,40,47),fill=color,width=w)
    return ImageTk.PhotoImage(im.resize((size,size),Image.Resampling.LANCZOS),master=widget)


def decorate(button, kind, color=DEEP):
    button._gs_icon=icon(button,kind,color)
    button.configure(image=button._gs_icon,compound='left',padx=10)
    return button


def notice_icon(button):
    return decorate(button,'bell')


def label(p,s,size=10,fg=INK,bold=False,**kw):
    return tk.Label(p,text=s,bg=p.cget('bg'),fg=fg,font=(FONT,size,'bold' if bold else 'normal'),**kw)


def button(p,s,fn,primary=False,kind=None):
    b=solid_button(p,s,fn,light=not primary);b.configure(padx=10,pady=7)
    return decorate(b,kind,WHITE if primary else DEEP) if kind else b


def card(p,**kw):
    return tk.Frame(p,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,**kw)


def cash(n):
    return f'{Decimal(str(n)):,.0f} đ'.replace(',','.')


def cart(view):
    u=view.c.user or {}; owner=(u.get('id'),u.get('username'),u.get('email'),u.get('role'))
    if getattr(view,'_gs_cart_owner',None)!=owner:
        view._gs_cart_owner=owner;view._gs_cart=[];view._gs_cart_room=None
    return view._gs_cart


def cart_total(items):
    return sum((Decimal(str(x['expected_price']))*int(x['quantity']) for x in items),Decimal(0))


def refresh_header(view):
    for name in ('_gs_cart_button','_gs_catalog_cart_button'):
        b=getattr(view,name,None)
        if b is not None and b.winfo_exists():b.configure(text=f'Giỏ dịch vụ ({len(cart(view))})')


def header_cart(view,parent):
    b=button(parent,'Giỏ dịch vụ (0)',lambda:show_cart(view),kind='cart');view._gs_cart_button=b;refresh_header(view);return b


def page(view,sub,title,subtitle):
    p=view._service_screen(sub);p.configure(padx=22,pady=12)
    label(p,'GRANDSTAY  /  DỊCH VỤ',9,DEEP,True).pack(anchor='w')
    tk.Label(p,text=title,bg=BACKGROUND,fg=NAVY,font=('Georgia',25),anchor='w').pack(fill='x',pady=(3,3))
    label(p,subtitle,10,MUTED,anchor='w',justify='left',wraplength=760).pack(fill='x',pady=(0,12))
    return p


def finish(view):
    view._footer();view._fit_page()


def valid_customer(view):
    return (view.c.user or {}).get('role')=='customer'


def catalog(view):
    p=page(view,'catalog','Dịch vụ & tiện ích','Chọn những trải nghiệm phù hợp cho kỳ lưu trú của bạn.')
    items=cart(view)
    try: records=list(view.c.service_catalog(public=True))
    except Exception as exc:error(view,exc);finish(view);return
    tools=card(p,padx=12,pady=9);tools.pack(fill='x')
    q=tk.StringVar(master=p);category=tk.StringVar(master=p,value='Tất cả');sort=tk.StringVar(master=p,value='Gợi ý')
    fields=tk.Frame(tools,bg=WHITE);fields.pack(fill='x');fields.columnconfigure(0,weight=3);fields.columnconfigure(1,weight=2);fields.columnconfigure(2,weight=2)
    for i,(title,var,opts) in enumerate([('Tìm tên dịch vụ',q,None),('Danh mục',category,['Tất cả']+sorted({str(r.get('category') or 'Khác') for r in records})),('Sắp xếp',sort,['Gợi ý','Giá thấp trước','Giá cao trước'])]):
        f=tk.Frame(fields,bg=WHITE);f.grid(row=0,column=i,sticky='ew',padx=4);label(f,title,9,MUTED,True).pack(anchor='w');rounded_field(f,var,choices=opts).pack(fill='x',pady=(3,0))
    def clear():q.set('');category.set('Tất cả');sort.set('Gợi ý')
    button(fields,'Xóa lọc',clear).grid(row=0,column=3,sticky='se',padx=4,pady=2)
    bar=tk.Frame(p,bg=BACKGROUND);bar.pack(fill='x',pady=(12,5))
    result=label(bar,'',12,NAVY,True,anchor='w');result.pack(side='left',fill='x',expand=True)
    if valid_customer(view):
        button(bar,'Dịch vụ của tôi',lambda:view.show_account('services'),kind='list').pack(side='right',padx=(8,0))
        cart_btn=button(bar,f'Giỏ dịch vụ ({len(items)})',lambda:show_cart(view),True,'cart');cart_btn.pack(side='right');view._gs_catalog_cart_button=cart_btn
    grid=tk.Frame(p,bg=BACKGROUND);grid.pack(fill='x');cards=[];cols=0
    def reflow(width):
        nonlocal cols
        n=3 if width>=890 else 2 if width>=540 else 1
        if n==cols:return
        cols=n
        for i in range(3):grid.columnconfigure(i,weight=1 if i<n else 0,uniform='svc' if i<n else '')
        for i,c in enumerate(cards):c.grid_forget();c.grid(row=i//n,column=i%n,sticky='nsew',padx=5,pady=5)
    def draw(*_):
        nonlocal cards,cols
        for w in grid.winfo_children():w.destroy()
        cards=[];cols=0
        visible=[r for r in records if (category.get()=='Tất cả' or str(r.get('category') or 'Khác')==category.get()) and matches(q.get(),[r.get('name',''),r.get('category',''),r.get('description','')])]
        if sort.get()!='Gợi ý':visible.sort(key=lambda r:Decimal(str(r['price'])),reverse=sort.get()=='Giá cao trước')
        result.configure(text=f'{len(visible)} dịch vụ phù hợp')
        for s in visible:
            box=card(grid);cards.append(box);service_picture(box,view.c,s,155).pack(fill='x');body=tk.Frame(box,bg=WHITE,padx=12,pady=10);body.pack(fill='both',expand=True)
            label(body,str(s.get('category') or 'Dịch vụ').upper(),9,DEEP,True,anchor='w',wraplength=220).pack(fill='x')
            title=label(body,s['name'],14,NAVY,True,anchor='w',justify='left',wraplength=220);title.pack(fill='x',pady=(4,2))
            desc=str(s.get('description') or '');desc=desc[:105]+('…' if len(desc)>105 else '')
            label(body,desc,10,MUTED,anchor='nw',justify='left',wraplength=220,height=3).pack(fill='x')
            label(body,'◷  Cần đặt lịch' if s.get('requires_schedule') else '✓  Không cần đặt lịch',9,MUTED,anchor='w').pack(fill='x',pady=3)
            tk.Frame(body,bg=EDGE,height=1).pack(fill='x',pady=7)
            label(body,cash(s['price'])+' / '+str(s.get('unit') or 'lượt'),12,DEEP,True,anchor='w').pack(fill='x')
            actions=tk.Frame(body,bg=WHITE);actions.pack(fill='x',pady=(8,0))
            button(actions,'Chi tiết',lambda sid=s['id']:view.show_service_detail(sid)).pack(side='left',fill='x',expand=True,padx=(0,4))
            button(actions,'Thêm giỏ',lambda sid=s['id']:add_item(view,sid),True,'plus').pack(side='right',fill='x',expand=True)
        if not visible:label(grid,'Không có dịch vụ phù hợp.',11,MUTED,pady=20).grid(row=0,column=0)
        reflow(max(grid.winfo_width(),p.winfo_width()-44));view._fit_page()
    tokens=[(v,v.trace_add('write',draw)) for v in (q,category,sort)]
    def cleanup(e):
        if e.widget is grid:
            for v,t in tokens:v.trace_remove('write',t)
    grid.bind('<Destroy>',cleanup,add='+');grid.bind('<Configure>',lambda e:reflow(e.width));draw();finish(view)


def add_item(view,service_id,quantity=1):
    if not valid_customer(view):
        messagebox.showinfo('Giỏ dịch vụ','Đăng nhập để đăng ký dịch vụ lưu trú.',parent=view);view.app.show_login();return
    try:
        s=next(r for r in view.c.service_catalog(public=True) if r['id']==service_id)
    except StopIteration:error(view,ValueError('Dịch vụ không còn hoạt động.'));return
    except Exception as exc:error(view,exc);return
    items=cart(view)
    if len(items)>=50:error(view,ValueError('Giỏ tối đa 50 dòng.'));return
    owner=view.winfo_toplevel()
    win=tk.Toplevel(owner);win.withdraw();win.title('Thêm vào giỏ dịch vụ');win.transient(owner);win.configure(bg=BACKGROUND)
    shell=tk.Frame(win,bg=BACKGROUND,padx=18,pady=14);shell.pack(fill='both',expand=True)
    label(shell,'THÊM DỊCH VỤ',9,DEEP,True).pack(anchor='w')
    label(shell,'Tùy chỉnh dịch vụ của bạn',17,NAVY,True).pack(anchor='w',pady=(3,10))
    p=card(shell,padx=12,pady=12);p.pack(fill='both',expand=True)
    p.columnconfigure(0,weight=2);p.columnconfigure(1,weight=3)
    left=tk.Frame(p,bg=WHITE);left.grid(row=0,column=0,sticky='new',padx=(0,14))
    right=tk.Frame(p,bg=WHITE);right.grid(row=0,column=1,sticky='new')
    service_picture(left,view.c,s,175).pack(fill='x')
    label(left,str(s.get('category') or 'Dịch vụ').upper(),9,DEEP,True,wraplength=200,justify='left').pack(anchor='w',pady=(10,3))
    label(left,s['name'],15,NAVY,True,wraplength=210,justify='left').pack(anchor='w')
    label(left,cash(s['price'])+' / '+str(s.get('unit') or 'lượt'),12,DEEP,True,wraplength=210,justify='left').pack(anchor='w',pady=7)
    desc=str(s.get('description') or '')
    if desc:label(left,desc[:160]+('…' if len(desc)>160 else ''),10,MUTED,wraplength=210,justify='left').pack(anchor='w')
    qty=tk.StringVar(master=win,value=str(quantity));day=tk.StringVar(master=win,value=str(hotel_today()));hour=tk.StringVar(master=win)
    label(right,'Số lượng',10,NAVY,True).pack(anchor='w')
    qrow=tk.Frame(right,bg=WHITE);qrow.pack(anchor='w',pady=(5,9))
    def step(delta):
        try:n=int(qty.get())
        except ValueError:n=1
        qty.set(str(max(1,min(1000,n+delta))))
    button(qrow,'−',lambda:step(-1)).pack(side='left')
    tk.Entry(qrow,textvariable=qty,width=5,justify='center',font=(FONT,12,'bold'),relief='solid',bd=1).pack(side='left',ipady=5,padx=5)
    button(qrow,'+',lambda:step(1)).pack(side='left')
    if s.get('requires_schedule'):
        label(right,'Ngày sử dụng',10,NAVY,True).pack(anchor='w');date_entry(right,day,min_date=hotel_today).pack(fill='x',pady=(3,7))
        label(right,'Giờ mong muốn (HH:MM)',10,NAVY,True).pack(anchor='w');rounded_field(right,hour).pack(fill='x',pady=(3,7))
    label(right,'Ghi chú (không bắt buộc)',10,NAVY,True).pack(anchor='w',pady=(3,4))
    memo=tk.Text(right,height=3,width=20,font=(FONT,10),wrap='word',bg='#fcf9f7',relief='solid',bd=1);memo.pack(fill='x')
    foot=card(shell,padx=12,pady=9);foot.pack(fill='x',pady=(10,0))
    total=tk.StringVar(master=win);leftfoot=tk.Frame(foot,bg=WHITE);leftfoot.pack(side='left')
    label(leftfoot,'Tạm tính',9,MUTED).pack(anchor='w');tk.Label(leftfoot,textvariable=total,bg=WHITE,fg=DEEP,font=(FONT,16,'bold')).pack(anchor='w')
    def recalc(*_):
        try:total.set(cash(Decimal(str(s['price']))*int(qty.get())) if 1<=int(qty.get())<=1000 else '—')
        except Exception:total.set('—')
    qty.trace_add('write',recalc);recalc()
    def save():
        try:
            n=int(qty.get());notes=memo.get('1.0','end-1c').strip()
            if not 1<=n<=1000 or len(notes)>500:raise ValueError('Số lượng 1–1000, ghi chú tối đa 500 ký tự.')
            when=''
            if s.get('requires_schedule'):
                dt=datetime.fromisoformat(day.get()+'T'+hour.get().strip())
                if dt<=hotel_local_time(utc_now()).replace(tzinfo=None):raise ValueError('Lịch hẹn phải ở tương lai.')
                when=dt.strftime('%Y-%m-%d %H:%M')
            items.append(dict(service_id=s['id'],name=s['name'],unit=s.get('unit','lượt'),quantity=n,expected_price=str(s['price']),scheduled_at=when,notes=notes,request_token=uuid4().hex))
            refresh_header(view);win.destroy()
            if getattr(view,'_service_subpage',None)!='catalog':show_cart(view)
        except Exception as exc:error(win,exc)
    button(foot,'Thêm vào giỏ',save,True,'cart').pack(side='right');button(foot,'Hủy',win.destroy).pack(side='right',padx=8)
    win.bind('<Escape>',lambda _:win.destroy());win.update_idletasks()
    w=min(max(650,win.winfo_reqwidth()),win.winfo_screenwidth()-50);h=min(win.winfo_reqheight(),win.winfo_screenheight()-90)
    x=max(0,min(owner.winfo_rootx()+(owner.winfo_width()-w)//2,win.winfo_screenwidth()-w));y=max(0,min(owner.winfo_rooty()+(owner.winfo_height()-h)//2,win.winfo_screenheight()-h-40))
    win.geometry(f'{w}x{h}+{x}+{y}');win.deiconify();win.grab_set();win.focus_set()


def show_cart(view):
    if not valid_customer(view):view.app.show_login();return
    items=cart(view);refresh_header(view)
    p=page(view,'cart','Giỏ dịch vụ','Chọn phòng sử dụng và kiểm tra các dịch vụ trước khi gửi yêu cầu.')
    button(p,'‹ Tiếp tục chọn dịch vụ',view.show_services).pack(anchor='w',pady=(0,8))
    if not items:
        empty=card(p,padx=20,pady=30);empty.pack(fill='x');label(empty,'Giỏ dịch vụ đang trống',16,NAVY,True).pack();button(empty,'Khám phá dịch vụ',view.show_services,True,'cart').pack(pady=10);finish(view);return
    try:stays=[r for r in view.c.customer_history() if r['status']=='checked_in']
    except Exception as exc:error(view,exc);stays=[]
    options={f"{r['code']} · Phòng {room.strip()}":(r,room.strip()) for r in stays for room in str(r['room']).split(',') if room.strip()}
    try:media={r['id']:r for r in view.c.service_catalog(public=True)}
    except Exception:media={}
    layout=tk.Frame(p,bg=BACKGROUND);layout.pack(fill='x')
    main=tk.Frame(layout,bg=BACKGROUND);side=tk.Frame(layout,bg=BACKGROUND)
    layout.columnconfigure(0,weight=3);layout.columnconfigure(1,weight=2)
    # Keep the summary next to items on wide windows; stack on narrow screens.
    mode=[None]
    def arrange(width):
        wide=width>=880
        if mode[0]==wide:return
        mode[0]=wide;main.grid_forget();side.grid_forget()
        layout.columnconfigure(1,weight=2 if wide else 0)
        main.grid(row=0,column=0,sticky='new',padx=(0,12) if wide else 0)
        side.grid(row=0 if wide else 1,column=1 if wide else 0,sticky='new',pady=0 if wide else (10,0))
    layout.bind('<Configure>',lambda e:arrange(e.width));arrange(max(p.winfo_width(),view.winfo_width()-44))
    info=card(main,padx=14,pady=12);info.pack(fill='x',pady=(0,10))
    label(info,'Phòng sử dụng dịch vụ',13,NAVY,True).pack(anchor='w')
    u=view.c.user or {};label(info,'Khách hàng: '+str(u.get('name') or 'Khách hàng'),10,MUTED).pack(anchor='w',pady=4)
    chosen=tk.StringVar(master=p,value=getattr(view,'_gs_cart_room',None) if getattr(view,'_gs_cart_room',None) in options else next(iter(options),''))
    if options:
        view._gs_cart_room=chosen.get();rounded_field(info,chosen,choices=list(options)).pack(fill='x');chosen.trace_add('write',lambda *_:setattr(view,'_gs_cart_room',chosen.get()))
    else:
        label(info,'Bạn cần nhận phòng trước khi gửi yêu cầu.',10,DEEP,True,wraplength=300,justify='left').pack(anchor='w');button(info,'Đặt phòng của tôi',view.show_lookup).pack(anchor='w',pady=5)
    label(main,f'Dịch vụ đã chọn ({len(items)})',15,NAVY,True).pack(anchor='w',pady=(4,5))
    total=tk.StringVar(master=p)
    def update():total.set(cash(cart_total(items)))
    def adjust(item,delta):
        n=item['quantity']+delta
        if 1<=n<=1000:item['quantity']=n;show_cart(view)
    def remove(item):
        if messagebox.askyesno('Gỡ dịch vụ','Gỡ dịch vụ này khỏi giỏ?',parent=view):items.remove(item);show_cart(view)
    for item in list(items):
        box=card(main,padx=10,pady=10);box.pack(fill='x',pady=(0,8))
        r=tk.Frame(box,bg=WHITE);r.pack(fill='x');photo=tk.Frame(r,bg=WHITE,width=126,height=106);photo.pack(side='left',anchor='n',padx=(0,12));photo.pack_propagate(False)
        service_picture(photo,view.c,media.get(item['service_id'],{}),106).pack(fill='both',expand=True)
        left=tk.Frame(r,bg=WHITE);left.pack(side='left',fill='x',expand=True)
        label(left,str(media.get(item['service_id'],{}).get('category') or 'Dịch vụ'),9,DEEP,True,anchor='w').pack(fill='x')
        title=label(left,item['name'],13,NAVY,True,anchor='w',wraplength=230,justify='left');title.pack(fill='x',pady=(3,4));title.bind('<Configure>',lambda e,w=title:w.configure(wraplength=max(80,e.width-5)))
        label(left,cash(item['expected_price'])+' / '+item['unit'],10,MUTED,anchor='w').pack(fill='x')
        if item['scheduled_at']:label(left,'◷ '+item['scheduled_at'],10,MUTED,anchor='w',wraplength=220).pack(fill='x',pady=3)
        if item['notes']:label(left,item['notes'],9,MUTED,anchor='w',wraplength=220,justify='left').pack(fill='x')
        tk.Frame(box,bg=EDGE,height=1).pack(fill='x',pady=9)
        controls=tk.Frame(box,bg=WHITE);controls.pack(fill='x')
        button(controls,'−',lambda x=item:adjust(x,-1)).pack(side='left');label(controls,str(item['quantity']),11,NAVY,True,padx=8).pack(side='left');button(controls,'+',lambda x=item:adjust(x,1)).pack(side='left')
        button(controls,'Gỡ',lambda x=item:remove(x)).pack(side='left',padx=5)
        label(controls,cash(Decimal(item['expected_price'])*item['quantity']),12,DEEP,True).pack(side='right')
    bottom=card(side,padx=14,pady=14);bottom.pack(fill='x')
    label(bottom,'Tóm tắt yêu cầu',16,NAVY,True).pack(anchor='w')
    label(bottom,'Kiểm tra giỏ trước khi gửi lễ tân.',10,MUTED,wraplength=250,justify='left').pack(anchor='w',pady=5)
    tk.Frame(bottom,bg=EDGE,height=1).pack(fill='x',pady=8)
    label(bottom,f'{len(items)} dòng dịch vụ · {sum(x["quantity"] for x in items)} lượt/suất',10,MUTED,wraplength=260,justify='left').pack(anchor='w')
    label(bottom,'Tổng tạm tính',10,MUTED).pack(anchor='w',pady=(10,2))
    tk.Label(bottom,textvariable=total,bg=WHITE,fg=DEEP,font=(FONT,22,'bold')).pack(anchor='w',pady=(0,10));update()
    label(bottom,'Chưa thu tiền. Sau khi lễ tân xác nhận, thanh toán từng yêu cầu qua VNPay.',10,MUTED,wraplength=250,justify='left').pack(anchor='w')
    busy=False
    def submit():
        nonlocal busy
        if busy:return
        try:
            if chosen.get() not in options:raise ValueError('Hãy chọn phòng đang lưu trú.')
            booking,room=options[chosen.get()]
            if not messagebox.askyesno('Gửi yêu cầu',f"Gửi {len(items)} dòng dịch vụ cho {booking['code']} · Phòng {room}?\nTạm tính: {cash(cart_total(items))}",parent=view):return
            busy=True;send.configure(state='disabled')
            ids=view.c.request_services_online(booking['id'],room,[dict(x) for x in items]);items.clear();refresh_header(view)
        except Exception as exc:
            busy=False;send.configure(state='normal' if options else 'disabled');error(view,exc);return
        success_page(view,booking,room,ids)
    send=button(bottom,'Gửi tất cả yêu cầu',submit,True,'check');send.pack(fill='x',pady=(12,0));send.configure(state='normal' if options else 'disabled');finish(view)


def success_page(view,booking,room,ids):
    p=page(view,'cart_success','Đã gửi yêu cầu','Lễ tân sẽ kiểm tra khả dụng và xác nhận dịch vụ.');box=card(p,padx=18,pady=20);box.pack(fill='x');mark=label(box,'  Đã gửi '+str(len(ids))+' yêu cầu',16,'#176542',True);mark._icon=icon(mark,'check','#176542',26);mark.configure(image=mark._icon,compound='left');mark.pack(anchor='w');label(box,f"{booking['code']} · Phòng {room}",11,MUTED).pack(anchor='w',pady=7);label(box,'Mã yêu cầu: '+', '.join('DV-'+str(x) for x in ids),10,NAVY,wraplength=600,justify='left').pack(anchor='w');button(box,'Dịch vụ của tôi',lambda:view.show_account('services'),True,'list').pack(anchor='w',pady=10);button(box,'Tiếp tục khám phá',view.show_services).pack(anchor='w');finish(view)
