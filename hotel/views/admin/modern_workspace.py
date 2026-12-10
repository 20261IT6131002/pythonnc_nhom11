"""GrandStay admin desktop: room inventory, album editor, dashboard and navigation."""
from pathlib import Path
from uuid import uuid4
from decimal import Decimal
from datetime import timedelta
try:
    import customtkinter as ctk
except ImportError:
    ctk = None  # Existing V11 Tkinter workspace does not require CTk.
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageOps, ImageTk
from hotel.views.components.scrolling import scroll_panel
from hotel.views.components.widget_helpers import add_tree, choice_id, error

ROOT=Path(__file__).resolve().parents[3]
BG='#fbf7f4'; WHITE='#ffffff'; INK='#39252a'; MUTED='#755f63'; EDGE='#eadfda'; BLUE='#94273e'; DARK='#591521'; TEAL='#842237'; GREEN='#127a52'; FONT='Segoe UI'

def label(p,s='',size=11,fg=INK,bg=WHITE,bold=False,**kw):
    return tk.Label(p,text=str(s),font=(FONT,size,'bold' if bold else 'normal'),fg=fg,bg=bg,**kw)
def frame(p,bg=WHITE,**kw):return tk.Frame(p,bg=bg,**kw)
def card(p,**kw):return frame(p,highlightbackground=EDGE,highlightthickness=1,**kw)
def button(p,s,fn,primary=False,**kw):
    if ctk is None:
        return tk.Button(p, text=s, command=fn, bg=TEAL if primary else '#f8ece7', fg=WHITE if primary else DARK, activebackground='#671928' if primary else '#eeddd5', activeforeground=WHITE if primary else DARK, font=(FONT,10,'bold'), padx=12,pady=6,bd=0,cursor='hand2',**kw)
    return ctk.CTkButton(p, text=s, command=fn, width=42, height=32, corner_radius=7, fg_color=TEAL if primary else '#f8ece7', text_color=WHITE if primary else DARK, hover_color='#671928' if primary else '#eeddd5', font=(FONT,13,'bold'), **kw)
def money(v):
    try:return f'{Decimal(str(v)):,.0f} đ'.replace(',','.')
    except Exception:return str(v)
