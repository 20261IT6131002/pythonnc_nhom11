"""GrandStay customer experience: native Tkinter, OTA-inspired layout.
All booking, pricing, payment and account actions use existing controllers.
"""
from pathlib import Path
from datetime import date
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageOps, ImageTk
from hotel.views.components.widget_helpers import booking_date_entry, refresh_booking_dates, error, pretty, success
from hotel.views.customer import navigation as nav

ROOT=Path(__file__).resolve().parents[3]
BG='#fbf7f4'; WHITE='#ffffff'; INK='#38272a'; MUTED='#705e61'; EDGE='#e7dcd8'; BLUE='#841e32'; DARK='#54131f'; ORANGE='#962e3d'; GREEN='#087b52'; RED='#d83932'; FONT='Segoe UI'

def label(p,s='',size=11,color=INK,bg=WHITE,bold=False,**kw):
    return tk.Label(p,text=str(s),fg=color,bg=bg,font=(FONT,size,'bold' if bold else 'normal'),**kw)
def btn(p,s,fn,kind='primary',**kw):
    b,f={'primary':(BLUE,WHITE),'book':(ORANGE,WHITE),'light':('#f7eae4',DARK),'plain':(WHITE,BLUE),'dark':(DARK,WHITE)}[kind]
    return ctk.CTkButton(p, text=s, command=fn, fg_color=b, text_color=f, hover_color='#6b192a' if f==WHITE else '#f1dfd6', font=(FONT,14,'bold'), width=38, height=36, corner_radius=8, **kw)
def frame(p,bg=WHITE,**kw):return tk.Frame(p,bg=bg,**kw)
def card(p,**kw):return frame(p,highlightbackground=EDGE,highlightthickness=1,**kw)
def rule(p):frame(p,EDGE,height=1).pack(fill='x',pady=12)
def section(view,bg=BG):
    outer=frame(view.content,bg);outer.pack(fill='x');inner=frame(outer,bg,padx=36,pady=18);inner.pack(fill='x');return inner

def title(p,s,desc='',bg=BG):
    label(p,s,23,INK,bg,True).pack(anchor='w')
    if desc:label(p,desc,10,MUTED,bg,wraplength=820,justify='left').pack(anchor='w',pady=(5,12))
def picture(p,path,height=170,width=240,caption='Chưa có ảnh phòng',darken=False):
    c=tk.Canvas(p,bg='#e5edf4',height=height,width=width,highlightthickness=0,bd=0)
    try:
        if not path:raise OSError()
        path=Path(str(path).replace('\\','/'));path=path if path.is_absolute() else ROOT/path
        with Image.open(path) as src: im=ImageOps.exif_transpose(src).convert('RGB')
        if darken: im=Image.blend(im,Image.new('RGB',im.size,'#371018'),.28)
    except (OSError,ValueError):
        im=None
        if path and caption=='Chưa có ảnh phòng':caption='Ảnh chưa có trên máy này'
    def fit(e):
        c.delete('all')
        if im is not None:
            c.photo=ImageTk.PhotoImage(ImageOps.fit(im,(max(1,e.width),max(1,e.height)),Image.Resampling.LANCZOS),master=c);c.create_image(0,0,image=c.photo,anchor='nw')
        else:
            c.create_rectangle(0,0,e.width,e.height,fill=DARK if darken else '#e5edf4',outline='')
            if not darken:c.create_text(e.width/2,e.height/2,text=caption,fill=MUTED,font=(FONT,10),width=max(10,e.width-20))
        if darken:
            c.create_text(34,25,text='GRANDSTAY  /  HOTEL & RESORT',fill='#f5ddbe',font=(FONT,10,'bold'),anchor='nw')
            c.create_text(32,54,text='Kỳ nghỉ tuyệt vời bắt đầu từ đây',fill=WHITE,font=('Georgia',29,'bold'),anchor='nw',width=max(100,e.width-64))
            c.create_text(34,118,text='Tìm phòng phù hợp, xem giá rõ ràng và đặt phòng trực tuyến.',fill=WHITE,font=(FONT,12),anchor='nw',width=max(100,e.width-64))
    c.bind('<Configure>',fit);return c

def header(view):
    style=ttk.Style(view)
    style.configure('Travel.TCombobox',fieldbackground=WHITE,background=WHITE,foreground=INK,arrowcolor=BLUE,bordercolor=EDGE,lightcolor=WHITE,darkcolor=WHITE,padding=6)
    style.map('Travel.TCombobox',fieldbackground=[('readonly',WHITE)],selectbackground=[('readonly',WHITE)],selectforeground=[('readonly',INK)])
    style.configure('Travel.TEntry',fieldbackground=WHITE,foreground=INK,bordercolor=EDGE,lightcolor=WHITE,darkcolor=WHITE,padding=6)
    style.configure('Travel.TCheckbutton',background=WHITE,foreground=MUTED,font=(FONT,10),padding=3)
    h=frame(view);h.pack(fill='x');h.configure(highlightbackground=EDGE,highlightthickness=1)
    logo=frame(h);logo.pack(side='left',padx=(24,18),pady=13)
    label(logo,'GrandStay',23,BLUE,WHITE,True).pack(anchor='w');label(logo,'HOTEL & RESORT',8,MUTED,WHITE,True).pack(anchor='w')
    navbox=frame(h);navbox.pack(side='left',fill='y');view.nav_buttons={}
    btn(navbox,'‹',lambda:nav.go_back(view),'plain').pack(side='left',pady=12,padx=1)
    for key,txt,fn in [('home','Trang chủ',view.show_home),('rooms','Phòng nghỉ',lambda:(view.type_name.set('Tất cả'),view.show_rooms())),('services','Tiện ích',view.show_services),('lookup','Đặt phòng của tôi',view.show_lookup)]:
        b=btn(navbox,txt,fn,'plain');b.pack(side='left',pady=12,padx=1);view.nav_buttons[key]=b
    user=view.c.user
    if user and user['role']=='customer':
        btn(h,'Đăng xuất',view.app.show_guest,'light').pack(side='right',padx=(4,16),pady=12)
        btn(h,'Tài khoản',view.show_account,'plain').pack(side='right',pady=12)
        def notices():
            from hotel.views.components.notifications import open_center
            try:open_center(view,view.c)
            except Exception as exc:error(view,exc)
        btn(h,'Thông báo',notices,'plain').pack(side='right',pady=12)
    else:btn(h,'Đăng nhập / Đăng ký',view.app.show_login).pack(side='right',padx=20,pady=12)

