from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path, PurePosixPath
from uuid import uuid4
from decimal import Decimal
from PIL import Image, ImageOps, ImageTk
from hotel.models.common import hotel_today
from hotel.views.operations_theme import BACKGROUND, EDGE, WHITE, NAVY, MUTED, PANEL_TINT, ACCENT
from hotel.views.components.presentation import matches
from hotel.views.components.widget_helpers import date_entry, form_dialog

ROOT = Path(__file__).resolve().parents[3]
GREEN, RED = '#247153', '#ad343d'


def label(p, s='', size=10, fg=NAVY, bg=WHITE, bold=False, **kw):
    return tk.Label(p, text=str(s), fg=fg, bg=bg, font=('Segoe UI', size, 'bold' if bold else 'normal'), **kw)


def btn(p, s, fn, primary=False, danger=False):
    fg = WHITE if primary else RED if danger else NAVY
    return tk.Button(p, text=s, command=fn, bg=ACCENT if primary else '#f9edeb', fg=fg,
                     activebackground=NAVY if primary else '#eadbd8', activeforeground=WHITE if primary else fg,
                     font=('Segoe UI', 9, 'bold'), padx=9, pady=5, bd=0, cursor='hand2', takefocus=True)


def card(p, **kw):
    return tk.Frame(p, bg=WHITE, highlightbackground=EDGE, highlightthickness=1, **kw)


def money(v):
    try: return f'{Decimal(str(v)):,.0f} đ'.replace(',', '.')
    except Exception: return str(v or '—')


def source_path(root, raw):
    p = Path(str(raw).replace('\\', '/'))
    return p if p.is_absolute() else root / p


def prepare_album(images, root, copied):
    """Keep canonical references, convert legacy bundled assets and newly chosen files.
    Caller rolls back files created by this attempt if the database save fails.
    """
    root = Path(root).resolve()
    folder = root / 'output' / 'room_images'
    folder.mkdir(parents=True, exist_ok=True)
    stored = []
    for item in images:
        raw = str(item['path'])
        normalized = raw.replace('\\', '/')
        parts = PurePosixPath(normalized).parts
        canonical = len(parts) == 3 and parts[:2] == ('output', 'room_images') and parts[2] not in ('.', '..')
        if canonical and not item.get('new'):
            # Even a missing canonical file may be an existing DB reference on another PC.
            stored.append({'path': normalized, 'caption': item.get('caption','')})
            continue
        src = source_path(root, raw).resolve()
        if not item.get('new') and not src.is_relative_to(root):
            raise ValueError('Ảnh cũ nằm ngoài dự án. Hãy chọn lại ảnh: ' + src.name)
        if not src.is_file():
            raise ValueError('Không tìm thấy ảnh cũ: ' + src.name + '. Hãy gỡ ảnh hoặc chọn lại tệp trước khi lưu.')
        target = folder / (uuid4().hex + '.jpg')
        copied.append(target)
        try:
            with Image.open(src) as im:
                image = ImageOps.exif_transpose(im).convert('RGB')
                image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                image.save(target, 'JPEG', quality=92)
        except (OSError, ValueError) as exc:
            raise ValueError('Không đọc được ảnh: ' + src.name) from exc
        stored.append({'path': target.relative_to(root).as_posix(), 'caption': item.get('caption','')})
    return stored


def active(r):
    return str(r.get('active','')).strip().casefold() in ('true','1','hoạt động','active','yes','có')


def scroll_body(parent):
    shell = tk.Frame(parent,bg=BACKGROUND); shell.pack(fill='both',expand=True)
    cv = tk.Canvas(shell,bg=BACKGROUND,highlightthickness=0,yscrollincrement=10,width=1)
    sb = ttk.Scrollbar(shell,orient='vertical',command=cv.yview); sb.pack(side='right',fill='y')
    cv.pack(side='left',fill='both',expand=True); cv.configure(yscrollcommand=sb.set)
    body=tk.Frame(cv,bg=BACKGROUND); win=cv.create_window((0,0),window=body,anchor='nw')
    body.bind('<Configure>',lambda _:cv.configure(scrollregion=cv.bbox('all')))
    cv.bind('<Configure>',lambda e:cv.itemconfigure(win,width=e.width))
    tag='RoomAdminWheel'+str(cv); remainder=0.0
    def wheel(e):
        nonlocal remainder
        if getattr(e,'num',0) in (4,5): units=-3 if e.num==4 else 3
        else:
            remainder -= getattr(e,'delta',0)/120*3; units=int(remainder); remainder-=units
        if units: cv.yview_scroll(units,'units')
        return 'break'
    sequences=('<MouseWheel>','<Button-4>','<Button-5>')
    for s in sequences:cv.bind_class(tag,s,wheel)
    def bind(w):
        if not isinstance(w,(ttk.Combobox,tk.Text,tk.Listbox,ttk.Treeview)) and tag not in w.bindtags():w.bindtags((tag,)+w.bindtags())
        for ch in w.winfo_children():bind(ch)
    def cleanup(e):
        if e.widget==cv:
            for s in sequences:
                try:cv.unbind_class(tag,s)
                except tk.TclError:pass
    cv.bind('<Destroy>',cleanup,add='+');bind(shell)
    return body,cv,bind


