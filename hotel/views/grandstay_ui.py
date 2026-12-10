"""GrandStay upgrade: shared presentation widgets; business actions remain in controllers."""
from pathlib import Path
from datetime import date, timedelta
from uuid import uuid4
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageOps, ImageTk
from hotel.views.components.widget_helpers import booking_date_entry, refresh_booking_dates, error, pretty, choice_id

ROOT = Path(__file__).resolve().parents[2]
BG='#faf6f3'; WHITE='#ffffff'; INK='#28201d'; MUTED='#756460'; EDGE='#e2d2ce'; TEAL='#650f0d'; RED='#b42318'; GREEN='#16734d'; BLUE='#87302f'
FONT='Segoe UI'

def label(parent, text, size=11, fg=INK, bg=WHITE, bold=False, **kw):
    return tk.Label(parent, text=str(text), bg=bg, fg=fg, font=(FONT,size,'bold' if bold else 'normal'), **kw)

def button(parent, text, command, color=TEAL, **kw):
    return tk.Button(parent,text=text,command=command,bg=color,fg=WHITE,activebackground='#87302f',activeforeground=WHITE,disabledforeground='#dce5e7',bd=0,padx=13,pady=9,font=(FONT,10,'bold'),cursor='hand2',**kw)

def card(parent, **kw):
    return tk.Frame(parent,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,**kw)

def scroll_area(parent, bg=BG):
    from hotel.views.components.scrolling import scroll_panel
    return scroll_panel(parent, bg)

def photo(parent, path, width=240, height=150):
    frame=tk.Frame(parent,bg='#e8eff1',width=width,height=height);frame.pack_propagate(False)
    image=label(frame,'Chưa có ảnh',10,MUTED,'#e8eff1');image.pack(fill='both',expand=True)
    if path:
        try:
            p=Path(path);p=p if p.is_absolute() else ROOT/p
            with Image.open(p) as src:
                original=ImageOps.exif_transpose(src).convert('RGB')
            def fit(e=None):
                w,h=max(1,frame.winfo_width()),max(1,frame.winfo_height())
                image.image=ImageTk.PhotoImage(ImageOps.fit(original,(w,h)),master=frame)
                image.configure(image=image.image,text='')
            frame.bind('<Configure>',fit)
        except (OSError,ValueError): image.configure(text='Ảnh không khả dụng')
    return frame

def search_form(view,parent,include_type=True):
    refresh_booking_dates(view.start,view.end)
    outer=card(parent,padx=14,pady=14);outer.pack(fill='x',pady=(0,12))
    label(outer,'Tìm phòng',17,bold=True).pack(anchor='w',pady=(0,10))
    grid=tk.Frame(outer,bg=WHITE);grid.pack(fill='x')
    fields=[('Nhận phòng',view.start),('Trả phòng',view.end),('Số khách',view.guests)]
    if include_type:
        choices=['Tất cả']+[x['name'] for x in view.c.public_types()]
        if view.type_name.get() not in choices:view.type_name.set('Tất cả')
        fields.append(('Loại phòng',view.type_name))
    for i,(title,var) in enumerate(fields):
        cell=tk.Frame(grid,bg=WHITE);cell.grid(row=0,column=i,sticky='ew',padx=4);grid.columnconfigure(i,weight=1)
        label(cell,title,10,MUTED,bold=True).pack(anchor='w',pady=(0,5))
        if i<2:booking_date_entry(cell,var,view.start,view.end,12).pack(fill='x')
        else:ttk.Combobox(cell,textvariable=var,values=list(range(1,31)) if i==2 else choices,state='readonly',width=9 if i==2 else 14).pack(fill='x')
    button(outer,'Tìm phòng trống  →',view.show_rooms,BLUE).pack(anchor='e',pady=(12,0))