def remember(view,page):
    if view._current_page=='rooms' and page!='rooms':
        state=nav.capture(view)
        if state.get('search'):view._travel_search_restore=state['search']
    nav.close_detail(view)
    if view._current_page and view._current_page!=page and not view._restoring_page:
        if not view._page_history or view._page_history[-1]!=view._current_page:view._page_history.append(view._current_page)
        view._page_history=view._page_history[-40:]
    view._current_page=page
    for k,b in view.nav_buttons.items():b.configure(fg_color='#f7eae4' if k==page else WHITE,text_color=DARK if k==page else MUTED)

def search(view,p,include_type=True):
    refresh_booking_dates(view.start,view.end)
    box=card(p,padx=16,pady=14);box.pack(fill='x')
    label(box,'Tìm phòng tại GrandStay',15,bold=True).pack(anchor='w',pady=(0,11))
    line=frame(box);line.pack(fill='x')
    fields=[('Ngày nhận phòng',view.start),('Ngày trả phòng',view.end),('Số khách',view.guests)]
    if include_type:
        opts=['Tất cả']+[t['name'] for t in view.c.public_types()]
        if view.type_name.get() not in opts:view.type_name.set('Tất cả')
        fields.append(('Loại phòng',view.type_name))
    for i,(s,var) in enumerate(fields):
        cell=frame(line);cell.grid(row=0,column=i,sticky='ew',padx=(0,10));line.columnconfigure(i,weight=2 if i in (0,1,3) else 1)
        label(cell,s,10,MUTED,bold=True).pack(anchor='w',pady=(0,6))
        if i<2:booking_date_entry(cell,var,view.start,view.end,12).pack(fill='x',ipady=4)
        else:ttk.Combobox(cell,style='Travel.TCombobox',textvariable=var,values=tuple(range(1,31)) if i==2 else opts,state='readonly',width=8 if i==2 else 16).pack(fill='x',ipady=5)
    btn(line,'Tìm phòng',view.show_rooms,'book').grid(row=0,column=len(fields),sticky='s')

