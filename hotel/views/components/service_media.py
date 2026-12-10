"""Shared service album and presentation dialog for customers and staff."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageTk, ImageOps
from hotel.views.customer.theme import BACKGROUND, WHITE, EDGE, MUTED, NAVY, DEEP, FONT
from hotel.views.components.widget_helpers import center_dialog


def service_picture(parent, controller, service, height=150, *, photo_id=None, public=True, width=1):
    canvas = tk.Canvas(parent, bg='#f6efee', height=height, width=width, bd=0, highlightthickness=0)
    im = None; caption = 'Chưa có ảnh dịch vụ'
    ids = service.get('photo_ids') or []
    if photo_id is None and ids: photo_id = ids[0]
    if photo_id is not None:
        try:
            with Image.open(BytesIO(controller.service_photo(service['id'], photo_id, public=public))) as src:
                im = src.convert('RGB')
        except Exception:
            caption = 'Không tải được ảnh dịch vụ'
    def fit(event):
        canvas.delete('all')
        if im is not None:
            canvas.image = ImageTk.PhotoImage(ImageOps.fit(im,(max(1,event.width),max(1,event.height))),master=canvas)
            canvas.create_image(0,0,image=canvas.image,anchor='nw')
        else: canvas.create_text(event.width/2,event.height/2,text=caption,fill=MUTED,font=(FONT,10),width=max(20,event.width-12))
    canvas.bind('<Configure>',fit)
    return canvas


def album(parent, controller, service, *, public=True, height=245):
    holder=tk.Frame(parent,bg=WHITE); holder.pack(fill='x')
    ids=service.get('photo_ids') or []
    main=tk.Frame(holder,bg=WHITE);main.pack(fill='x')
    def choose(pid=None):
        for child in main.winfo_children():child.destroy()
        service_picture(main,controller,service,height,photo_id=pid,public=public).pack(fill='x')
    choose()
    if len(ids)>1:
        thumbs=tk.Frame(holder,bg=WHITE);thumbs.pack(fill='x',pady=5)
        for i,pid in enumerate(ids):
            thumbs.columnconfigure(i,weight=1,uniform='photo')
            w=service_picture(thumbs,controller,service,60,photo_id=pid,public=public)
            w.grid(row=0,column=i,sticky='ew',padx=2);w.configure(cursor='hand2');w.bind('<Button-1>',lambda e,pid=pid:choose(pid))
    return holder


def presentation_dialog(parent, controller, service, *, edit=False):
    d=tk.Toplevel(parent);d.title(('Chỉnh sửa ảnh & chi tiết – ' if edit else 'Chi tiết – ')+service['name']);d.transient(parent.winfo_toplevel());d.configure(bg=BACKGROUND)
    d.geometry('860x590');d.minsize(620,420)
    outer=tk.Frame(d,bg=BACKGROUND,padx=14,pady=12);outer.pack(fill='both',expand=True)
    tk.Label(outer,text=service['name'],font=('Georgia',20),bg=BACKGROUND,fg=NAVY).pack(anchor='w')
    tk.Label(outer,text=f"{service.get('category','')}  •  {service.get('price_label','')} / {service.get('unit','')}  •  {'Cần đặt lịch' if service.get('requires_schedule') else 'Không giới hạn suất theo lịch'}",bg=BACKGROUND,fg=DEEP,font=(FONT,10),wraplength=750,justify='left').pack(anchor='w',pady=(3,8))
    buttons=ttk.Frame(outer);buttons.pack(side='bottom',fill='x',pady=(8,0))
    pane=tk.Frame(outer,bg=BACKGROUND);pane.pack(fill='both',expand=True)
    pane.columnconfigure(0,weight=1,uniform='service');pane.columnconfigure(1,weight=1,uniform='service');pane.rowconfigure(0,weight=1)
    left=tk.Frame(pane,bg=WHITE,padx=8,pady=8);left.grid(row=0,column=0,sticky='nsew',padx=(0,8));right=tk.Frame(pane,bg=WHITE,padx=10,pady=8);right.grid(row=0,column=1,sticky='nsew')
    photos=list(service.get('photo_ids') or []); result=False
    if edit:
        tk.Label(left,text='Album ảnh · tối đa 6 ảnh (ảnh đầu là ảnh bìa)',bg=WHITE,fg=NAVY,font=(FONT,10,'bold'),wraplength=340).pack(anchor='w')
        preview=tk.Label(left,bg='#f6efee',height=1);preview.pack(fill='both',expand=True,pady=5)
        lb=tk.Listbox(left,height=5,exportselection=False);lb.pack(fill='x')
        def refresh(index=0):
            lb.delete(0,'end')
            for i,p in enumerate(photos):lb.insert('end',f"{i+1}. {'Ảnh đã lưu' if isinstance(p,int) else 'Ảnh mới'}"+(' · Ảnh bìa' if i==0 else ''))
            if photos:lb.selection_set(min(index,len(photos)-1))
            show()
        def show(_=None):
            sel=lb.curselection();preview.configure(image='',text='Chưa có ảnh');preview.image=None
            if not sel:return
            try:
                p=photos[sel[0]];raw=controller.service_photo(service['id'],p,public=False) if isinstance(p,int) else p
                with Image.open(BytesIO(raw)) as src:
                    im=ImageOps.exif_transpose(src).convert('RGB');im.thumbnail((330,200))
                preview.image=ImageTk.PhotoImage(im,master=preview);preview.configure(image=preview.image,text='')
            except Exception as exc:preview.configure(text=str(exc)[:120])
        def add():
            from hotel.services.service_presentation import clean_photo
            paths=filedialog.askopenfilenames(parent=d,filetypes=[('Ảnh','*.jpg *.jpeg *.png *.webp')]);
            try:
                if len(photos)+len(paths)>6:raise ValueError('Tối đa 6 ảnh.')
                new=[]
                for path in paths:
                    if Path(path).stat().st_size>15*1024*1024:raise ValueError('Ảnh tối đa 15 MB.')
                    new.append(clean_photo(Path(path).read_bytes()))
                photos.extend(new);refresh(len(photos)-1)
            except Exception as exc:messagebox.showerror('GrandStay',str(exc),parent=d)
        def remove():
            if lb.curselection():i=lb.curselection()[0];photos.pop(i);refresh(i)
        def cover():
            if lb.curselection():photos.insert(0,photos.pop(lb.curselection()[0]));refresh()
        row=ttk.Frame(left);row.pack(fill='x',pady=5)
        for name,fn in [('Thêm ảnh',add),('Đặt ảnh bìa',cover),('Bỏ ảnh',remove)]:ttk.Button(row,text=name,command=fn).pack(side='left',padx=2)
        lb.bind('<<ListboxSelect>>',show);refresh()
    else:
        album(left,controller,service,public=False,height=215)
        tk.Label(left,text=f"Thời lượng: {service.get('duration_minutes','—')} phút · Sức chứa lịch: {service.get('slot_capacity','—')}" if service.get('requires_schedule') else 'Không giới hạn suất theo lịch',bg=WHITE,fg=MUTED,wraplength=320).pack(anchor='w')
    fields={}
    for key,label,lines in [('content','Nội dung chi tiết',5),('location','Địa điểm phục vụ',1),('hours','Giờ phục vụ',1),('conditions','Điều kiện sử dụng',4)]:
        tk.Label(right,text=label,bg=WHITE,fg=NAVY,font=(FONT,10,'bold')).pack(anchor='w',pady=(4,2))
        w=tk.Text(right,height=lines,width=1,wrap='word',font=(FONT,10),relief='solid',bd=1);w.pack(fill='x',expand=lines>1);w.insert('1.0',service.get(key) or (service.get('description','') if key=='content' else ''));fields[key]=w
        if not edit:w.configure(state='disabled')
    def save():
        nonlocal result
        try:controller.save_service_presentation(service['id'],{k:w.get('1.0','end-1c') for k,w in fields.items()},photos)
        except Exception as exc:messagebox.showerror('GrandStay',str(exc),parent=d);return
        result=True;d.destroy()
    ttk.Button(buttons,text='Đóng' if not edit else 'Hủy',command=d.destroy).pack(side='right',padx=5)
    if edit:ttk.Button(buttons,text='Lưu ảnh & chi tiết',command=save,style='Accent.TButton').pack(side='right')
    center_dialog(d,860,590);d.grab_set();d.wait_window();return result