def room_card(view,parent,room,index):
    box=card(parent,padx=0,pady=0);box.grid(row=index,column=0,sticky='ew',pady=6)
    photo(box,room.get('image_path'),220,154).pack(side='left',fill='y')
    price=tk.Frame(box,bg=WHITE,padx=14,pady=12);price.pack(side='right',fill='y')
    info=tk.Frame(box,bg=WHITE,padx=15,pady=14);info.pack(side='left',fill='both',expand=True)
    label(info,f"{room['type']} · {room['number']}",16,bold=True,wraplength=280,justify='left').pack(anchor='w')
    label(info,f"Tối đa {room['capacity']} khách  ·  Tầng {room['floor']}",10,MUTED).pack(anchor='w',pady=(5,4))
    if room.get('view_label'):label(info,room['view_label'],10,MUTED,wraplength=260).pack(anchor='w')
    selected=tk.BooleanVar(value=room['id'] in view._selected_rooms)
    def toggle():
        if selected.get():view._selected_rooms[room['id']]=room
        else:view._selected_rooms.pop(room['id'],None)
        view._update_selection()
    button(info,'Xem phòng  →',lambda:room_details(view,room,selected,toggle),BLUE).pack(anchor='w',pady=(10,0))
    label(price,'Giá trung bình / đêm',9,MUTED).pack(anchor='e')
    label(price,room['price'],19,RED,bold=True).pack(anchor='e',pady=3)
    nights=(date.fromisoformat(view._search_snapshot[1])-date.fromisoformat(view._search_snapshot[0])).days
    label(price,f"{room['nightly_price']*nights:,.0f}đ / {nights} đêm",10,MUTED).pack(anchor='e')
    ttk.Checkbutton(price,text='Chọn phòng',variable=selected,command=toggle).pack(anchor='e',pady=8)