def home(view):
    view._remember_page('home');view._clear()
    hero=picture(view.content,'assets/heritage-lobby.png',230,1,darken=True);hero.pack(fill='x')
    p=section(view);search(view,p)
    frame(p,BG,height=16).pack(fill='x');title(p,'Khám phá các hạng phòng','Chọn phòng theo nhu cầu lưu trú của bạn.')
    items=view.c.public_types();grid=frame(p,BG);grid.pack(fill='x')
    for i,item in enumerate(items):
        box=card(grid);box.grid(row=i//3,column=i%3,sticky='nsew',padx=6,pady=6);grid.columnconfigure(i%3,weight=1,uniform='types')
        picture(box,item.get('image_path'),184,1).pack(fill='x');info=frame(box,padx=14,pady=12);info.pack(fill='x')
        label(info,item['name'],16,bold=True,wraplength=250,justify='left').pack(anchor='w')
        label(info,f"Tối đa {item['capacity']} khách",10,MUTED).pack(anchor='w',pady=4)
        label(info,'Từ '+str(item['price'])+' / đêm',14,ORANGE,bold=True).pack(anchor='w',pady=(3,8))
        btn(info,'Xem phòng',lambda n=item['name']:(view.type_name.set(n),view.show_rooms()),'light').pack(fill='x')
    if not items:label(grid,'Chưa có loại phòng.',11,MUTED,BG).pack() 
    offers = view.c.promotions(public=True)
    if offers:
        area = section(view)
        title(area, 'Chương trình khuyến mãi')
        offer_grid = frame(area, BG)
        offer_grid.pack(fill='x')
        for index, offer in enumerate(offers[:3]):
            tile = card(offer_grid, padx=14, pady=12)
            tile.grid(row=0, column=index, sticky='nsew', padx=4)
            offer_grid.columnconfigure(index, weight=1, uniform='offers')
            label(tile, offer['name'], 14, DARK, bold=True, wraplength=240).pack(anchor='w')
            label(tile, f"Mã: {offer['code']} · Đến {offer['ends_on']}", 10, MUTED).pack(anchor='w')
    features(view);footer(view)

def rooms(view):
    previous=nav.capture(view) if view._current_page=='rooms' else {}
    saved=previous.get('search') or getattr(view,'_travel_search_restore',None)
    view._remember_page('rooms');view._clear();p=section(view);search(view,p)
    try:
        guests=int(view.guests.get());
        if not 1<=guests<=30:raise ValueError('Số khách phải từ 1 đến 30.')
        typ=next((x['id'] for x in view.c.public_types() if x['name']==view.type_name.get()),None)
        records=view.c.public_room_catalog(view.start.get(),view.end.get(),room_type_id=typ)
        view._search_snapshot=nav.snapshot(view)
        saved=saved if saved and tuple(saved['query'])==view._search_snapshot else {}
        chosen=set(saved.get('ids',[]));view._selected_rooms={r['id']:r for r in records if r['id'] in chosen and r.get('bookable',False)};view._room_checks={}
        view._travel_search_restore=None;view._travel_records=records
        filters=saved.get('filters',{})
        nights=(date.fromisoformat(view.end.get())-date.fromisoformat(view.start.get())).days
    except Exception as exc:error(view,exc);return
    layout=frame(p,BG);layout.pack(fill='x',pady=14);side=card(layout,padx=13,pady=14,width=222);side.pack(side='left',fill='y',padx=(0,14));main=frame(layout,BG);main.pack(side='left',fill='both',expand=True)
    label(side,'Bộ lọc',16,bold=True).pack(anchor='w');rule(side)
    # V34_ROOM_CATALOG
    label(side,'Tình trạng phòng',11,bold=True).pack(anchor='w')
    availability=tk.StringVar(value=filters.get('availability','Tất cả'))
    for option in ('Tất cả','Còn trống','Không còn trống'):
        tk.Radiobutton(side,text=option,variable=availability,value=option,bg=WHITE,activebackground=WHITE,fg=INK,highlightthickness=0,bd=0,selectcolor=WHITE,anchor='w',font=(FONT,10),command=lambda:draw()).pack(fill='x',pady=3)
    rule(side)
    label(side,'Ngân sách / đêm',11,bold=True).pack(anchor='w');budget=tk.StringVar(value=filters.get('budget','Tất cả'))
    for s in ['Tất cả','Dưới 500.000đ','500.000 – 1.000.000đ','Trên 1.000.000đ']:
        tk.Radiobutton(side,text=s,variable=budget,value=s,bg=WHITE,activebackground=WHITE,fg=INK,highlightthickness=0,bd=0,selectcolor=WHITE,anchor='w',font=(FONT,10),command=lambda:draw()).pack(fill='x',pady=4)
    rule(side);single=tk.BooleanVar(value=filters.get('single',False));tk.Checkbutton(side,text='Đủ chỗ cho cả nhóm',variable=single,bg=WHITE,activebackground=WHITE,highlightthickness=0,bd=0,selectcolor=WHITE,font=(FONT,10),command=lambda:draw()).pack(anchor='w');rule(side)
    label(side,'Tiện nghi',11,bold=True).pack(anchor='w');amenities=sorted({a for r in records for a in r.get('amenities',[])})
    checks={a:tk.BooleanVar(value=a in filters.get('amenities',[])) for a in amenities[:8]}
    for a,v in checks.items():tk.Checkbutton(side,text=a,variable=v,bg=WHITE,activebackground=WHITE,highlightthickness=0,bd=0,selectcolor=WHITE,wraplength=180,justify='left',command=lambda:draw()).pack(anchor='w',pady=2)
    def reset():
        budget.set('Tất cả');single.set(False);availability.set('Tất cả')
        for v in checks.values():v.set(False)
        draw()
    btn(side,'Xóa bộ lọc',reset,'light').pack(fill='x',pady=12)
    top=frame(main,BG);top.pack(fill='x');count=label(top,'',19,bg=BG,bold=True);count.pack(side='left')
    sort=tk.StringVar(value=filters.get('sort','Giá thấp trước'));combo=ttk.Combobox(top,style='Travel.TCombobox',textvariable=sort,values=['Giá thấp trước','Giá cao trước','Sức chứa lớn trước'],state='readonly',width=19);combo.pack(side='right')
    label(main,f'{nights} đêm  •  {guests} khách  •  Giá tính theo ngày đã chọn',10,MUTED,BG).pack(anchor='w',pady=(5,10))
    basket=card(main,padx=12,pady=9);basket.pack(fill='x',pady=(0,9));view._selection_label=tk.StringVar(value='Chưa chọn phòng');label(basket,'Chọn nhiều phòng',10,MUTED,bold=True).pack(side='left');tk.Label(basket,textvariable=view._selection_label,bg=WHITE,fg=INK,font=(FONT,10)).pack(side='left',padx=8)
    view._selection_button=btn(basket,'Tiếp tục',view._book_selected_rooms,'book');view._selection_button.pack(side='right');view._selection_button.configure(state='disabled')
    listbox=frame(main,BG);listbox.pack(fill='x')
    def draw():
        for w in listbox.winfo_children():w.destroy()
        view._room_checks={};selected_amenities={a for a,v in checks.items() if v.get()};visible=[]
        for r in records:
            if availability.get()=='Còn trống' and not r['bookable']:continue
            if availability.get()=='Không còn trống' and r['bookable']:continue
            price=r['nightly_price'];b=budget.get()
            if (b=='Dưới 500.000đ' and price>=500000) or (b=='500.000 – 1.000.000đ' and not 500000<=price<=1000000) or (b=='Trên 1.000.000đ' and price<=1000000):continue
            if single.get() and r['capacity']<guests:continue
            if not selected_amenities.issubset(set(r.get('amenities',[]))):continue
            visible.append(r)
        view._travel_filters={'budget':budget.get(),'single':single.get(),'amenities':list(selected_amenities),'sort':sort.get(),'availability':availability.get()}
        view._update_selection()
        visible.sort(key=lambda r:r['capacity'] if sort.get()=='Sức chứa lớn trước' else r['nightly_price'],reverse=sort.get()!='Giá thấp trước')
        visible.sort(key=lambda r:not r['bookable'])
        free=sum(bool(r['bookable']) for r in visible)
        count.configure(text=f'{len(visible)} phòng · {free} còn trống · {len(visible)-free} hết chỗ',font=(FONT,14,'bold'))
        for i,r in enumerate(visible):room_card(view,listbox,r,i)
        if not visible:label(listbox,'Không tìm thấy phòng phù hợp. Hãy đổi bộ lọc hoặc ngày.',12,MUTED,BG,wraplength=500).pack(pady=25)
    combo.bind('<<ComboboxSelected>>',lambda e:draw());draw();footer(view)
    canvas=getattr(view,'canvas',None)
    if canvas is not None and saved.get('scroll'):
        canvas.after_idle(lambda:canvas.yview_moveto(saved['scroll']) if canvas.winfo_exists() and view._current_page=='rooms' else None)

def room_card(view,parent,r,index):
    box=card(parent);box.pack(fill='x',pady=5)
    photo=picture(box,r.get('image_path'),186,250);photo.pack(side='left',fill='y')
    right=frame(box,padx=12,pady=13);right.pack(side='right',fill='y');middle=frame(box,padx=13,pady=13);middle.pack(side='left',fill='both',expand=True)
    label(middle,r['type'],18,INK,bold=True,wraplength=240,justify='left').pack(anchor='w')
    label(middle,f"Phòng {r['number']}  ·  {r['capacity']} khách  ·  {r.get('area_sqm','—')} m²",10,MUTED,wraplength=240,justify='left').pack(anchor='w',pady=(5,5))
    desc='  ·  '.join(r.get('amenities',[])[:3]);label(middle,desc or 'Xem thông tin phòng',10,GREEN,wraplength=230,justify='left').pack(anchor='w')
    if r.get('view_label'):label(middle,r['view_label'],10,MUTED,wraplength=230).pack(anchor='w',pady=3)
    can_book=bool(r.get('bookable',False))
    label(middle,'✓ Còn trống' if can_book else 'Đã đặt / không còn trống',10,GREEN if can_book else RED,wraplength=240,justify='left',bold=True).pack(anchor='w',pady=(6,0))
    selected=tk.BooleanVar(value=r['id'] in view._selected_rooms);view._room_checks[r['id']]=selected
    def toggle():
        if can_book and selected.get():view._selected_rooms[r['id']]=r
        else:view._selected_rooms.pop(r['id'],None)
        view._update_selection()
    label(right,'Giá trung bình / đêm',9,MUTED).pack(anchor='e');label(right,r['price'],21,ORANGE,bold=True).pack(anchor='e',pady=3)
    btn(right,'Xem phòng',lambda:details(view,r,selected,toggle),'book' if can_book else 'light').pack(fill='x',pady=(6,1))
    check=ttk.Checkbutton(right,style='Travel.TCheckbutton',text='Chọn nhiều phòng',variable=selected,command=toggle)
    check.pack(anchor='e',pady=4)
    if not can_book:check.configure(state='disabled')
    photo.bind('<Button-1>',lambda e:details(view,r,selected,toggle))

def open_result_detail(view,room_id,trail=()):
    r=next((item for item in getattr(view,'_travel_records',[]) if item['id']==room_id),None)
    if r is None:
        start,end,_,_=nav.snapshot(view)
        try:r=next((item for item in view.c.public_room_catalog(start,end) if item['id']==room_id),None)
        except Exception as exc:error(view,exc);return
    if r is None:return
    selected=view._room_checks.get(room_id)
    if selected is None:selected=tk.BooleanVar(value=room_id in view._selected_rooms)
    def toggle():
        if r.get('bookable',False) and selected.get():view._selected_rooms[room_id]=r
        else:view._selected_rooms.pop(room_id,None)
        view._update_selection()
    details(view,r,selected,toggle,trail)


def details(view,r,selected,toggle,trail=()):
    try:
        view._validate_search_snapshot();album=view.c.public_room_album(r['id']);start,end,guests,_=view._search_snapshot
        similar=[x for x in view.c.public_room_catalog(start,end) if x['bookable'] and x['id']!=r['id'] and x['type']==r['type']][:3]
    except Exception as exc:error(view,exc);return
    nav.close_detail(view)
    view._travel_active_detail=r['id'];view._travel_detail_trail=tuple(trail)
    page=frame(view,BG);page.place(relx=0,rely=0,relwidth=1,relheight=1);page.lift();view._room_detail_page=page
    def back():
        nav.close_detail(view)
        if trail:open_result_detail(view,trail[-1],trail[:-1])
    view._travel_detail_back=back
    top=frame(page,padx=24,pady=11);top.pack(fill='x');btn(top,'← Phòng trước' if trail else '← Kết quả tìm kiếm',back,'light').pack(side='left');label(top,'Chi tiết phòng',16,bold=True).pack(side='left',padx=16)
    bottom=card(page,padx=24,pady=11);bottom.pack(side='bottom',fill='x');nights=(date.fromisoformat(end)-date.fromisoformat(start)).days
    label(bottom,f"{r['price']} / đêm",19,ORANGE,bold=True).pack(side='left');label(bottom,f"{nights} đêm · {r['nightly_price']*nights:,.0f}đ",10,MUTED).pack(side='left',padx=12)
    can_book=bool(r.get('bookable',False))
    def book():
        if can_book:view.book_room(r)
    def choose():
        if can_book:selected.set(not selected.get());toggle();nav.close_detail(view)
    b=btn(bottom,'ĐẶT PHÒNG  →' if can_book else 'KHÔNG CÒN TRỐNG',book,'book' if can_book else 'light');b.pack(side='right');b.configure(state='normal' if can_book and int(guests)<=r['capacity'] else 'disabled')
    if can_book:btn(bottom,'Bỏ chọn' if selected.get() else 'Thêm vào danh sách',choose,'light').pack(side='right',padx=8)
    else:label(bottom,'Hãy chọn ngày khác',10,RED).pack(side='right',padx=10)
    canvas=tk.Canvas(page,bg=BG,highlightthickness=0);bar=ttk.Scrollbar(page,orient='vertical',command=canvas.yview);bar.pack(side='right',fill='y');canvas.pack(fill='both',expand=True);canvas.configure(yscrollcommand=bar.set);p=frame(canvas,BG,padx=30,pady=16);win=canvas.create_window(0,0,anchor='nw',window=p);p.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')));canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width))
    title(p,r['type']+' · Phòng '+r['number'],f"{r['capacity']} khách   •   Tầng {r['floor']}   •   {r.get('area_sqm','—')} m²")
    if not can_book:label(p,'Phòng không còn trống trong khoảng ngày đã chọn. Bạn vẫn có thể xem ảnh và tiện nghi.',11,RED,BG,True,wraplength=800,justify='left').pack(anchor='w',pady=(0,10))
    album=album or [(r.get('image_path'),'Ảnh phòng')];gallery=frame(p,BG);gallery.pack(fill='x');gallery.columnconfigure(0,weight=3);gallery.columnconfigure(1,weight=1)
    stage=frame(gallery);stage.grid(row=0,column=0,sticky='nsew',padx=(0,6));strip=frame(gallery,BG);strip.grid(row=0,column=1,sticky='nsew')
    caption=label(p,'',10,MUTED,BG);caption.pack(anchor='w',pady=6)
    idx=tk.IntVar(value=0)
    def show(i):
        idx.set(i)
        for w in stage.winfo_children():w.destroy()
        picture(stage,album[i][0],278,1).pack(fill='x');caption.configure(text=f"Ảnh {i+1}/{len(album)}  ·  {album[i][1] or 'Ảnh phòng'}")
    for i,(path,_) in enumerate(album[:2]):
        pic=picture(strip,path,136,1);pic.pack(fill='x',pady=(0,6));pic.bind('<Button-1>',lambda e,n=i:show(n))
    show(0);controls=frame(p,BG);controls.pack(fill='x')
    def move(delta):idx.set((idx.get()+delta)%len(album));show(idx.get())
    btn(controls,'‹ Ảnh trước',lambda:move(-1),'light').pack(side='left');btn(controls,f'Ảnh tiếp theo ({len(album)}) ›',lambda:move(1),'light').pack(side='left',padx=5)
    info=card(p,padx=18,pady=16);info.pack(fill='x',pady=12);label(info,'Thông tin phòng',17,bold=True).pack(anchor='w');label(info,r.get('description') or 'Chưa cập nhật mô tả.',11,wraplength=810,justify='left').pack(anchor='w',pady=8)
    if r.get('view_label'):label(info,'Hướng nhìn: '+r['view_label'],11,MUTED).pack(anchor='w')
    rule(info);label(info,'Tiện nghi phòng',15,bold=True).pack(anchor='w');label(info,'  •  '.join(r.get('amenities',[])) or 'Chưa cập nhật',11,GREEN,wraplength=800,justify='left').pack(anchor='w',pady=7)
    title(p,'Phòng tương đương còn trống');
    for other in similar:
        box=card(p,padx=10,pady=8);box.pack(fill='x',pady=4);picture(box,other.get('image_path'),85,132).pack(side='left');label(box,f"{other['type']} · {other['number']}\n{other['price']} / đêm",12,bold=True,justify='left').pack(side='left',padx=14)
        def open_other(o=other):
            open_result_detail(view,o['id'],tuple(trail)+(r['id'],))
        btn(box,'Xem phòng',open_other,'light').pack(side='right')
    if not similar:label(p,'Không có phòng cùng loại khác trong khoảng ngày này.',10,MUTED,BG).pack(anchor='w')
    page.bind('<Escape>',lambda e:back());page.focus_set()
    from hotel.views.components.scrolling import attach
    attach(canvas)


def back_to_results(view):
    state=getattr(view,'_travel_checkout_return',None)
    if state:nav.restore_search(view,state)
    if view._page_history and view._page_history[-1]=='rooms':view._page_history.pop()
    view._restoring_page=True
    try:
        view.show_rooms()
        if state and state.get('detail'):open_result_detail(view,state['detail'],state.get('trail',()))
    finally:view._restoring_page=False


def checkout(view,room):
    try:
        if room.get('bookable') is False:raise ValueError('Phòng không còn trống trong khoảng ngày đã chọn.')
        if 'search_checkin' not in room and getattr(view,'_current_page',None)=='rooms':view._validate_search_snapshot()
        count=int(room.get('search_guests',view.guests.get()))
        if not 1<=count<=room['capacity']:raise ValueError('Số khách không phù hợp sức chứa.')
    except (ValueError,TypeError) as exc:error(view,exc);return
    state=nav.capture(view)
    state['trail']=getattr(view,'_travel_detail_trail',()) if state.get('detail') else ()
    view._travel_checkout_return=state
    account=view.c.user if view.c.user and view.c.user['role']=='customer' else None
    if not account:
        view.app.pending_booking_room=dict(room,search_guests=view.guests.get(),search_checkin=view.start.get(),search_checkout=view.end.get());view.app.show_login();return
    view._remember_page('booking');view._clear();p=section(view)
    btn(p,'← Quay lại',lambda:back_to_results(view),'plain').pack(anchor='w');title(p,'Hoàn tất đặt phòng','Kiểm tra thông tin trước khi chuyển sang thanh toán VNPay.')
    steps=frame(p,BG);steps.pack(fill='x',pady=(0,16))
    for i,txt in enumerate(('1  Thông tin khách','2  Thanh toán','3  Xác nhận')):
        label(steps,txt,12,WHITE if i==0 else MUTED,BLUE if i==0 else '#e2e9ef',True,pady=10).grid(row=0,column=i,sticky='ew',padx=3);steps.columnconfigure(i,weight=1)
    layout=frame(p,BG);layout.pack(fill='x');layout.columnconfigure(0,weight=3);layout.columnconfigure(1,weight=2)
    form=card(layout,padx=20,pady=18);form.grid(row=0,column=0,sticky='nsew',padx=(0,12));summary=card(layout,padx=17,pady=16);summary.grid(row=0,column=1,sticky='new')
    label(form,'Thông tin người đặt phòng',17,bold=True).pack(anchor='w');label(form,'Thông tin liên hệ lấy từ tài khoản đã đăng nhập.',10,MUTED).pack(anchor='w',pady=(4,14))
    defaults={'name':account['name'],'phone':account.get('phone') or '','email':account.get('email') or '', 'guests':room.get('search_guests',view.guests.get()),'checkin':room.get('search_checkin',view.start.get()),'checkout':room.get('search_checkout',view.end.get()),'promotion_code':'','notes':''}
    view._booking_fields={k:tk.StringVar(value=str(v)) for k,v in defaults.items()};f=view._booking_fields;view._booking_room=room;view._booking_account=True;refresh_booking_dates(f['checkin'],f['checkout'])
    for k,txt in [('name','Họ tên'),('phone','Số điện thoại'),('email','Email xác nhận')]:
        label(form,txt,10,MUTED,bold=True).pack(anchor='w',pady=(4,4));ttk.Entry(form,style='Travel.TEntry',textvariable=f[k],state='readonly').pack(fill='x',ipady=6)
    if not defaults['phone']:btn(form,'Bổ sung số điện thoại trong tài khoản',view.show_account,'light').pack(fill='x',pady=5)
    rule(form);label(form,'Chi tiết kỳ lưu trú',16,bold=True).pack(anchor='w')
    fields=frame(form);fields.pack(fill='x',pady=10)
    for i,(k,txt) in enumerate([('checkin','Nhận phòng'),('checkout','Trả phòng'),('guests','Số khách'),('promotion_code','Mã ưu đãi')]):
        cell=frame(fields);cell.grid(row=i//2,column=i%2,sticky='ew',padx=5,pady=5);fields.columnconfigure(i%2,weight=1)
        label(cell,txt,10,MUTED,bold=True).pack(anchor='w',pady=(0,5))
        if k in ('checkin','checkout'):booking_date_entry(cell,f[k],f['checkin'],f['checkout'],12).pack(fill='x',ipady=4)
        else:ttk.Entry(cell,style='Travel.TEntry',textvariable=f[k]).pack(fill='x',ipady=6)
    label(form,'Ghi chú cho khách sạn',10,MUTED,bold=True).pack(anchor='w');ttk.Entry(form,style='Travel.TEntry',textvariable=f['notes']).pack(fill='x',ipady=6,pady=5)
    view._booking_status=label(form,'',10,RED,wraplength=420,justify='left');view._booking_status.pack(anchor='w',pady=5)
    label(summary,'Chi tiết đặt phòng',17,bold=True).pack(anchor='w',pady=(0,10))
    if not room.get('room_ids'):picture(summary,room.get('image_path'),150,1).pack(fill='x')
    label(summary,f"{room['type']} · {room['number']}",15,bold=True,wraplength=320,justify='left').pack(anchor='w',pady=9)
    label(summary,f"Sức chứa: {room['capacity']} khách",10,MUTED).pack(anchor='w');rule(summary)
    price=label(summary,'',17,ORANGE,bold=True,wraplength=300,justify='left');price.pack(anchor='w')
    note=label(summary,'',10,MUTED,wraplength=300,justify='left');note.pack(anchor='w',pady=6)
    pay=btn(summary,'Tiếp tục thanh toán  →',view._submit_booking,'book');pay.pack(fill='x',pady=(12,5))
    def quote():
        try:
            ids=room.get('room_ids') or [room['id']];q=view.c.quote_rooms(ids,f['checkin'].get(),f['checkout'].get(),f['guests'].get());price.configure(text=f"{q['total']:,.0f} đ");note.configure(text=f"{len(q['nights'])} đêm · {len(ids)} phòng\nTổng tiền phòng trước ưu đãi.");pay.configure(state='normal' if defaults['phone'] else 'disabled')
        except Exception as exc:price.configure(text='Chưa có báo giá');note.configure(text=str(exc));pay.configure(state='disabled')
    btn(summary,'Cập nhật báo giá',quote,'light').pack(fill='x');label(summary,'Thanh toán trực tuyến qua VNPay.\nGiá và tình trạng phòng được xác minh lại khi đặt.',10,MUTED,wraplength=300,justify='left').pack(anchor='w',pady=10)
    def changed(*_):
        if pay.winfo_exists():pay.configure(state='disabled');note.configure(text='Thông tin đã đổi. Cập nhật báo giá để tiếp tục.')
    for k in ('checkin','checkout','guests'):f[k].trace_add('write',changed)
    quote();footer(view)

def slug(v):
    import unicodedata,re
    return re.sub(r'[^a-z0-9]+','-',''.join(c for c in unicodedata.normalize('NFKD',v.lower().replace('đ','d')) if not unicodedata.combining(c))).strip('-')
def service_photo(category,service_id=None):
    names=[str(service_id),slug(category)] if service_id is not None else [slug(category)]
    return next((ROOT/'assets'/'services'/(n+ext) for n in names for ext in ('.jpg','.jpeg','.png','.webp') if (ROOT/'assets'/'services'/(n+ext)).is_file()),None)
def features(view):
    p=section(view);title(p,'Trải nghiệm tại GrandStay','Khám phá các dịch vụ đang được cung cấp.')
    records=view.c.service_catalog(public=True);cats=list(dict.fromkeys(str(x.get('category') or 'Tiện ích') for x in records));grid=frame(p,BG);grid.pack(fill='x')
    for i,c in enumerate(cats):
        box=card(grid);box.grid(row=i//3,column=i%3,sticky='nsew',padx=5,pady=5);grid.columnconfigure(i%3,weight=1,uniform='features');picture(box,service_photo(c),145,1,caption='Chưa có ảnh dịch vụ').pack(fill='x');inner=frame(box,padx=13,pady=12);inner.pack(fill='x');label(inner,c,15,bold=True).pack(anchor='w');label(inner,f"{sum((x.get('category') or 'Tiện ích')==c for x in records)} dịch vụ",10,MUTED).pack(anchor='w');btn(inner,'Khám phá',view.show_services,'light').pack(anchor='w',pady=6)
    if not cats:label(p,'Chưa có dịch vụ.',10,MUTED,BG).pack(anchor='w')
def services(view):
    view._remember_page('services');view._clear();p=section(view);title(p,'Dịch vụ & tiện ích','Liên hệ lễ tân để đặt dịch vụ trong kỳ lưu trú.')
    records=view.c.service_catalog(public=True);cats=list(dict.fromkeys(str(x.get('category') or 'Tiện ích') for x in records));tabs=frame(p,BG);tabs.pack(fill='x');grid=frame(p,BG);grid.pack(fill='x',pady=10)
    def draw(cat=None):
        for w in grid.winfo_children():w.destroy()
        for i,r in enumerate(x for x in records if not cat or (x.get('category') or 'Tiện ích')==cat):
            box=card(grid);box.grid(row=i//3,column=i%3,sticky='nsew',padx=5,pady=5);grid.columnconfigure(i%3,weight=1,uniform='service');picture(box,service_photo(r.get('category') or 'Tiện ích',r['id']),145,1,caption='Chưa có ảnh dịch vụ').pack(fill='x');info=frame(box,padx=13,pady=12);info.pack(fill='x');label(info,r['name'],15,bold=True,wraplength=250,justify='left').pack(anchor='w');label(info,r.get('description') or r.get('category',''),10,MUTED,wraplength=240,justify='left').pack(anchor='w',pady=5);label(info,f"{r.get('price_label',r.get('price',''))} / {r.get('unit','lượt')}",14,ORANGE,bold=True).pack(anchor='w');
            if r.get('requires_schedule'):label(info,f"Cần hẹn · {r.get('duration_minutes')} phút",10,GREEN).pack(anchor='w')
    btn(tabs,'Tất cả',draw,'light').grid(row=0,column=0,sticky='ew',padx=3,pady=3)
    for i,cat in enumerate(cats,1):
        btn(tabs,cat,lambda c=cat:draw(c),'plain').grid(row=i//5,column=i%5,sticky='ew',padx=3,pady=3)
    for i in range(5):tabs.columnconfigure(i,weight=1)
    draw();view._public_promotions();footer(view)

def history(view,booking_code='',phone=''):
    if not view.c.user:
        view._travel_login_target='lookup';view.app.show_login();return
    view._remember_page('lookup');view._clear();p=section(view);title(p,'Đặt phòng của tôi','Theo dõi đơn đặt, tiền phòng, giao dịch và hóa đơn.')
    top=frame(p,BG);top.pack(fill='x');btn(top,'Làm mới',lambda:history(view,booking_code),'light').pack(side='right');btn(top,'Liên kết đơn tại quầy',view.request_old_history,'plain').pack(side='right',padx=6)
    try:records=view.c.customer_history()
    except Exception as exc:error(view,exc);return
    tabs=frame(p,BG);tabs.pack(fill='x',pady=10);area=frame(p,BG);area.pack(fill='x');buttons={}
    def render(key='all'):
        for k,b in buttons.items():b.configure(fg_color=BLUE if k==key else WHITE,text_color=WHITE if k==key else MUTED)
        for w in area.winfo_children():w.destroy()
        visible=[r for r in records if key=='all' or r['status']==key or (key=='cancelled' and r['status'] in ('expired','no_show'))]
        if not visible:label(area,'Không có đơn trong mục này.',12,MUTED,BG).pack(pady=20);btn(area,'Tìm phòng',view.show_rooms,'light').pack();return
        for r in visible:
            box=card(area,padx=18,pady=14);box.pack(fill='x',pady=6);head=frame(box);head.pack(fill='x');label(head,'GrandStay  /  '+r['code'],13,bold=True).pack(side='left');label(head,pretty(r['status']),11,BLUE,bold=True).pack(side='right');rule(box)
            label(box,f"Phòng {r['room']}",18,bold=True).pack(anchor='w');label(box,f"{r['checkin']}  →  {r['checkout']}",11,MUTED).pack(anchor='w',pady=5)
            label(box,r.get('payment_label','Xem chi tiết thanh toán'),12,GREEN if r.get('online_payment_state')=='verified' else MUTED,bold=True).pack(anchor='w');actions=frame(box);actions.pack(fill='x');detail=frame(box)
            def show(code=r['code'],panel=detail):
                if panel.winfo_manager():panel.pack_forget();return
                try:
                    from hotel.views.components.booking_detail import detail_content
                    for w in panel.winfo_children():w.destroy()
                    data=view.c.lookup(code);detail_content(panel,data)
                    if data.get('has_invoice'):
                        def export():
                            path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f'hoa_don_{code}.pdf',filetypes=[('PDF','*.pdf')])
                            if path:
                                try:view.c.export_invoice(data['invoice_id'],path)
                                except Exception as exc:error(view,exc)
                        btn(panel,'Tải hóa đơn PDF',export,'light').pack(anchor='e')
                    panel.pack(fill='x')
                except Exception as exc:error(view,exc)
            btn(actions,'Xem chi tiết',show,'light').pack(side='right')
            if r.get('online_payment'):
                def pay(code=r['code']):
                    from hotel.views.components.booking_payment import show_booking_payment
                    try:show_booking_payment(view,view.c,code,on_verified=lambda _:view.show_lookup(code))
                    except Exception as exc:error(view,exc)
                pending=r.get('online_payment_state') in ('awaiting','rejected');btn(actions,'Thanh toán ngay' if pending else 'Chi tiết giao dịch',pay,'book' if pending else 'plain').pack(side='right',padx=6)
            if r['code']==booking_code:show()
    for key,txt in [('all','Tất cả'),('pending','Chờ xử lý'),('confirmed','Đã xác nhận'),('checked_in','Đang ở'),('checked_out','Hoàn tất'),('cancelled','Đã hủy')]:
        b=btn(tabs,txt,lambda k=key:render(k),'plain');b.pack(side='left',padx=3);buttons[key]=b
    render();footer(view)

def account(view):
    try:
        user=view.c.get_current_user()
        if user['role']!='customer':raise PermissionError('Cần tài khoản khách hàng.')
        profile=view.c.own_customer_profile();invoices=view.c.own_invoices()
    except Exception as exc:error(view,exc);return
    view._remember_page('account');view._clear();p=section(view);title(p,'Tài khoản của tôi','Quản lý thông tin cá nhân và kỳ lưu trú.')
    grid=frame(p,BG);grid.pack(fill='x');grid.columnconfigure(1,weight=1);left=card(grid,padx=16,pady=14);left.grid(row=0,column=0,sticky='ns',padx=(0,12));main=frame(grid,BG);main.grid(row=0,column=1,sticky='nsew')
    label(left,user['name'],16,bold=True,wraplength=200).pack(anchor='w');label(left,user.get('email') or 'Chưa có email',10,MUTED,wraplength=200).pack(anchor='w',pady=5);rule(left)
    for txt,fn in [('Đặt phòng của tôi',view.show_lookup),('Sửa hồ sơ',view.edit_customer_profile),('Cập nhật số điện thoại',view.update_phone),('Đổi mật khẩu',view.app.change_password),('Liên kết đơn tại quầy',view.request_old_history),('Áp dụng khuyến mãi',view.apply_customer_promotion),('Dịch vụ & chi phí',view.customer_booking_costs)]:btn(left,txt,fn,'light').pack(fill='x',pady=3)
    info=card(main,padx=18,pady=16);info.pack(fill='x');label(info,'Thông tin tài khoản',17,bold=True).pack(anchor='w');label(info,'Email: '+(user.get('email') or 'Chưa có')+(' · Đã xác minh' if user.get('email_verified') else ''),11,GREEN if user.get('email_verified') else MUTED,wraplength=550,justify='left').pack(anchor='w',pady=8);label(info,'Điện thoại: '+(user.get('phone') or 'Chưa cập nhật'),11).pack(anchor='w');rule(info)
    label(info,f"{profile['booking_count']} đơn đặt   ·   {profile['stay_count']} lượt lưu trú",13,bold=True).pack(anchor='w');label(info,'Đã thanh toán: '+str(profile['paid_total']),12,GREEN,bold=True).pack(anchor='w',pady=6);btn(info,'Xem lịch sử đặt phòng',view.show_lookup).pack(anchor='w',pady=7)
    box=card(main,padx=18,pady=16);box.pack(fill='x',pady=12);label(box,'Hóa đơn của tôi',17,bold=True).pack(anchor='w')
    for inv in invoices[:30]:
        line=frame(box);line.pack(fill='x',pady=6);label(line,f"{inv['code']} · {inv['total']} · {inv['status']}",10,wraplength=450,justify='left').pack(side='left')
        def download(i=inv):
            path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f"hoa_don_{i['code']}.pdf",filetypes=[('PDF','*.pdf')])
            if path:
                try:view.c.export_invoice(i['id'],path);success(view,'Đã tải hóa đơn.')
                except Exception as exc:error(view,exc)
        btn(line,'Tải PDF',download,'light').pack(side='right')
    if not invoices:label(box,'Chưa có hóa đơn.',10,MUTED).pack(anchor='w',pady=6)
    footer(view)

def footer(view):
    f=frame(view.content,'#e4ebf1',padx=30,pady=22);f.pack(fill='x',pady=(10,0));label(f,'GrandStay',17,DARK,'#e4ebf1',True).pack(side='left');label(f,'Khách sạn  ·  Đặt phòng trực tuyến  ·  Hỗ trợ khách hàng',10,MUTED,'#e4ebf1').pack(side='right')