def metrics(parent, items):
    box=tk.Frame(parent,bg=BACKGROUND);box.pack(fill='x',pady=(0,9)); cards=[]
    for title,value,color in items:
        c=card(box);tk.Frame(c,bg=color,width=3).pack(side='left',fill='y')
        inside=tk.Frame(c,bg=WHITE,padx=8,pady=7);inside.pack(fill='both',expand=True)
        label(inside,value,18,color,bold=True).pack(side='left',padx=(0,7))
        label(inside,title,9,MUTED,anchor='w',justify='left',wraplength=100).pack(side='left',fill='x',expand=True);cards.append(c)
    mode=None
    def layout(e):
        nonlocal mode
        n=len(cards) if e.width>=760 else 2
        if n==mode:return
        mode=n
        for i in range(len(cards)):box.columnconfigure(i,weight=1 if i<n else 0,uniform='cards' if i<n else '')
        for i,c in enumerate(cards):c.grid_forget();c.grid(row=i//n,column=i%n,sticky='nsew',padx=3,pady=2)
    box.bind('<Configure>',layout)
    for i,c in enumerate(cards):c.grid(row=i//2,column=i%2,sticky='nsew',padx=3,pady=2)
    box.columnconfigure(0,weight=1);box.columnconfigure(1,weight=1)


def render_inventory(view, tab):
    rooms=tab=='rooms'; rows=list(view.c.table(tab)); inventory=list(view.c.table('rooms')) if not rooms else rows
    types=list(view.c.table('types')) if rooms else rows
    parent,cv,bind=scroll_body(view.body)
    if rooms:
        metrics(parent,[('Tổng số phòng',len(rows),ACCENT),('Đang bán',sum(map(active,rows)),GREEN),('Ngừng bán',sum(not active(r) for r in rows),RED),('Loại phòng',len(types),'#956421')])
    else:
        metrics(parent,[('Loại phòng',len(rows),ACCENT),('Tổng số phòng',len(inventory),GREEN),('Loại đang có phòng',sum(any(str(r.get('type_id'))==str(t['id']) or r.get('type')==t['name'] for r in inventory) for t in rows),'#956421')])
    panel=card(parent,padx=10,pady=10);panel.pack(fill='x')
    filters=tk.Frame(panel,bg=WHITE);filters.pack(fill='x',pady=(0,9));filters.columnconfigure(0,weight=1)
    q=tk.StringVar(master=panel); kind=tk.StringVar(master=panel,value='Tất cả'); floor=tk.StringVar(master=panel,value='Tất cả'); state=tk.StringVar(master=panel,value='Tất cả')
    fields=[]
    def field(title,var,values=None):
        f=tk.Frame(filters,bg=WHITE);label(f,title,9,MUTED).pack(anchor='w',pady=(0,3))
        w=ttk.Entry(f,textvariable=var,width=18) if values is None else ttk.Combobox(f,textvariable=var,values=values,state='readonly',width=12)
        w.pack(fill='x');fields.append(f);return w
    search=field('Tìm số phòng / loại phòng' if rooms else 'Tìm tên loại phòng',q)
    combos=[]
    if rooms:
        combos=[field('Loại phòng',kind,['Tất cả']+sorted({str(r.get('type','')) for r in rows if r.get('type')})),field('Tầng',floor,['Tất cả']+sorted({str(r.get('floor','')) for r in rows if r.get('floor') is not None})),field('Trạng thái',state,['Tất cả','Đang bán','Ngừng bán'])]
    controls=tk.Frame(filters,bg=WHITE)
    head=tk.Frame(panel,bg=PANEL_TINT);head.pack(fill='x');holder=tk.Frame(panel,bg=WHITE);holder.pack(fill='x')
    headings=('Phòng','Loại phòng','Tầng','Giá cơ bản / đêm','Trạng thái','Thao tác') if rooms else ('Loại phòng','Sức chứa','Diện tích','Giá cơ bản / đêm','Số phòng','Thao tác')
    weights=(10,22,7,21,15,25) if rooms else (23,12,12,20,10,23)
    for f in (head,holder):
        for i,w in enumerate(weights):f.columnconfigure(i,weight=w,minsize=30 if i!=5 else 142,uniform='inventory')
    for i,h in enumerate(headings):label(head,h,9,bg=PANEL_TINT,bold=True,width=1,anchor='w',justify='left',wraplength=100,padx=5,pady=8).grid(row=0,column=i,sticky='nsew')
    footer=tk.Frame(panel,bg=WHITE);footer.pack(fill='x',pady=(8,0));summary=tk.StringVar(master=panel);label(footer,'',9,MUTED,textvariable=summary).pack(side='left')
    size=tk.StringVar(master=panel,value='20');page=0; visible=[];cells=[]
    def edit(row=None):
        view._safe(lambda:editor(view,tab,row))
    def remove(row):
        title=f"Phòng {row['number']}" if rooms else f"Loại phòng {row['name']}"
        prompt=('Ngừng bán phòng này và giữ toàn bộ lịch sử đặt phòng? Bạn có thể mở bán lại trong màn hình sửa phòng.' if rooms else 'Xóa loại phòng và cấu hình giá, ảnh dùng chung, tiện nghi gán? Chỉ thực hiện được nếu không còn phòng hoặc dữ liệu tham chiếu.')
        if messagebox.askyesno('Xác nhận xóa',title+'\n\n'+prompt,parent=view.winfo_toplevel()):
            def run():
                if rooms:view.c.archive_inventory_room(row['id'])
                else:view.c.delete_inventory_type(row['id'])
                view.render(tab)
            view._safe(run)
    def wraps():
        for w in list(head.winfo_children())+cells:
            if w.winfo_exists():w.configure(wraplength=max(20,w.winfo_width()-10))
    def draw():
        nonlocal page,cells
        for w in holder.winfo_children():w.destroy()
        cells=[];n=int(size.get());pages=max(1,(len(visible)+n-1)//n);page=max(0,min(page,pages-1))
        for i,r in enumerate(visible[page*n:(page+1)*n]):
            bg=WHITE if i%2==0 else '#fcf7f5'
            if rooms: vals=(r['number'],r.get('type'),r.get('floor'),money(r.get('price')),'Đang bán' if active(r) else 'Ngừng bán')
            else: vals=(r['name'],str(r.get('capacity',''))+' khách',str(r.get('area_sqm',''))+' m²',money(r.get('price')),sum(str(x.get('type_id'))==str(r['id']) or x.get('type')==r['name'] for x in inventory))
            for j,v in enumerate(vals):
                w=label(holder,v if v is not None else '—',10,GREEN if rooms and j==4 and active(r) else RED if rooms and j==4 else NAVY,bg,j in (0,3),width=1,anchor='w',justify='left',padx=5,pady=9,wraplength=90);w.grid(row=i*2,column=j,sticky='nsew');cells.append(w)
            f=tk.Frame(holder,bg=bg,padx=3,pady=4);f.grid(row=i*2,column=5,sticky='nsew')
            btn(f,'Sửa',lambda r=r:edit(r),True).pack(side='left',fill='x',expand=True,padx=(0,3))
            b=btn(f,'Xóa',lambda r=r:remove(r),danger=True);b.pack(side='left',fill='x',expand=True)
            if rooms and not active(r):b.configure(state='disabled')
            tk.Frame(holder,bg=EDGE,height=1).grid(row=i*2+1,column=0,columnspan=6,sticky='ew')
        if not visible:label(holder,'Không có dữ liệu phù hợp.',10,MUTED,pady=22).grid(row=0,column=0,columnspan=6,sticky='ew')
        summary.set(f'{len(visible)}/{len(rows)} mục · Trang {page+1}/{pages}');prev.configure(state='normal' if page else 'disabled');nxt.configure(state='normal' if page+1<pages else 'disabled');bind(holder);holder.after_idle(wraps)
    def apply(*_):
        nonlocal visible,page
        visible=[r for r in rows if matches(q.get(),(r.get(k,'') for k in ('number','type','name','floor','description'))) and (not rooms or ((kind.get()=='Tất cả' or kind.get()==str(r.get('type'))) and (floor.get()=='Tất cả' or floor.get()==str(r.get('floor'))) and (state.get()=='Tất cả' or active(r)==(state.get()=='Đang bán'))))];page=0;draw()
    def clear():
        q.set('');kind.set('Tất cả');floor.set('Tất cả');state.set('Tất cả');apply()
    def move(d):
        nonlocal page
        page+=d;draw();cv.yview_moveto(0)
    btn(controls,'Lọc',apply,True).pack(side='left',padx=(0,4));btn(controls,'Xóa lọc',clear).pack(side='left',padx=(0,4));btn(controls,'+ Thêm phòng' if rooms else '+ Thêm loại phòng',lambda:edit(),True).pack(side='left')
    nxt=ttk.Button(footer,text='Sau ›',command=lambda:move(1));nxt.pack(side='right');prev=ttk.Button(footer,text='‹ Trước',command=lambda:move(-1));prev.pack(side='right',padx=3)
    c=ttk.Combobox(footer,textvariable=size,values=('10','20','50'),state='readonly',width=4);c.pack(side='right',padx=3);c.bind('<<ComboboxSelected>>',apply)
    search.bind('<Return>',apply)
    for c in combos:c.bind('<<ComboboxSelected>>',apply)
    layout=None
    def resize(e):
        nonlocal layout
        wide=e.width>=900;mode=(wide,e.width>=620)
        if mode!=layout:
            layout=mode
            for w in fields+[controls]:w.grid_forget()
            for i in range(5):filters.columnconfigure(i,weight=1 if i==0 else 0)
            if wide:
                for i,w in enumerate(fields):w.grid(row=0,column=i,sticky='ew',padx=(0,6))
                controls.grid(row=0,column=len(fields),sticky='se')
            else:
                fields[0].grid(row=0,column=0,columnspan=3,sticky='ew',pady=(0,5))
                for i,w in enumerate(fields[1:]):w.grid(row=1,column=i,sticky='ew',padx=(0,6),pady=(0,5))
                controls.grid(row=2,column=0,columnspan=3,sticky='w')
        holder.after_idle(wraps)
    panel.bind('<Configure>',resize);fields[0].grid(row=0,column=0,sticky='ew');controls.grid(row=1,column=0,sticky='w');bind(panel);apply()


def editor(view,tab,row=None):
    rooms=tab=='rooms'; existing=row is not None; row=row or {}; rid=row.get('id')
    types=list(view.c.table('types'))
    if rooms and not types:raise ValueError('Hãy thêm loại phòng trước.')
    old=view.c.room_presentation(rid) if rooms and existing else row
    view._push_current_page()
    for w in view.body.winfo_children():w.destroy()
    view.tree=None;view.rows=[]
    view._current_page_callback=lambda:view.render(tab)
    head=tk.Frame(view.body,bg=BACKGROUND);head.pack(fill='x',pady=(0,8))
    btn(head,'‹ Danh sách '+('phòng' if rooms else 'loại phòng'),lambda:cancel()).pack(side='left',anchor='n',padx=(0,10))
    titlebox=tk.Frame(head,bg=BACKGROUND);titlebox.pack(side='left',fill='x',expand=True)
    caption=('Chỉnh sửa ' if existing else 'Thêm mới ')+('phòng '+str(row.get('number','')) if rooms else 'loại phòng '+str(row.get('name','')))
    label(titlebox,caption.strip(),19,bg=BACKGROUND,bold=True,anchor='w').pack(fill='x')
    label(titlebox,'Quản lý hồ sơ, hình ảnh và thiết lập giá ở từng mục.',9,MUTED,BACKGROUND,anchor='w').pack(fill='x')
    footer=card(view.body,padx=12,pady=8);footer.pack(side='bottom',fill='x')
    status=tk.StringVar(master=footer,value='Thông tin và album lưu khi bấm Lưu.')
    label(footer,'',9,MUTED,textvariable=status,wraplength=310,justify='left',anchor='w').pack(side='left',fill='x',expand=True)
    nav=card(view.body,padx=4,pady=3);nav.pack(fill='x',pady=(0,8))
    body,cv,bind=scroll_body(view.body)
    tabs=('Thông tin','Hình ảnh','Giá & tiện nghi');panes={};nav_buttons={};selected_tab=None
    for name in tabs:
        panes[name]=tk.Frame(body,bg=BACKGROUND)
    def switch(name):
        nonlocal selected_tab
        if selected_tab==name:return
        for key,pane in panes.items():
            pane.pack_forget()
            nav_buttons[key].configure(bg=ACCENT if key==name else WHITE,fg=WHITE if key==name else MUTED,
                                       activebackground=ACCENT if key==name else PANEL_TINT,activeforeground=WHITE if key==name else NAVY)
        panes[name].pack(fill='x');selected_tab=name;bind(panes[name]);cv.yview_moveto(0)
        body.update_idletasks();cv.configure(scrollregion=cv.bbox('all'))
    for i,name in enumerate(tabs):
        nav.columnconfigure(i,weight=1,uniform='editnav')
        b=btn(nav,f'0{i+1}  {name}',lambda name=name:switch(name))
        b.grid(row=0,column=i,sticky='ew',padx=3);nav_buttons[name]=b
    def section(name,title,sub=''):
        p=card(panes[name],padx=16,pady=14);p.pack(fill='x',pady=(0,8))
        label(p,title,14,bold=True,anchor='w').pack(fill='x')
        if sub:label(p,sub,9,MUTED,wraplength=610,justify='left',anchor='w').pack(fill='x',pady=(3,10))
        return p
    info=section('Thông tin','Thông tin cơ bản','Các trường có dấu * là bắt buộc.');fields=tk.Frame(info,bg=WHITE);fields.pack(fill='x',pady=6);fields.columnconfigure(0,weight=1,uniform='editform');fields.columnconfigure(1,weight=1,uniform='editform')
    vars={};type_ids={str(t['name']):t['id'] for t in types}
    def field(i,key,title,value,options=None,readonly=False):
        v=tk.StringVar(master=fields,value=str(value if value is not None else ''));vars[key]=v
        p=tk.Frame(fields,bg=WHITE);p.grid(row=i//2,column=i%2,sticky='ew',padx=5,pady=4);label(p,title,9,MUTED).pack(anchor='w',pady=(0,3))
        w=ttk.Combobox(p,textvariable=v,values=options,state='readonly') if options is not None else ttk.Entry(p,textvariable=v,state='readonly' if readonly else 'normal');w.pack(fill='x');return w
    if rooms:
        name=next((n for n,i in type_ids.items() if str(i)==str(old.get('type_id'))),next(iter(type_ids)))
        field(0,'number','Số phòng *',old.get('number',''),readonly=existing);combo=field(1,'type','Loại phòng *',name,list(type_ids));field(2,'floor','Tầng *',old.get('floor',1));field(3,'view_label','Hướng nhìn',old.get('view_label',''))
        if existing:
            f=tk.Frame(info,bg=WHITE);f.pack(fill='x',pady=4);label(f,'Trạng thái: '+('Đang bán' if active(row) else 'Ngừng bán'),10,GREEN if active(row) else RED,bold=True).pack(side='left')
            if not active(row):
                def restore():
                    if messagebox.askyesno('Mở bán lại','Mở bán lại phòng này?',parent=view.winfo_toplevel()):
                        view.c.toggle_room(rid);view.render(tab)
                btn(f,'Mở bán lại',lambda:view._safe(restore)).pack(side='right')
    else:
        field(0,'name','Tên loại phòng *',old.get('name',''));field(1,'capacity','Sức chứa *',old.get('capacity',2));field(2,'area_sqm','Diện tích (m²)',old.get('area_sqm',0));field(3,'price','Giá cơ bản / đêm (VND) *',old.get('price',350000))
    label(info,'Mô tả',9,MUTED).pack(anchor='w',pady=(5,3));desc=tk.Text(info,height=5,width=1,wrap='word',font=('Segoe UI',10),relief='flat',bd=0,bg='#fcf8f6',highlightthickness=1,highlightbackground=EDGE,padx=8,pady=7);desc.pack(fill='x');desc.insert('1.0',old.get('description') or '')
    # Gallery: explicit main photo, real thumbnails and a preview of the selected image.
    album=section('Hình ảnh','Album ảnh phòng' if rooms else 'Album ảnh dùng chung',
                  'Ảnh đầu tiên là ảnh chính hiển thị khi khách tìm phòng. Tối đa 20 ảnh riêng.' if rooms else 'Ảnh dùng chung hiển thị khi phòng chưa có album riêng.')
    images=[dict(x) for x in old.get('images',[])] if rooms else []
    selected_index=0
    def photo_image(raw, dimensions, master):
        try:
            with Image.open(source_path(ROOT, raw)) as src:
                img=ImageOps.exif_transpose(src).convert('RGB')
                img.thumbnail(dimensions, Image.Resampling.LANCZOS)
                return ImageTk.PhotoImage(img,master=master)
        except (OSError,ValueError):return None
    if rooms:
        toolbar=tk.Frame(album,bg=WHITE);toolbar.pack(fill='x',pady=(0,9))
        gallery_status=tk.StringVar(master=album)
        label(toolbar,'',9,MUTED,textvariable=gallery_status).pack(side='right')
        display=tk.Frame(album,bg='#f8f2ee',highlightbackground=EDGE,highlightthickness=1,padx=9,pady=8);display.pack(fill='x')
        photo_area=tk.Frame(display,bg='#f8f2ee',height=222);photo_area.pack(fill='x');photo_area.pack_propagate(False)
        preview=label(photo_area,'',10,MUTED,'#f8f2ee');preview.pack(fill='both',expand=True)
        selected_title=tk.StringVar(master=album);selected_caption=tk.StringVar(master=album)
        label(display,'',11,NAVY,'#f8f2ee',True,textvariable=selected_title,anchor='w').pack(fill='x',pady=(5,2))
        label(display,'',9,MUTED,'#f8f2ee',textvariable=selected_caption,anchor='w',justify='left',wraplength=560).pack(fill='x')
        editbar=tk.Frame(album,bg=WHITE);editbar.pack(fill='x',pady=(8,5))
        label(album,'Bộ ảnh · bấm ảnh để chọn',10,NAVY,bold=True).pack(anchor='w',pady=(5,5))
        gallery=tk.Frame(album,bg=WHITE);gallery.pack(fill='x')
        thumbs=[];gallery_cols=0;last_preview_width=0
        def show():
            nonlocal last_preview_width
            last_preview_width=max(220,photo_area.winfo_width()-16)
            item=images[selected_index] if images else None
            photo=photo_image(item['path'],(min(840,last_preview_width),216),preview) if item else None
            preview.configure(image=photo if photo else '',text='' if photo else ('Không đọc được ảnh. Hãy chọn lại tệp.' if item else 'Chưa có ảnh riêng · Chọn ảnh từ máy để bắt đầu.'))
            preview.image=photo
            selected_title.set(('ẢNH CHÍNH' if selected_index==0 else f'Ảnh phụ {selected_index:02d}') if item else 'Chưa có album riêng')
            selected_caption.set((item.get('caption') or Path(item['path']).name) if item else 'Phòng có thể dùng ảnh loại phòng nếu đã cấu hình.')
            gallery_status.set(f'{len(images)}/20 ảnh')
            for j,w in enumerate(thumbs):
                w.configure(highlightbackground=ACCENT if j==selected_index else EDGE,highlightthickness=2 if j==selected_index else 1)
            for name,b in image_actions.items():
                enabled=bool(images) and (name!='main' or selected_index!=0) and (name!='up' or selected_index>0) and (name!='down' or selected_index<len(images)-1)
                b.configure(state='normal' if enabled else 'disabled')
        def select_image(j):
            nonlocal selected_index
            selected_index=j;show()
        def place_thumbs(force=False):
            nonlocal gallery_cols
            n=max(2,min(4,max(gallery.winfo_width(),300)//155))
            if not force and n==gallery_cols:return
            gallery_cols=n
            for col in range(4):gallery.columnconfigure(col,weight=1 if col<n else 0,uniform='photos' if col<n else '')
            for j,w in enumerate(thumbs):w.grid_forget();w.grid(row=j//n,column=j%n,sticky='nsew',padx=4,pady=4)
        def redraw(i=0):
            nonlocal selected_index
            selected_index=max(0,min(i,len(images)-1))
            for w in gallery.winfo_children():w.destroy()
            thumbs.clear()
            for j,item in enumerate(images):
                tile=tk.Frame(gallery,bg=WHITE,highlightthickness=1,highlightbackground=EDGE,cursor='hand2',padx=3,pady=3)
                well=tk.Frame(tile,bg=PANEL_TINT,height=79);well.pack(fill='x');well.pack_propagate(False)
                pic=label(well,'Không có ảnh',9,MUTED,PANEL_TINT,cursor='hand2');pic.pack(fill='both',expand=True)
                ph=photo_image(item['path'],(142,77),pic)
                if ph:pic.configure(image=ph,text='');pic.image=ph
                name=label(tile,'Ảnh chính' if j==0 else f'Ảnh phụ {j:02d}',9,ACCENT if j==0 else MUTED,bold=j==0,cursor='hand2');name.pack(fill='x',pady=(3,0))
                for widget in (tile,well,pic,name):widget.bind('<Button-1>',lambda e,j=j:select_image(j))
                thumbs.append(tile)
            place_thumbs(True);show();bind(gallery)
        def add():
            paths=filedialog.askopenfilenames(parent=view.winfo_toplevel(),filetypes=[('Ảnh','*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff')]);bad=[]
            if isinstance(paths,str):paths=view.tk.splitlist(paths)
            first=len(images)
            for raw in paths:
                if len(images)>=20:bad.append('Tối đa 20 ảnh');break
                try:
                    with Image.open(raw) as im:im.verify()
                    if not any(x['path']==raw for x in images):images.append({'path':raw,'caption':Path(raw).stem[:250],'new':True})
                except Exception:bad.append(Path(raw).name)
            redraw(min(first,len(images)-1))
            if bad:messagebox.showwarning('Ảnh chưa được thêm','\n'.join(bad),parent=view.winfo_toplevel())
        def change(d):
            if not images:return
            i=selected_index;j=0 if d=='main' else i+d
            if 0<=j<len(images):images.insert(j,images.pop(i));redraw(j)
        def remove():
            if images and messagebox.askyesno('Gỡ ảnh','Gỡ ảnh đã chọn khỏi album khi lưu? Tệp ảnh gốc không bị xóa.',parent=view.winfo_toplevel()):
                images.pop(selected_index);redraw(selected_index)
        btn(toolbar,'+ Thêm ảnh từ máy',add,True).pack(side='left')
        image_actions={}
        for key,caption,fn in [('main','Đặt ảnh chính',lambda:change('main')),('up','↑ Lên',lambda:change(-1)),('down','↓ Xuống',lambda:change(1)),('remove','Gỡ ảnh',remove)]:
            b=btn(editbar,caption,fn,danger=key=='remove');b.pack(side='left',padx=(0,5));image_actions[key]=b
        gallery.bind('<Configure>',lambda e:place_thumbs())
        def resize_preview(e):
            if abs(max(220,e.width-16)-last_preview_width)>35:show()
        photo_area.bind('<Configure>',resize_preview);redraw()
    def legacy_type_action(tid,method):
        # Existing dialogs require _chosen(); provide the exact saved type row temporarily.
        t=next((x for x in view.c.table('types') if str(x['id'])==str(tid)),None)
        if t is None:raise ValueError('Loại phòng không tồn tại.')
        before_tree,before_rows=view.tree,view.rows
        selector=ttk.Treeview(view.body);selector.insert('','end',iid=str(tid));selector.selection_set(str(tid));view.tree=selector;view.rows=[t]
        try:getattr(view,method)()
        finally:view.tree,view.rows=before_tree,before_rows;selector.destroy()
    if not rooms and existing:
        type_tools=tk.Frame(album,bg=WHITE);type_tools.pack(fill='x',pady=(0,8))
        btn(type_tools,'Quản lý ảnh dùng chung',lambda:view._safe(lambda:legacy_type_action(rid,'_manage_room_images')),True).pack(side='left')
        type_gallery=tk.Frame(album,bg=WHITE);type_gallery.pack(fill='x')
        def refresh_type_gallery():
            for w in type_gallery.winfo_children():w.destroy()
            records=view.c.room_images(rid)
            for i in range(3):type_gallery.columnconfigure(i,weight=1,uniform='typephotos')
            for i,item in enumerate(records):
                tile=card(type_gallery,padx=4,pady=4);tile.grid(row=i//3,column=i%3,sticky='nsew',padx=4,pady=4)
                well=tk.Frame(tile,bg=PANEL_TINT,height=112);well.pack(fill='x');well.pack_propagate(False)
                pic=label(well,'Không có ảnh',9,MUTED,PANEL_TINT);pic.pack(fill='both',expand=True)
                ph=photo_image(item['image_url'],(190,108),pic)
                if ph:pic.configure(image=ph,text='');pic.image=ph
                label(tile,('Ảnh '+str(i+1)),9,MUTED).pack(anchor='w',pady=3)
            if not records:label(type_gallery,'Chưa có ảnh dùng chung.',10,MUTED).grid(row=0,column=0,columnspan=3,sticky='w')
            bind(type_gallery)
        btn(type_tools,'Làm mới ảnh',lambda:view._safe(refresh_type_gallery)).pack(side='left',padx=5)
        refresh_type_gallery()
    elif not rooms:
        label(album,'Lưu loại phòng mới trước khi thêm album dùng chung.',10,MUTED).pack(anchor='w')
    price=section('Giá & tiện nghi','Giá bán theo loại phòng','Giá và tiện nghi dùng chung cho các phòng cùng loại. Các thay đổi trong mục này lưu riêng; giá cơ bản của loại phòng sửa trong mục Thông tin.')
    shared=tk.Frame(price,bg=WHITE);shared.pack(fill='x')
    def selected_type():return type_ids[vars['type'].get()] if rooms else rid
    def refresh_shared():
        for w in shared.winfo_children():w.destroy()
        tid=selected_type()
        if not tid:label(shared,'Lưu loại phòng trước để cấu hình giá theo ngày và tiện nghi.',10,MUTED).pack(anchor='w');return
        t=next((x for x in view.c.table('types') if str(x['id'])==str(tid)),None)
        if t is None:return
        header=tk.Frame(shared,bg=PANEL_TINT,padx=12,pady=10);header.pack(fill='x');pricebox=tk.Frame(header,bg=PANEL_TINT);pricebox.pack(side='left',fill='x',expand=True);label(pricebox,'GIÁ CƠ BẢN · '+str(t['name']),9,MUTED,PANEL_TINT,anchor='w').pack(fill='x');label(pricebox,money(t['price'])+' / đêm',20,ACCENT,PANEL_TINT,True,anchor='w').pack(fill='x')
        if rooms:
            def base_edit():
                v=form_dialog(view,'Giá cơ bản · '+t['name'],[('price','Giá / đêm (VND)',t['price'])])
                if v is not None and messagebox.askyesno('Xác nhận giá','Áp dụng giá mới cho tất cả phòng loại '+t['name']+'?',parent=view.winfo_toplevel()):
                    view.c.save_type(dict(t,price=v['price']),tid);refresh_shared()
            btn(header,'Sửa giá cơ bản',lambda:view._safe(base_edit)).pack(side='right')
        kinds={'weekday':'Ngày thường','weekend':'Cuối tuần','holiday':'Ngày lễ','season':'Theo mùa'}
        def rate_edit(r=None):
            r=r or {};v=form_dialog(view,'Sửa mức giá' if r else 'Thêm mức giá',[('rate_kind','Loại giá',kinds.get(r.get('rate_kind'),'Ngày thường'),list(kinds.values())),('start_date','Từ ngày (YYYY-MM-DD)',r.get('start_date',str(hotel_today()))),('end_date','Đến ngày (YYYY-MM-DD)',r.get('end_date',str(hotel_today()))),('price','Giá / đêm (VND)',r.get('price',''))])
            if v is not None:
                view.c.save_room_rate(tid,v['start_date'],v['end_date'],v['price'],next(k for k,x in kinds.items() if x==v['rate_kind']),r.get('id'));refresh_shared()
        def rate_delete(r):
            if messagebox.askyesno('Xóa mức giá','Xóa mức giá này?',parent=view.winfo_toplevel()):view.c.delete_room_rate(r['id']);refresh_shared()
        bar=tk.Frame(shared,bg=WHITE);bar.pack(fill='x',pady=(8,4));label(bar,'Bảng giá theo ngày',11,bold=True).pack(side='left');btn(bar,'+ Thêm mức giá',lambda:view._safe(rate_edit),True).pack(side='right')
        rates=view.c.room_rates(tid)
        if not rates:label(shared,'Chưa có mức giá riêng. Hệ thống dùng giá cơ bản.',9,MUTED).pack(anchor='w',pady=6)
        for r in rates:
            line=tk.Frame(shared,bg=PANEL_TINT,padx=6,pady=4);line.pack(fill='x',pady=2);label(line,f"{kinds.get(r['rate_kind'],r['rate_kind'])} · {r['start_date']} → {r['end_date']} · {money(r['price'])}",9,bg=PANEL_TINT,anchor='w',wraplength=370,justify='left').pack(side='left',fill='x',expand=True)
            btn(line,'Xóa',lambda r=r:view._safe(lambda:rate_delete(r)),danger=True).pack(side='right');btn(line,'Sửa',lambda r=r:view._safe(lambda:rate_edit(r))).pack(side='right',padx=3)
        label(shared,'Ưu tiên giá: ngày lễ > theo mùa > ngày thường/cuối tuần > giá cơ bản.',9,MUTED,wraplength=600,justify='left').pack(anchor='w',pady=5)
        amenities=[a['name'] for a in view.c.room_type_amenities(tid) if a['selected']]
        tk.Frame(shared,bg=EDGE,height=1).pack(fill='x',pady=10)
        label(shared,'Tiện nghi của loại phòng',12,bold=True).pack(anchor='w')
        label(shared,('  •  '.join(amenities) or 'Chưa khai báo'),10,wraplength=560,justify='left').pack(anchor='w',pady=(5,8))
        actions=tk.Frame(shared,bg=WHITE);actions.pack(fill='x');btn(actions,'Quản lý tiện nghi',lambda:view._safe(lambda:legacy_type_action(tid,'_manage_type_amenities'))).pack(side='left');btn(actions,'Làm mới thông tin giá & tiện nghi',lambda:view._safe(refresh_shared)).pack(side='left',padx=5);bind(shared)
    if rooms:combo.bind('<<ComboboxSelected>>',lambda _:view._safe(refresh_shared))
    refresh_shared()
    def save():
        vals={k:v.get().strip() for k,v in vars.items()};vals['description']=desc.get('1.0','end-1c').strip();copied=[]
        try:
            if rooms:
                vals['type_id']=type_ids[vals.pop('type')]
                stored=prepare_album(images,ROOT,copied)
                vals['images']=stored;view.c.save_room_presentation(vals,rid)
            else:view.c.save_inventory_type(vals,rid)
        except Exception:
            for p in copied:p.unlink(missing_ok=True)
            raise
        view.render(tab)
        messagebox.showinfo('GrandStay','Đã lưu thành công.',parent=view.winfo_toplevel())
    def snapshot():
        return ({k:v.get() for k,v in vars.items()},desc.get('1.0','end-1c'),[(x['path'],x.get('caption','')) for x in images])
    initial=snapshot()
    def cancel():
        if snapshot()!=initial and not messagebox.askyesno('Rời trang chỉnh sửa','Thông tin hoặc ảnh chưa lưu. Bạn có muốn bỏ thay đổi này?',parent=view.winfo_toplevel()):return
        view.render(tab)
    btn(footer,'Lưu phòng & album' if rooms else 'Lưu loại phòng',lambda:view._safe(save),True).pack(side='right');btn(footer,'Hủy',cancel).pack(side='right',padx=6);switch('Thông tin');bind(body)