def room_details(view,room,selected,toggle):
    try:
        view._validate_search_snapshot();album=view.c.public_room_album(room['id'])
        start,end,guests,_=view._search_snapshot
        similar=[r for r in view.c.available(start,end,1) if r['id']!=room['id'] and r['type']==room['type']][:3]
    except Exception as exc:error(view,exc);return
    # Full in-app page over the customer workspace: preserve the search selection below.
    previous=getattr(view,'_room_detail_page',None)
    if isinstance(previous,tk.Widget) and previous.winfo_exists():previous.destroy()
    win=tk.Frame(view,bg=BG);view._room_detail_page=win
    win.place(relx=0,rely=0,relwidth=1,relheight=1);win.lift();win.focus_set()
    win.bind('<Escape>',lambda _:win.destroy())
    head=tk.Frame(win,bg=WHITE,padx=18,pady=12);head.pack(fill='x')
    ttk.Button(head,text='← Quay lại',command=win.destroy).pack(side='left');label(head,f"{room['type']} · Phòng {room['number']}",17,bold=True).pack(side='left',padx=14)
    footer=tk.Frame(win,bg=WHITE,padx=20,pady=12,highlightbackground=EDGE,highlightthickness=1);footer.pack(side='bottom',fill='x')
    nights=(date.fromisoformat(end)-date.fromisoformat(start)).days
    label(footer,f"{room['nightly_price']*nights:,.0f}đ / {nights} đêm",18,RED,bold=True).pack(side='left')
    def book():
        win.destroy();view.book_room(room)
    def choose():
        selected.set(not selected.get());toggle();win.destroy()
    b=button(footer,'ĐẶT PHÒNG  →',book,RED);b.pack(side='right');b.configure(state='normal' if int(guests)<=room['capacity'] else 'disabled')
    ttk.Button(footer,text='Bỏ chọn' if selected.get() else 'Thêm vào danh sách',command=choose).pack(side='right',padx=10)
    body=scroll_area(win);main=card(body,padx=18,pady=16);main.pack(fill='x',padx=14,pady=12)
    gallery=tk.Frame(main,bg=WHITE);gallery.pack(fill='x');stage=tk.Frame(gallery,bg=WHITE);stage.pack(fill='x')
    caption=label(gallery,'',10,MUTED);caption.pack(anchor='w',pady=5)
    items=album or [(room.get('image_path'),'Ảnh phòng')]
    def show(i):
        for w in stage.winfo_children():w.destroy()
        photo(stage,items[i][0],650,280).pack(fill='x');caption.configure(text=f'{i+1}/{len(items)} · {items[i][1] or "Ảnh phòng"}')
    thumbs=tk.Frame(gallery,bg=WHITE);thumbs.pack(fill='x')
    for i,(path,_) in enumerate(items):
        # Numbered gallery controls wrap; every album photo is selectable.
        ttk.Button(thumbs,text=str(i+1),width=3,command=lambda n=i:show(n)).grid(row=i//12,column=i%12,padx=2,pady=2)
    show(0)
    label(main,'Giới thiệu phòng',17,bold=True).pack(anchor='w',pady=(17,5))
    label(main,room.get('description') or 'Chưa cập nhật mô tả.',11,wraplength=700,justify='left').pack(anchor='w')
    label(main,f"Tối đa {room['capacity']} khách · {room.get('area_sqm','0')} m² · Tầng {room['floor']}",11,MUTED).pack(anchor='w',pady=6)
    if room.get('view_label'):label(main,'Tầm nhìn: '+room['view_label'],11).pack(anchor='w')
    label(main,'Tiện nghi: '+(', '.join(room.get('amenities',[])) or 'Chưa cập nhật'),11,wraplength=700,justify='left').pack(anchor='w',pady=6)
    label(main,'Phòng tương đương còn trống',16,bold=True).pack(anchor='w',pady=(18,8))
    for r in similar:
        line=card(main,padx=8,pady=7);line.pack(fill='x',pady=4)
        photo(line,r.get('image_path'),125,82).pack(side='left')
        label(line,f"{r['type']} · {r['number']}\n{r['price']} / đêm",11,justify='left',bold=True).pack(side='left',padx=10)
        def other(target=r):
            win.destroy();view.book_room(target)
        b=button(line,'Đặt phòng',other,BLUE);b.pack(side='right');b.configure(state='normal' if int(guests)<=r['capacity'] else 'disabled')
    if not similar:label(main,'Không còn phòng tương đương trong khoảng ngày này.',10,MUTED).pack(anchor='w')

def room_editor(view, edit):
    try:
        row=view._chosen() if edit else {}; rid=row.get('id'); old=view.c.room_presentation(rid) if edit else {}
        choices=view._type_options()
        if not choices:raise ValueError('Hãy tạo loại phòng trước.')
    except Exception as exc:error(view,exc);return
    view._push_current_page();view._current_page_callback=lambda:view.render('rooms')
    for w in view.body.winfo_children():w.destroy()
    toolbar=tk.Frame(view.body,bg=BG);toolbar.pack(fill='x',pady=(0,10))
    ttk.Button(toolbar,text='← Danh sách phòng',command=lambda:view.render('rooms')).pack(side='left')
    label(toolbar,'Sửa phòng' if edit else 'Thêm phòng mới',22,bg=BG,bold=True).pack(side='left',padx=14)
    footer=tk.Frame(view.body,bg=WHITE,padx=12,pady=9);footer.pack(side='bottom',fill='x')
    body=scroll_area(view.body);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2)
    left=card(body,padx=16,pady=14);left.grid(row=0,column=0,sticky='nsew',padx=(0,8))
    right=card(body,padx=12,pady=12);right.grid(row=0,column=1,sticky='new')
    label(left,'1. Thông tin phòng',15,bold=True).pack(anchor='w',pady=(0,9))
    default=next((x for x in choices if x.startswith(str(old.get('type_id'))+' - ')),choices[0])
    variables={k:tk.StringVar(value=str(v)) for k,v in [('number',old.get('number','')),('type_id',default),('floor',old.get('floor',1)),('view_label',old.get('view_label',''))]}
    for key,title in [('number','Số phòng *'),('type_id','Loại phòng *'),('floor','Tầng *'),('view_label','Tầm nhìn / hướng phòng')]:
        label(left,title,10,MUTED,bold=True).pack(anchor='w',pady=(6,3))
        if key=='type_id':w=ttk.Combobox(left,textvariable=variables[key],values=choices,state='readonly')
        else:w=ttk.Entry(left,textvariable=variables[key],state='readonly' if key=='number' and edit else 'normal')
        w.pack(fill='x')
    label(left,'Mô tả riêng của phòng',10,MUTED,bold=True).pack(anchor='w',pady=(9,3))
    desc=tk.Text(left,height=5,wrap='word',font=(FONT,10),relief='solid',bd=1);desc.pack(fill='x');desc.insert('1.0',old.get('description',''))
    label(left,'2. Album ảnh phòng',15,bold=True).pack(anchor='w',pady=(16,5))
    label(left,'Ảnh đầu tiên là ảnh chính. Phòng cũ chưa có album riêng dùng ảnh loại phòng.',10,MUTED,wraplength=400,justify='left').pack(anchor='w')
    images=[dict(x) for x in old.get('images',[])];listbox=tk.Listbox(left,height=6,font=(FONT,10),exportselection=False);listbox.pack(fill='x',pady=5)
    label(right,'Xem trước ảnh chính',14,bold=True).pack(anchor='w',pady=(0,8)); preview=tk.Frame(right,bg=WHITE);preview.pack(fill='x')
    summary=label(right,'',12,bold=True,wraplength=240,justify='left');summary.pack(anchor='w',pady=8)
    def redraw(select=0):
        listbox.delete(0,'end')
        for i,item in enumerate(images):listbox.insert('end',('ẢNH CHÍNH · ' if i==0 else '')+(item.get('caption') or Path(item['path']).name))
        if images:listbox.selection_set(min(select,len(images)-1))
        for w in preview.winfo_children():w.destroy()
        photo(preview,images[0]['path'] if images else None,260,175).pack(fill='x')
        summary.configure(text=f"Phòng {variables['number'].get() or '—'}\n{variables['type_id'].get()}\nTầng {variables['floor'].get()}")
    def add():
        paths=filedialog.askopenfilenames(parent=view,title='Chọn ảnh thật của phòng',filetypes=[('Ảnh','*.jpg *.jpeg *.png *.webp *.bmp')])
        try:
            if len(images)+len(paths)>20:raise ValueError('Tối đa 20 ảnh.')
            validated=[]
            for path in paths:
                with Image.open(path) as im:im.verify()
                validated.append({'path':path,'caption':Path(path).stem,'new':True})
            images.extend(validated);redraw(len(images)-1)
        except Exception as exc:error(view,exc)
    def select_main():
        if listbox.curselection():images.insert(0,images.pop(listbox.curselection()[0]));redraw()
    def remove():
        if listbox.curselection():images.pop(listbox.curselection()[0]);redraw()
    actions=tk.Frame(left,bg=WHITE);actions.pack(fill='x')
    ttk.Button(actions,text='+ Thêm nhiều ảnh',command=add).pack(side='left');ttk.Button(actions,text='Đặt ảnh chính',command=select_main).pack(side='left',padx=4);ttk.Button(actions,text='Gỡ ảnh',command=remove).pack(side='left')
    def save():
        copied=[]
        try:
            if not edit and not images:raise ValueError('Chọn ít nhất một ảnh cho phòng mới.')
            folder=ROOT/'output'/'room_images';folder.mkdir(parents=True,exist_ok=True)
            stored=[]
            for item in images:
                if item.get('new'):
                    path=folder/(uuid4().hex+'.jpg')
                    copied.append(path)
                    with Image.open(item['path']) as src:
                        im=ImageOps.exif_transpose(src).convert('RGB');im.thumbnail((2400,2400));im.save(path,'JPEG',quality=90)
                    stored.append({'path':path.relative_to(ROOT).as_posix(),'caption':item['caption']})
                else:stored.append(item)
            values={k:v.get() for k,v in variables.items()};values['type_id']=choice_id(values['type_id']);values['description']=desc.get('1.0','end-1c');values['images']=stored
            view.c.save_room_presentation(values,rid)
        except Exception as exc:
            for p in copied:p.unlink(missing_ok=True)
            error(view,exc);return
        view.render('rooms')
        messagebox.showinfo('GrandStay','Đã lưu thông tin và album ảnh phòng.',parent=view)
    button(footer,'Lưu thông tin phòng',save).pack(side='right');ttk.Button(footer,text='Hủy',command=lambda:view.render('rooms')).pack(side='right',padx=8)
    for v in variables.values():v.trace_add('write',lambda *_:summary.configure(text=f"Phòng {variables['number'].get() or '—'}\n{variables['type_id'].get()}\nTầng {variables['floor'].get()}"))
    redraw()