def photo(p,path,height=180):
    c=tk.Canvas(p,height=height,width=1,bg='#eaf0f5',highlightthickness=0);c.pack(fill='x')
    im=None
    if path:
        try:
            f=Path(path);f=f if f.is_absolute() else ROOT/f
            with Image.open(f) as src:im=ImageOps.exif_transpose(src).convert('RGB');im.thumbnail((1600,1600))
        except (OSError,ValueError):pass
    def resize(e):
        c.delete('all')
        if im is None:c.create_text(e.width//2,e.height//2,text='Chưa có ảnh',fill=MUTED,font=(FONT,10))
        else:
            c.image=ImageTk.PhotoImage(ImageOps.fit(im,(max(1,e.width),max(1,e.height))),master=c)
            c.create_image(0,0,image=c.image,anchor='nw')
    c.bind('<Configure>',resize);return c

def admin_sidebar(view,app,allowed_tabs):
    from hotel.views.admin.admin_workspace import GROUPS
    left=frame(view,DARK,width=220);left.pack(side='left',fill='y');left.pack_propagate(False)
    brand=frame(left,DARK,padx=16,pady=18);brand.pack(fill='x');label(brand,'GrandStay',22,WHITE,DARK,True).pack(anchor='w');label(brand,'QUẢN TRỊ KHÁCH SẠN',9,'#f1cbb0',DARK,True).pack(anchor='w',pady=4)
    label(left,'ADMIN WORKSPACE',9,'#f1cbb0',DARK,True,pady=12).pack(side='bottom')
    body=scroll_panel(left,DARK);buttons={};groups={};parents={}
    class Nav(ctk.CTkButton):
        def __init__(self,p,caption,callback):
            super().__init__(p,text=caption,command=callback,anchor='w',width=40,height=32,
                             font=(FONT,13),corner_radius=7,border_spacing=10)
            self.set_selected(False)
        def set_selected(self,active):
            self.configure(fg_color='#f7e7d2' if active else DARK,
                           text_color=DARK if active else WHITE,
                           hover_color='#ecd4be' if active else '#762436')
    def show_group(name):
        for key,(head,child) in groups.items():
            if key==name:
                child.pack(fill='x',after=head);head.configure(text='▾  '+key,fg_color='#782739')
            else:child.pack_forget();head.configure(text='▸  '+key,fg_color=DARK)
    for name,items in GROUPS:
        items=[(k,s) for k,s in items if k in allowed_tabs]
        if not items:continue
        if len(items)==1:
            key,caption=items[0];b=Nav(body,caption,lambda k=key:view._on_nav(k));b.pack(fill='x',padx=8,pady=2);buttons[key]=b;continue
        head=Nav(body,'▸  '+name,lambda n=name:show_group(None if groups[n][1].winfo_manager() else n));head.pack(fill='x',padx=8,pady=2);child=frame(body,DARK);groups[name]=(head,child)
        for key,caption in items:
            b=Nav(child,'   '+caption,lambda k=key:view._on_nav(k));b.pack(fill='x',padx=8,pady=1);buttons[key]=b;parents[key]=name
    view._admin_nav_sync=lambda tab:show_group(parents.get(tab));return buttons

def admin_dashboard(view):
    from hotel.models.common import hotel_today
    from hotel.views.admin.admin_workspace import open_bookings
    s=view.c.admin_overview();body=scroll_panel(view.body,BG)
    top=frame(body,BG);top.pack(fill='x',pady=(0,10));label(top,hotel_today().strftime('%d/%m/%Y'),11,MUTED,BG).pack(side='left');button(top,'Làm mới',lambda:view.render('dashboard')).pack(side='right');button(top,'Đối soát online ('+str(s['payment_queue'])+')',lambda:view._safe(view._review_online_payment),True).pack(side='right',padx=8)
    kpi=frame(body,BG);kpi.pack(fill='x');entries=[('THỰC THU HÔM NAY',s['net'],'reports'),('TỶ LỆ LẤP ĐẦY',s['occupancy'],'calendar'),('PHÒNG CÓ KHÁCH',s['occupied'],'staying'),('PHÒNG KINH DOANH',s['rooms'],'rooms')]
    for i,(name,val,tab) in enumerate(entries):
        box=card(kpi,padx=14,pady=12);box.grid(row=0,column=i,sticky='nsew',padx=4,pady=3);kpi.columnconfigure(i,weight=1,uniform='kpi');label(box,name,9,MUTED,bold=True).pack(anchor='w');label(box,val,19,TEAL,bold=True,wraplength=160,justify='left').pack(anchor='w',pady=8);button(box,'Chi tiết →',lambda t=tab:view._on_nav(t)).pack(anchor='w')
    mid=frame(body,BG);mid.pack(fill='x',pady=12);mid.columnconfigure(0,weight=3);mid.columnconfigure(1,weight=2)
    chart=card(mid,padx=14,pady=14);chart.grid(row=0,column=0,sticky='nsew',padx=(4,6));label(chart,'Dòng tiền 30 ngày',16,bold=True).pack(anchor='w');label(chart,'Thực thu = thu thanh toán + tiền đặt cọc',10,MUTED).pack(anchor='w',pady=5)
    try:
        from hotel.views.admin.dashboard import period_series
        from hotel.services.admin_reports import chart as chart_spec
        from hotel.views.components.report_chart import ReportChart
        end=hotel_today();start=end-timedelta(days=29);rep=view.c.comprehensive_financial_report(start.isoformat(),end.isoformat());names,values=period_series(rep['chart_data']['daily_net'],start,end);ReportChart(chart,chart_spec('Thực thu',names,values,'đ','line')).pack(fill='x')
    except Exception:
        label(chart,'Chưa tải được biểu đồ. Xem báo cáo tài chính để kiểm tra dữ liệu.',10,MUTED,wraplength=350,justify='left').pack(anchor='w',pady=12)
    button(chart,'Mở báo cáo tài chính',lambda:view._on_nav('reports')).pack(anchor='w',pady=6)
    queue=card(mid,padx=14,pady=14);queue.grid(row=0,column=1,sticky='nsew',padx=(6,4));label(queue,'Công việc hôm nay',16,bold=True).pack(anchor='w')
    for title,v,key in [('Chờ nhận phòng',s['arrivals'],'arrivals'),('Đến hạn trả phòng',s['departures'],'departures'),('Chờ xác nhận',s['pending'],'pending')]:
        item=frame(queue,'#f1f6f7',padx=10,pady=9);item.pack(fill='x',pady=5);label(item,title,10,MUTED,'#f1f6f7').pack(side='left');button(item,str(v)+'  →',lambda k=key:open_bookings(view,k)).pack(side='right')
    recent=card(body,padx=14,pady=14);recent.pack(fill='x',padx=4,pady=(0,10));head=frame(recent);head.pack(fill='x');label(head,'Đặt phòng gần đây',16,bold=True).pack(side='left');button(head,'Xem tất cả',lambda:open_bookings(view,'all')).pack(side='right');add_tree(recent,[('code','Mã đặt',140),('customer','Khách hàng',180),('room','Phòng',85),('status','Trạng thái',135)],s['recent'],height=5)

def room_inventory(view):
    all_rows=view.c.table('rooms');panel=card(view.body,padx=14,pady=12);panel.pack(fill='both',expand=True)
    top=frame(panel);top.pack(fill='x');label(top,'Danh mục phòng',17,bold=True).pack(side='left');button(top,'+ Thêm phòng mới',lambda:view._safe(lambda:room_editor(view,False)),True).pack(side='right')
    filters=frame(panel);filters.pack(fill='x',pady=12);query=tk.StringVar();state=tk.StringVar(value='Tất cả');label(filters,'Tìm phòng',10,MUTED).pack(side='left');ttk.Entry(filters,textvariable=query,width=24).pack(side='left',padx=6);ttk.Combobox(filters,textvariable=state,values=['Tất cả','Hoạt động','Ngừng bán'],state='readonly',width=14).pack(side='left');button(filters,'Làm mới',lambda:view.render('rooms')).pack(side='right');count=label(filters,'',10,MUTED);count.pack(side='right',padx=8)
    split=frame(panel);split.pack(fill='both',expand=True);left=frame(split);left.pack(side='left',fill='both',expand=True);right_shell=card(split,width=270);right_shell.pack(side='right',fill='y',padx=(12,0));right_shell.pack_propagate(False);right=scroll_panel(right_shell,WHITE);right.configure(padx=10,pady=10)
    label(right,'Thông tin phòng',15,bold=True).pack(anchor='w');preview=frame(right);preview.pack(fill='x',pady=10);info=label(right,'Chọn một phòng',11,wraplength=230,justify='left');info.pack(anchor='w')
    def action(fn):return lambda:view._safe(fn)
    for name,fn,primary in [('Sửa phòng / album ảnh',lambda:room_editor(view,True),True),('Ảnh dùng chung loại phòng',view._manage_room_images,False),('Tiện nghi loại phòng',view._manage_type_amenities,False),('Xem ảnh phòng',view._preview_room_image,False),('Mở / ngừng bán',lambda:view._toggle('room'),False),('Sơ đồ phòng',view._room_map_page,False)]:button(right,name,action(fn),primary).pack(fill='x',pady=3)
    def show(*_):
        for w in preview.winfo_children():w.destroy()
        try:r=view._chosen()
        except (ValueError,StopIteration):photo(preview,None,120);info.configure(text='Chọn một phòng');return
        photo(preview,r.get('image_path'),130);info.configure(text=f"Phòng {r['number']} · {r['type']}\nTầng {r['floor']}  |  {money(r['price'])}/đêm")
    def draw(*_):
        needle=query.get().strip().casefold();st=state.get();view.rows=[r for r in all_rows if needle in (str(r['number'])+' '+str(r['type'])).casefold() and (st=='Tất cả' or (st=='Hoạt động')==bool(r['active']))]
        for w in left.winfo_children():w.destroy()
        view.tree=add_tree(left,[('number','Số phòng',75),('type','Loại phòng',130),('floor','Tầng',60),('price','Giá/đêm (VND)',130),('active','Hoạt động',95)],view.rows,height=10);view.tree.bind('<<TreeviewSelect>>',show);view.tree.bind('<Double-1>',lambda e:view._safe(lambda:room_editor(view,True)));count.configure(text=f'{len(view.rows)} phòng');show()
    query.trace_add('write',draw);state.trace_add('write',draw);draw()

def room_editor(view,edit):
    try:
        row=view._chosen() if edit else {};rid=row.get('id');old=view.c.room_presentation(rid) if edit else {};choices=view._type_options()
        if not choices:raise ValueError('Hãy thêm loại phòng trước.')
    except Exception as exc:error(view,exc);return
    view._push_current_page();view._current_page_callback=lambda:view.render('rooms')
    for w in view.body.winfo_children():w.destroy()
    head=frame(view.body,BG);head.pack(fill='x',pady=(0,10));button(head,'← Danh sách phòng',lambda:view.render('rooms')).pack(side='left');label(head,'Sửa thông tin phòng' if edit else 'Thêm phòng mới',21,INK,BG,True).pack(side='left',padx=12)
    footer=card(view.body,padx=12,pady=8);footer.pack(side='bottom',fill='x');status=label(footer,'Chưa lưu thay đổi',10,MUTED,wraplength=390,justify='left');status.pack(side='left')
    body=scroll_panel(view.body,BG);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2)
    left=frame(body,BG);left.grid(row=0,column=0,sticky='nsew',padx=(0,10));right=card(body,padx=14,pady=14);right.grid(row=0,column=1,sticky='new')
    album=card(left,padx=16,pady=14);album.pack(fill='x',pady=(0,10));title=frame(album);title.pack(fill='x');label(title,'01  Hình ảnh phòng',16,bold=True).pack(side='left');counter=label(title,'',10,MUTED);counter.pack(side='right')
    label(album,'Chọn ảnh JPG, PNG, WEBP, BMP hoặc TIFF. Ảnh đầu tiên dùng làm ảnh chính.',10,MUTED,wraplength=440,justify='left').pack(anchor='w',pady=(5,8))
    images=[dict(x) for x in old.get('images',[])];tools=frame(album);tools.pack(fill='x');listing=tk.Listbox(album,height=5,font=(FONT,10),selectmode='browse',exportselection=False,bd=0,highlightthickness=1,highlightbackground=EDGE);listing.pack(fill='x',pady=8)
    preview=frame(right);preview.pack(fill='x');label(right,'Ảnh chính hiển thị cho khách',10,MUTED).pack(anchor='w',pady=7);selected_preview=frame(right);selected_preview.pack(fill='x');caption=label(right,'',10,MUTED,wraplength=245,justify='left');caption.pack(anchor='w',pady=5)
    def refresh_preview(*_):
        for w in selected_preview.winfo_children():w.destroy()
        selected=listing.curselection();idx=selected[0] if selected else None
        if idx is not None and idx<len(images):
            photo(selected_preview,images[idx]['path'],130);caption.configure(text=images[idx].get('caption',''))
        else:caption.configure(text='Chọn ảnh trong danh sách để xem trước.')
    def redraw(index=0):
        listing.delete(0,'end')
        for i,item in enumerate(images):listing.insert('end',('★ Ảnh chính  ·  ' if i==0 else f'{i+1:02d}  ·  ')+(item.get('caption') or Path(item['path']).name))
        if images:idx=max(0,min(index,len(images)-1));listing.selection_set(idx);listing.see(idx)
        for w in preview.winfo_children():w.destroy()
        photo(preview,images[0]['path'] if images else row.get('image_path'),180);counter.configure(text=f'{len(images)}/20 ảnh');refresh_preview()
    def add():
        paths=filedialog.askopenfilenames(parent=view.winfo_toplevel(),title='Chọn một hoặc nhiều ảnh phòng',filetypes=[('Tất cả tệp','*.*'),('Ảnh JPG, PNG, WEBP','*.jpg *.jpeg *.png *.webp'),('Ảnh BMP, TIFF','*.bmp *.tif *.tiff')])
        if not paths:return
        if isinstance(paths,str):paths=view.tk.splitlist(paths)
        added=0;failed=[]
        for raw in paths:
            path=Path(raw)
            if len(images)>=20:failed.append('Đã đạt giới hạn 20 ảnh.');break
            try:
                with Image.open(path) as src:src.verify()
                with Image.open(path) as src:src.load()
                if any(str(item['path'])==str(path) for item in images):continue
                images.append({'path':str(path),'caption':path.stem[:250],'new':True});added+=1
            except Exception as exc:failed.append(f'{path.name}: {exc}')
        redraw(len(images)-1);status.configure(text=f'Đã chọn {added} ảnh. Bấm Lưu phòng để lưu vào hệ thống.',fg=GREEN if added else MUTED)
        if failed:messagebox.showwarning('Một số ảnh chưa được thêm','\n'.join(failed[:6]),parent=view.winfo_toplevel())
    def primary():
        if listing.curselection():images.insert(0,images.pop(listing.curselection()[0]));redraw();status.configure(text='Đã chọn ảnh chính · chưa lưu',fg=MUTED)
    def remove():
        if listing.curselection():idx=listing.curselection()[0];images.pop(idx);redraw(idx);status.configure(text='Đã gỡ ảnh khỏi album · chưa lưu',fg=MUTED)
    def move(delta):
        if not listing.curselection():return
        i=listing.curselection()[0];j=i+delta
        if 0<=j<len(images):images[i],images[j]=images[j],images[i];redraw(j)
    button(tools,'+ Chọn ảnh từ máy',add,True).pack(side='left');button(tools,'Đặt ảnh chính',primary).pack(side='left',padx=6);button(tools,'Gỡ ảnh',remove).pack(side='left')
    order=frame(album);order.pack(fill='x');button(order,'↑ Lên',lambda:move(-1)).pack(side='left');button(order,'↓ Xuống',lambda:move(1)).pack(side='left',padx=5)
    listing.bind('<<ListboxSelect>>',refresh_preview)
    form=card(left,padx=16,pady=14);form.pack(fill='x');label(form,'02  Thông tin phòng',16,bold=True).pack(anchor='w',pady=(0,8));default=next((x for x in choices if x.startswith(str(old.get('type_id'))+' - ')),choices[0]);vars={k:tk.StringVar(value=str(v)) for k,v in [('number',old.get('number','')),('type_id',default),('floor',old.get('floor',1)),('view_label',old.get('view_label',''))]}
    fields=frame(form);fields.pack(fill='x')
    for i,(k,title) in enumerate([('number','Số phòng *'),('type_id','Loại phòng *'),('floor','Tầng *'),('view_label','Hướng nhìn')]):
        cell=frame(fields);cell.grid(row=i//2,column=i%2,sticky='ew',padx=5,pady=6);fields.columnconfigure(i%2,weight=1,uniform='form');label(cell,title,10,MUTED,bold=True).pack(anchor='w',pady=(0,5));w=ttk.Combobox(cell,textvariable=vars[k],values=choices,state='readonly',width=17) if k=='type_id' else ttk.Entry(cell,textvariable=vars[k],state='readonly' if k=='number' and edit else 'normal',width=17);w.pack(fill='x',ipady=3)
    label(form,'Mô tả phòng',10,MUTED,bold=True).pack(anchor='w',pady=(8,4));desc=tk.Text(form,height=5,wrap='word',font=(FONT,11),bd=1,relief='solid');desc.pack(fill='x');desc.insert('1.0',old.get('description',''))
    def save():
        copied=[]
        try:
            vals={k:v.get().strip() for k,v in vars.items()};vals['type_id']=choice_id(vals['type_id']);vals['description']=desc.get('1.0','end-1c').strip()
            if not edit and not images:raise ValueError('Vui lòng chọn ít nhất một ảnh cho phòng mới.')
            if not vals['number']:raise ValueError('Vui lòng nhập số phòng.')
            folder=ROOT/'output'/'room_images';folder.mkdir(parents=True,exist_ok=True);stored=[]
            for item in images:
                if item.get('new'):
                    dest=folder/(uuid4().hex+'.jpg');copied.append(dest)
                    with Image.open(item['path']) as src:
                        im=ImageOps.exif_transpose(src).convert('RGB');im.thumbnail((2400,2400),Image.Resampling.LANCZOS);im.save(dest,'JPEG',quality=90)
                    stored.append({'path':dest.relative_to(ROOT).as_posix(),'caption':item.get('caption','')})
                else:stored.append({'path':item['path'],'caption':item.get('caption','')})
            vals['images']=stored;view.c.save_room_presentation(vals,rid)
        except Exception as exc:
            for f in copied:f.unlink(missing_ok=True)
            status.configure(text=str(exc),fg='#b42318');error(view,exc);return
        view.render('rooms');messagebox.showinfo('GrandStay','Đã lưu phòng và album ảnh thành công.',parent=view.winfo_toplevel())
    button(order,'Lưu phòng & album ảnh',save,True).pack(side='right')
    button(footer,'Lưu phòng & album ảnh',save,True).pack(side='right');button(footer,'Hủy',lambda:view.render('rooms')).pack(side='right',padx=6);redraw()