def service_features(view):
    section=view._section(bg=BG)
    label(section,'Dịch vụ & tiện ích',23,bg=BG,bold=True).pack(anchor='w',pady=(0,6))
    label(section,'Khám phá tiện ích trong kỳ nghỉ của bạn',11,MUTED,BG).pack(anchor='w',pady=(0,14))
    grid=tk.Frame(section,bg=BG);grid.pack(fill='x')
    catalog=view.c.service_catalog(public=True)
    categories=list(dict.fromkeys(str(r.get('category') or 'Tiện ích') for r in catalog))
    import unicodedata
    def slug(value):
        import re
        value=unicodedata.normalize('NFKD',value.lower().replace('đ','d'))
        return re.sub(r'[^a-z0-9]+','-', ''.join(c for c in value if not unicodedata.combining(c))).strip('-')
    blocks=[(slug(c),c,' · '.join(r['name'] for r in catalog if str(r.get('category') or 'Tiện ích')==c)[:160]) for c in categories]
    if not blocks:label(section,'Chưa có dịch vụ đang cung cấp.',11,MUTED,BG).pack(anchor='w')
    for i,(stem,title,description) in enumerate(blocks):
        box=card(grid);box.grid(row=i//3,column=i%3,sticky='nsew',padx=5,pady=5);grid.columnconfigure(i%3,weight=1,uniform='services')
        p=next((ROOT/'assets'/'services'/(stem+ext) for ext in ('.jpg','.jpeg','.png','.webp') if (ROOT/'assets'/'services'/(stem+ext)).is_file()),None)
        photo(box,p,210,150).pack(fill='x');info=tk.Frame(box,bg=WHITE,padx=12,pady=12);info.pack(fill='x')
        label(info,title,15,bold=True).pack(anchor='w');label(info,description,10,MUTED,wraplength=200,justify='left').pack(anchor='w',pady=5)
        if getattr(view,'_current_page','')!='services':button(info,'Xem tiện ích',view.show_services,BLUE).pack(anchor='w')


def customer_history_page(view, booking_code='', phone=''):
    if not view.c.user:view.app.show_login();return
    view._remember_page('lookup');view._clear()
    section=view._section(bg=BG)
    label(section,'Lịch sử đặt phòng',24,bg=BG,bold=True).pack(anchor='w')
    tools=tk.Frame(section,bg=BG);tools.pack(fill='x',pady=8)
    ttk.Button(tools,text='Làm mới',command=lambda:view.show_lookup(booking_code)).pack(side='right')
    ttk.Button(tools,text='Liên kết đơn tại quầy',command=view.request_old_history).pack(side='right',padx=5)
    try:rows=view.c.customer_history()
    except Exception as exc:error(view,exc);return
    if not rows:label(section,'Bạn chưa có đơn đặt phòng.',12,MUTED,BG).pack(anchor='w');button(section,'Tìm phòng',view.show_rooms,BLUE).pack(anchor='w');return
    tabs=tk.Frame(section,bg=BG);tabs.pack(fill='x');list_area=tk.Frame(section,bg=BG);list_area.pack(fill='x')
    selected=tk.StringVar(value='all')
    def render():
        for w in list_area.winfo_children():w.destroy()
        for r in rows:
            if selected.get()!='all' and not (r['status']==selected.get() or (selected.get()=='cancelled' and r['status'] in ('expired','no_show'))):continue
            box=card(list_area,padx=15,pady=12);box.pack(fill='x',pady=5)
            head=tk.Frame(box,bg=WHITE);head.pack(fill='x');label(head,r['code'],14,bold=True).pack(side='left');label(head,pretty(r['status']),11,TEAL,bold=True).pack(side='right')
            label(box,f"Phòng {r['room']}  ·  {r['checkin']} → {r['checkout']}",11).pack(anchor='w',pady=5)
            label(box,r.get('payment_label','Xem chi tiết thanh toán'),11,GREEN if r.get('online_payment_state')=='verified' else MUTED,bold=True).pack(anchor='w')
            actions=tk.Frame(box,bg=WHITE);actions.pack(fill='x',pady=(7,0))
            detail=tk.Frame(box,bg=WHITE)
            def show(code=r['code'],panel=detail):
                if panel.winfo_manager():panel.pack_forget();return
                try:
                    from hotel.views.components.booking_detail import detail_content
                    for w in panel.winfo_children():w.destroy()
                    data=view.c.lookup(code);detail_content(panel,data)
                    if data.get('has_invoice'):
                        def invoice():
                            path=filedialog.asksaveasfilename(parent=view,defaultextension='.pdf',initialfile=f'hoa_don_{code}.pdf',filetypes=[('PDF','*.pdf')])
                            if path:
                                try:view.c.export_invoice(data['invoice_id'],path)
                                except Exception as exc:error(view,exc)
                        ttk.Button(panel,text='Tải hóa đơn PDF',command=invoice).pack(anchor='e')
                    panel.pack(fill='x')
                except Exception as exc:error(view,exc)
            ttk.Button(actions,text='Chi tiết đơn',command=show).pack(side='right')
            if r.get('online_payment'):
                def pay(code=r['code']):
                    from hotel.views.components.booking_payment import show_booking_payment
                    try:show_booking_payment(view,view.c,code,on_verified=lambda _:view.show_lookup(code))
                    except Exception as exc:error(view,exc)
                state=r.get('online_payment_state')
                button(actions,'Thanh toán' if state in ('awaiting','rejected') else 'Chi tiết giao dịch',pay,BLUE).pack(side='right',padx=6)
            if r['code']==booking_code:show()
    for caption,key in [('Tất cả','all'),('Đơn chờ xử lý','pending'),('Đã xác nhận','confirmed'),('Đang lưu trú','checked_in'),('Hoàn tất','checked_out')]:
        ttk.Button(tabs,text=caption,command=lambda k=key:(selected.set(k),render())).pack(side='left',padx=(0,4),pady=4)
    ttk.Button(tabs,text='Đã hủy',command=lambda:(selected.set('cancelled'),render())).pack(side='left')
    render();view._footer()


def timeline(parent,status):
    steps=['pending','confirmed','checked_in','checked_out']
    if status not in steps:return
    current=steps.index(status);wrap=tk.Frame(parent,bg=WHITE);wrap.pack(fill='x',pady=(14,10))
    canvas=tk.Canvas(wrap,height=62,bg=WHITE,highlightthickness=0);canvas.pack(fill='x')
    titles=['Đặt phòng','Xác nhận','Lưu trú','Hoàn tất']
    def draw(event):
        canvas.delete('all');w=event.width;xs=[w*(i+.5)/4 for i in range(4)]
        for i in range(3):canvas.create_line(xs[i],20,xs[i+1],20,width=3,fill=GREEN if i<current else EDGE)
        for i,x in enumerate(xs):
            color=GREEN if i<=current else '#bac9cf';canvas.create_oval(x-13,7,x+13,33,fill=WHITE,outline=color,width=2)
            canvas.create_text(x,20,text='✓' if i<current else str(i+1),fill=color,font=(FONT,11,'bold'))
            canvas.create_text(x,48,text=titles[i],fill=color if i<=current else MUTED,font=(FONT,9,'bold' if i==current else 'normal'))
    canvas.bind('<Configure>',draw)


def frontdesk_board(view, embedded=False):
    from hotel.views.receptionist.modern_frontdesk import board
    return board(view, embedded)


def payment_banner(widget,state,code):
    if state=='verified':
        widget.configure(text=f'✓  THANH TOÁN THÀNH CÔNG\nĐơn {code} đã được xác nhận',fg=GREEN,bg='#e9f8ef',font=(FONT,14,'bold'),padx=14,pady=12)
    elif state in ('rejected','expired','late_received','late_refunded','cancelled'):
        widget.configure(bg='#fff1e8',padx=10,pady=9)
    else:widget.configure(bg='#eaf4fc',padx=10,pady=9)
    widget.pack_configure(fill='x')


def frontdesk_work(view, panel, row, transition, checkout, details, reopen):
    from hotel.views.receptionist.modern_frontdesk import work_page
    return work_page(view, panel, row, transition, checkout, details, reopen)


def admin_overview_page(view):
    from hotel.models.common import hotel_today
    from hotel.views.components.widget_helpers import add_tree
    from hotel.views.admin.admin_workspace import open_bookings
    s=view.c.admin_overview();head=tk.Frame(view.body,bg=BG);head.pack(fill='x',pady=(0,8))
    label(head,hotel_today().strftime('%d/%m/%Y'),11,MUTED,BG).pack(side='left');ttk.Button(head,text='Làm mới',command=lambda:view._safe(lambda:view.render('dashboard'))).pack(side='right')
    button(head,f"Đối soát online ({s['payment_queue']})",lambda:view._safe(view._review_online_payment)).pack(side='right',padx=6)
    kpi=tk.Frame(view.body,bg=BG);kpi.pack(fill='x',pady=(0,10))
    for i,(title,value,note,tab) in enumerate([('Thực thu thuần',s['net'],'Tổng tiền thực nhận hôm nay','reports'),('Tỷ lệ lấp đầy',s['occupancy'],'Phòng có khách','calendar'),('Phòng có khách',s['occupied'],'Đã nhận, chưa trả','staying'),('Phòng kinh doanh',s['rooms'],'Đang hoạt động','rooms')]):
        box=card(kpi,padx=9,pady=9);box.grid(row=0,column=i,sticky='nsew',padx=3);kpi.columnconfigure(i,weight=1,uniform='metric')
        label(box,title,10,MUTED,bold=True).pack(anchor='w');label(box,value,17,TEAL,bold=True,wraplength=145,justify='left').pack(anchor='w',pady=5);label(box,note,9,MUTED,wraplength=140,justify='left').pack(anchor='w');ttk.Button(box,text='Chi tiết',command=lambda t=tab:view._on_nav(t)).pack(anchor='w',pady=(5,0))
    split=tk.Frame(view.body,bg=BG);split.pack(fill='both',expand=True);split.columnconfigure(0,weight=4);split.columnconfigure(1,weight=2);split.rowconfigure(0,weight=1)
    left=card(split,padx=10,pady=10);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=card(split,padx=10,pady=10);right.grid(row=0,column=1,sticky='nsew')
    title=tk.Frame(left,bg=WHITE);title.pack(fill='x');label(title,'Danh mục phòng & giá',15,bold=True).pack(side='left');ttk.Button(title,text='Quản lý phòng',command=lambda:view._on_nav('rooms')).pack(side='right')
    rows=view.c.table('rooms');add_tree(left,[('number','Phòng',65),('type','Loại phòng',130),('floor','Tầng',55),('price','Giá/đêm',100),('active','Hoạt động',95)],rows,height=5)
    label(right,'Công việc hôm nay',14,bold=True).pack(anchor='w')
    for title,value,key in [('Dự kiến nhận',s['arrivals'],'arrivals'),('Đến hạn trả',s['departures'],'departures'),('Đơn chờ xác nhận',s['pending'],'pending')]:
        line=tk.Frame(right,bg='#eef5f6',padx=8,pady=8);line.pack(fill='x',pady=5);label(line,title,10,TEAL,'#eef5f6').pack(anchor='w');label(line,value,18,TEAL,'#eef5f6',True).pack(anchor='w');ttk.Button(line,text='Xem đơn',command=lambda k=key:open_bookings(view,k)).pack(anchor='e')
    button(right,'Báo cáo tài chính  →',lambda:view._on_nav('reports')).pack(fill='x',pady=8)
    recent=card(view.body,padx=9,pady=7);recent.pack(fill='x',pady=(8,0));header=tk.Frame(recent,bg=WHITE);header.pack(fill='x');label(header,'Đặt phòng gần đây',13,bold=True).pack(side='left');ttk.Button(header,text='Xem tất cả',command=lambda:open_bookings(view,'all')).pack(side='right')
    add_tree(recent,[('code','Mã đơn',145),('customer','Khách',160),('room','Phòng',75),('status','Trạng thái',115)],s['recent'],height=3)
