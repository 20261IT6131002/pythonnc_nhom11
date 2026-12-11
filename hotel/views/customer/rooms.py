from __future__ import annotations
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from PIL import Image, ImageOps, ImageTk
from hotel.views.customer.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT, INK, MUTED, NAVY, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, hotel_art, rounded_field, solid_button, text)
from hotel.views.components.widget_helpers import (add_tree, choice_id, booking_date_entry, refresh_booking_dates, error, form_dialog, success)


class CustomerRoomsMixin:
    def _highlight_room_card(self, card):
        card.configure(highlightthickness=2)

        def hover(event):
            x = event.x_root - card.winfo_rootx()
            y = event.y_root - card.winfo_rooty()
            inside = 0 <= x < card.winfo_width() and 0 <= y < card.winfo_height()
            card.configure(highlightbackground=GOLD if inside else EDGE)

        def bind(widget):
            widget.bind('<Enter>', hover, add='+')
            widget.bind('<Leave>', hover, add='+')
            for child in widget.winfo_children():
                bind(child)
        bind(card)

    def _room_picture(self, parent, room, height):
        image_path = room.get('image_path')
        if image_path:
            path = Path(image_path)
            if not path.is_absolute():
                path = Path(__file__).resolve().parents[3] / path
            try:
                with Image.open(path) as source:
                    img = source.convert('RGB')
                canvas = tk.Canvas(parent, width=1, height=height, bg=BACKGROUND,
                                   highlightthickness=0, bd=0)
                canvas.pack(fill='both', expand=True)
                picture = canvas.create_image(0, 0, anchor='nw')

                def fit(event):
                    cropped = ImageOps.fit(img, (max(1, event.width), max(1, event.height)), Image.Resampling.LANCZOS)
                    canvas.photo = ImageTk.PhotoImage(cropped, master=canvas)
                    canvas.itemconfigure(picture, image=canvas.photo)

                canvas.bind('<Configure>', fit)
                return
            except (OSError, ValueError):
                pass
        art = tk.Canvas(parent, width=1, height=height, bg='#f5eeec', highlightthickness=0)
        art.pack(fill='both', expand=True)
        art.bind('<Configure>', lambda event: (art.delete('all'), art.create_text(event.width/2, event.height/2, text='Chưa có ảnh phòng', fill=MUTED, font=(FONT, 10), width=max(20, event.width-15))))

    def show_catalog(self):
        self._render_room_list('catalog')

    def show_rooms(self):
        self._render_room_list('search')

    def _return_room_list(self):
        self._render_room_list(getattr(self, '_room_mode', 'search'), restore=True)

    def _render_room_list(self, mode, restore=False):
        if mode == 'catalog':
            from hotel.views.customer.catalog_ui import render_catalog
            return render_catalog(self, restore=restore)
        self._room_detail_open = False
        self._room_mode = mode
        old_snapshot = getattr(self, '_search_snapshot', None)
        old_selection = getattr(self, '_selected_rooms', {}) if restore else {}
        old_filters = getattr(self, '_room_filter_state', {}) if restore else {}
        self._remember_page('rooms')
        self._clear()
        content = tk.Frame(self.content, bg=BACKGROUND, padx=36, pady=24)
        content.pack(fill='x')
        heading = 'Danh sách phòng GrandStay Hotel' if mode == 'catalog' else 'Kết quả tìm kiếm phòng trống'
        text(content, 'KHÁM PHÁ TOÀN BỘ PHÒNG NGHỈ' if mode == 'catalog' else 'TÌM PHÒNG',10,GOLD,BACKGROUND,'bold').pack(anchor='w')
        tk.Label(content,text=heading,font=('Georgia',25),fg=NAVY,bg=BACKGROUND).pack(anchor='w',pady=(4,6))
        text(content,'Xem cả phòng đã đặt theo ngày lưu trú đã chọn.' if mode=='catalog' else 'Chọn một hoặc nhiều phòng phù hợp với số khách.',10,MUTED,BACKGROUND).pack(anchor='w',pady=(0,14))
        refresh = self.show_catalog if mode == 'catalog' else self.show_rooms
        try:
            self._search_form(content, on_search=refresh, button_title='Cập nhật lịch' if mode=='catalog' else 'Tìm phòng trống →', manual=True)
            type_id = next((t['id'] for t in self.c.public_types() if t['name']==self.type_name.get()),None)
            guests = int(self.guests.get())
            if not 1 <= guests <= 30: raise ValueError('Số khách phải từ 1 đến 30.')
            rooms = self.c.public_room_catalog(self.start.get(),self.end.get(),room_type_id=type_id)
            self._search_snapshot=(self.start.get(),self.end.get(),self.guests.get(),self.type_name.get())
            nights=(date.fromisoformat(self.end.get())-date.fromisoformat(self.start.get())).days
        except Exception as exc:
            text(content,str(exc),11,MUTED,BACKGROUND,wraplength=760).pack(anchor='w',pady=16)
            self._footer();return
        self._room_records=rooms
        self._selected_rooms={r['id']:r for r in rooms if old_snapshot==self._search_snapshot and r['id'] in old_selection and r['bookable']}
        self._room_checks={}
        self._selection_label=tk.StringVar(value='Chưa chọn phòng')
        tools=tk.Frame(content,bg=WHITE,padx=12,pady=9,highlightbackground=EDGE,highlightthickness=1);tools.pack(fill='x',pady=(14,10))
        tk.Label(tools,textvariable=self._selection_label,bg=WHITE,fg=NAVY,font=(FONT,10,'bold')).pack(side='left')
        self._selection_button=solid_button(tools,'Tiếp tục đặt phòng →',self._book_selected_rooms);self._selection_button.pack(side='right')
        self._update_selection()
        layout=tk.Frame(content,bg=BACKGROUND);layout.pack(fill='x')
        if mode=='search':
            filters=tk.Frame(layout,bg=WHITE,padx=14,pady=14,width=195,highlightbackground=EDGE,highlightthickness=1);filters.pack(side='left',anchor='n',padx=(0,12))
            results=tk.Frame(layout,bg=BACKGROUND);results.pack(side='left',fill='both',expand=True)
        else:
            filters=tk.Frame(layout,bg=WHITE,padx=12,pady=12,highlightbackground=EDGE,highlightthickness=1);filters.pack(fill='x',pady=(0,12))
            results=tk.Frame(layout,bg=BACKGROUND);results.pack(fill='x')
        text(filters,'Bộ lọc tìm kiếm',12,NAVY,WHITE,'bold').pack(anchor='w',pady=(0,9))
        filter_row=tk.Frame(filters,bg=WHITE);filter_row.pack(fill='x')
        only_free=tk.BooleanVar(value=mode=='search' or old_filters.get('free',False))
        single=tk.BooleanVar(value=old_filters.get('single',False))
        budget=tk.StringVar(value=old_filters.get('budget','Mọi mức giá'))
        sort=tk.StringVar(value=old_filters.get('sort','Giá thấp trước'))
        amenity=tk.StringVar(value=old_filters.get('amenity','Tất cả tiện nghi'))
        kind=tk.StringVar(value=old_filters.get('kind','Tất cả'))
        options=[('Hạng phòng',kind,['Tất cả']+sorted({r['type'] for r in rooms})),('Mức giá mỗi đêm',budget,['Mọi mức giá','Dưới 500.000đ','500.000–1.000.000đ','Trên 1.000.000đ']),('Tiện nghi',amenity,['Tất cả tiện nghi']+sorted({x for r in rooms for x in r.get('amenities',[])})),('Sắp xếp',sort,['Giá thấp trước','Giá cao trước','Sức chứa lớn trước'])]
        for i,(title,var,values) in enumerate(options):
            cell=tk.Frame(filter_row,bg=WHITE)
            if mode=='catalog':
                cell.grid(row=0,column=i,sticky='ew',padx=5);filter_row.columnconfigure(i,weight=1,uniform='filters')
            else: cell.pack(fill='x',pady=(0,10))
            text(cell,title,10,NAVY,WHITE,'bold').pack(anchor='w',pady=(0,5))
            if var.get() not in values:var.set(values[0])
            ttk.Combobox(cell,textvariable=var,values=values,state='readonly',width=17).pack(fill='x',ipady=3)
        checks=tk.Frame(filters,bg=WHITE);checks.pack(fill='x',pady=(8,0))
        if mode=='catalog':ttk.Checkbutton(checks,text='Chỉ xem phòng còn trống',variable=only_free).pack(anchor='w')
        ttk.Checkbutton(checks,text='Đủ chỗ cho cả nhóm',variable=single).pack(anchor='w')
        def reset():
            only_free.set(mode=='search');single.set(False);budget.set('Mọi mức giá');sort.set('Giá thấp trước');amenity.set('Tất cả tiện nghi');kind.set('Tất cả')
        solid_button(filters,'Đặt lại',reset,light=True).pack(anchor='w',pady=(8,0))
        top=tk.Frame(results,bg=WHITE,padx=12,pady=10,highlightbackground=EDGE,highlightthickness=1);top.pack(fill='x',pady=(0,10))
        count=tk.Label(top,text='',font=('Georgia',16),fg=NAVY,bg=WHITE);count.pack(anchor='w')
        text(top,f'{nights} đêm · {guests} khách · Giá dự kiến',10,MUTED,WHITE).pack(anchor='w')
        cards=tk.Frame(results,bg=BACKGROUND);cards.pack(fill='x')
        def draw(*_):
            for w in cards.winfo_children():w.destroy()
            visible=[]
            for room in rooms:
                price=room['nightly_price']
                if only_free.get() and not room['bookable']:continue
                if single.get() and room['capacity']<guests:continue
                if kind.get()!='Tất cả' and room['type']!=kind.get():continue
                if amenity.get()!='Tất cả tiện nghi' and amenity.get() not in room.get('amenities',[]):continue
                if budget.get()=='Dưới 500.000đ' and price>=500000:continue
                if budget.get()=='500.000–1.000.000đ' and not 500000<=price<=1000000:continue
                if budget.get()=='Trên 1.000.000đ' and price<=1000000:continue
                visible.append(room)
            if single.get():self._selected_rooms={r['id']:r for r in visible if r['id'] in self._selected_rooms}
            self._update_selection()
            self._room_filter_state=dict(free=only_free.get(),single=single.get(),budget=budget.get(),sort=sort.get(),amenity=amenity.get(),kind=kind.get())
            visible.sort(key=lambda r:r['capacity'] if sort.get()=='Sức chứa lớn trước' else r['nightly_price'],reverse=sort.get()!='Giá thấp trước')
            count.configure(text=f"{len(visible)} phòng · {sum(r['bookable'] for r in visible)} còn trống")
            self._room_checks={}
            if not visible:text(cards,'Không có phòng phù hợp với bộ lọc.',11,MUTED,BACKGROUND).pack(pady=24);return
            if mode=='catalog':
                for i in range(3):cards.columnconfigure(i,weight=1,uniform='rooms')
            else:cards.columnconfigure(0,weight=1)
            for i,room in enumerate(visible):self._room_card(cards,room,i,grid_mode=mode=='catalog')
        traces=[(v,v.trace_add('write',draw)) for v in (only_free,single,budget,sort,amenity,kind)]
        def cleanup(event):
            if event.widget is cards:
                for var,token in traces:var.trace_remove('write',token)
        cards.bind('<Destroy>',cleanup,add='+')
        draw();self._footer()

    def _room_card(self,parent,room,index,grid_mode=False):
        available=room['bookable']
        card=tk.Frame(parent,bg=WHITE,highlightbackground=EDGE,highlightthickness=1)
        card.grid(row=index//3 if grid_mode else index,column=index%3 if grid_mode else 0,sticky='nsew',padx=5 if grid_mode else 0,pady=6)
        photo=tk.Frame(card,bg=BACKGROUND,width=1 if grid_mode else 195,height=174)
        photo.pack(fill='x' if grid_mode else 'y',side='top' if grid_mode else 'left');photo.pack_propagate(False)
        self._room_picture(photo,room,174)
        tk.Label(photo,text='Còn trống' if available else 'Hết phòng',bg='#147653' if available else '#8b7670',fg=WHITE,font=(FONT,9,'bold'),padx=7,pady=3).place(x=8,y=8)
        body=tk.Frame(card,bg=WHITE,padx=12,pady=10);body.pack(fill='both',expand=True)
        tk.Label(body,text=f"{room['type']} · P.{room['number']}",font=('Georgia',15),fg=NAVY,bg=WHITE,wraplength=215 if grid_mode else 330,justify='left').pack(anchor='w')
        facts=f"Tối đa {room['capacity']} khách · Tầng {room['floor']}"
        if float(room.get('area_sqm') or 0)>0:facts=f"{room['area_sqm']} m² · "+facts
        text(body,facts,10,MUTED,WHITE,wraplength=215 if grid_mode else 350).pack(anchor='w',pady=4)
        if not grid_mode and room.get('description'):
            desc=room['description'];text(body,desc[:155]+('…' if len(desc)>155 else ''),10,MUTED,WHITE,wraplength=350,justify='left').pack(anchor='w')
        if room.get('amenities'):text(body,' · '.join(room['amenities'][:3]),10,DEEP,WHITE,wraplength=215 if grid_mode else 350,justify='left').pack(anchor='w',pady=5)
        tk.Frame(body,bg=EDGE,height=1).pack(fill='x',pady=6)
        text(body,f"{room['price']} / đêm TB",12,DEEP,WHITE,'bold').pack(anchor='w')
        if not grid_mode:text(body,f"{room['stay_total']:,.0f}đ / kỳ lưu trú",10,MUTED,WHITE).pack(anchor='w')
        selected=tk.BooleanVar(value=room['id'] in self._selected_rooms);self._room_checks[room['id']]=selected
        def toggle():
            if selected.get() and available:self._selected_rooms[room['id']]=room
            else:self._selected_rooms.pop(room['id'],None)
            self._update_selection()
        if available:ttk.Checkbutton(body,text='Chọn vào danh sách',variable=selected,command=toggle).pack(anchor='w',pady=3)
        actions=tk.Frame(body,bg=WHITE);actions.pack(fill='x',pady=(4,0))
        solid_button(actions,'Chi tiết',lambda:self._room_details(room,selected,toggle),light=True).pack(side='left')
        book=solid_button(actions,'Đặt phòng' if available else 'Hết phòng',lambda:self.book_room(room));book.pack(side='right')
        book.configure(state='normal' if available and int(self._search_snapshot[2])<=room['capacity'] else 'disabled')
        self._highlight_room_card(card)

    def _room_details(self,room,selected=None,toggle=None):
        try:
            self._validate_search_snapshot()
            album=self.c.public_room_album(room['id'])
        except Exception as exc:error(self,exc);return
        self._room_detail_open=True
        self._clear()
        content=tk.Frame(self.content,bg=BACKGROUND,padx=36,pady=22);content.pack(fill='x')
        solid_button(content,'‹ Danh sách phòng',self._return_room_list,light=True).pack(anchor='w')
        text(content,'Trang chủ  ›  Các hạng phòng  ›  Chi tiết phòng',10,MUTED,BACKGROUND).pack(anchor='w',pady=(9,0))
        tk.Label(content,text=f"{room['type']} · P.{room['number']}",font=('Georgia',27),fg=NAVY,bg=BACKGROUND).pack(anchor='w',pady=(12,4))
        text(content,f"Tầng {room['floor']} · Tối đa {room['capacity']} khách",11,MUTED,BACKGROUND).pack(anchor='w')
        gallery=tk.Frame(content,bg=BACKGROUND);gallery.pack(fill='x',pady=14)
        gallery.columnconfigure(0,weight=3,uniform='gallery');gallery.columnconfigure(1,weight=2,uniform='gallery')
        main=tk.Frame(gallery,bg=WHITE,height=300);main.grid(row=0,column=0,sticky='nsew',padx=(0,8));main.pack_propagate(False)
        paths=album or ([(room['image_path'],'')] if room.get('image_path') else [])
        def main_photo(i):
            for child in main.winfo_children():child.destroy()
            self._room_picture(main,{'image_path':paths[i][0] if paths else None},300)
        main_photo(0)
        thumbs=tk.Frame(gallery,bg=BACKGROUND);thumbs.grid(row=0,column=1,sticky='nsew')
        for i in range(2):thumbs.columnconfigure(i,weight=1,uniform='thumb');thumbs.rowconfigure(i,weight=1)
        for i,(path,caption) in enumerate(paths[1:5],1):
            tile=tk.Frame(thumbs,bg=WHITE,height=145);tile.grid(row=(i-1)//2,column=(i-1)%2,sticky='nsew',padx=3,pady=3);tile.pack_propagate(False)
            self._room_picture(tile,{'image_path':path},145)
            for child in tile.winfo_children():child.bind('<Button-1>',lambda e,j=i:main_photo(j));child.configure(cursor='hand2')
        if len(paths)<=1:text(thumbs,'Chưa có thêm ảnh phòng',10,MUTED,BACKGROUND,wraplength=180).grid(row=0,column=0,columnspan=2,sticky='nsew')
        if paths:
            def view_all():
                win=tk.Toplevel(self);win.title('Ảnh phòng');win.geometry('760x500');win.transient(self.winfo_toplevel())
                image=tk.Frame(win,bg=BACKGROUND);image.pack(fill='both',expand=True)
                bar=tk.Frame(win,bg=WHITE);bar.pack(fill='x');idx=[0]
                caption=tk.Label(bar,bg=WHITE,fg=NAVY);caption.pack(side='left',padx=12)
                def show(step=0):
                    idx[0]=(idx[0]+step)%len(paths)
                    for child in image.winfo_children():child.destroy()
                    self._room_picture(image,{'image_path':paths[idx[0]][0]},360)
                    caption.configure(text=f'{idx[0]+1}/{len(paths)} · {paths[idx[0]][1] or "Ảnh phòng"}')
                solid_button(bar,'Ảnh trước',lambda:show(-1),light=True).pack(side='right');solid_button(bar,'Ảnh sau',lambda:show(1),light=True).pack(side='right');show()
            solid_button(content,'Xem tất cả hình ảnh →',view_all,light=True).pack(anchor='e')
        layout=tk.Frame(content,bg=BACKGROUND);layout.pack(fill='x',pady=14);layout.columnconfigure(0,weight=3,uniform='detail');layout.columnconfigure(1,weight=2,uniform='detail')
        info=tk.Frame(layout,bg=BACKGROUND);info.grid(row=0,column=0,sticky='nsew',padx=(0,12))
        facts=tk.Frame(info,bg=WHITE,padx=14,pady=12,highlightbackground=EDGE,highlightthickness=1);facts.pack(fill='x')
        facts_values=[('Sức chứa',f"{room['capacity']} khách"),('Tầng',str(room['floor']))]
        if float(room.get('area_sqm') or 0)>0:facts_values.insert(0,('Diện tích',f"{room['area_sqm']} m²"))
        for title,val in facts_values:
            f=tk.Frame(facts,bg=WHITE);f.pack(side='left',expand=True,fill='x');text(f,title,10,MUTED,WHITE).pack(anchor='w');text(f,val,12,NAVY,WHITE,'bold').pack(anchor='w')
        tk.Label(info,text='Mô tả chi tiết phòng',font=('Georgia',19),fg=NAVY,bg=BACKGROUND).pack(anchor='w',pady=(18,7))
        desc=text(info,room.get('description') or 'Chưa cập nhật mô tả.',11,INK,BACKGROUND,wraplength=440,justify='left');desc.pack(fill='x',anchor='w')
        info.bind('<Configure>',lambda e:desc.configure(wraplength=max(100,e.width-12)))
        tk.Frame(info,bg=EDGE,height=1).pack(fill='x',pady=14)
        tk.Label(info,text='Tiện nghi trong phòng',font=('Georgia',19),fg=NAVY,bg=BACKGROUND).pack(anchor='w')
        for i,a in enumerate(room.get('amenities') or []):text(info,'✓  '+a,11,INK,BACKGROUND,wraplength=400,justify='left').pack(anchor='w',pady=4)
        if not room.get('amenities'):text(info,'Chưa cập nhật tiện nghi.',10,MUTED,BACKGROUND).pack(anchor='w',pady=5)
        policies=tk.Frame(info,bg=BACKGROUND);policies.pack(fill='x',pady=(14,0))
        for i,(title,value) in enumerate([('Nhận phòng & trả phòng', 'Nhận từ '+room.get('checkin_time','giờ quy định')+' · Trả trước '+room.get('checkout_time','giờ quy định')),('Thanh toán & hủy phòng','Kiểm tra điều kiện thanh toán và hủy phòng trước khi xác nhận đơn.')]):
            cell=tk.Frame(policies,bg=WHITE,padx=10,pady=10,highlightbackground=EDGE,highlightthickness=1);cell.grid(row=0,column=i,sticky='nsew',padx=3);policies.columnconfigure(i,weight=1,uniform='policy')
            text(cell,title,10,NAVY,WHITE,'bold').pack(anchor='w');text(cell,value,10,MUTED,WHITE,wraplength=175,justify='left').pack(anchor='w',pady=(5,0))
        panel=tk.Frame(layout,bg=WHITE,padx=14,pady=14,highlightbackground=EDGE,highlightthickness=1);panel.grid(row=0,column=1,sticky='new')
        text(panel,'Còn trống' if room['bookable'] else 'Hết phòng theo lịch đã chọn',10,'#147653' if room['bookable'] else MUTED,WHITE,'bold').pack(anchor='w')
        text(panel,room['price']+' / đêm TB',16,DEEP,WHITE,'bold').pack(anchor='w',pady=8)
        start,end,guests,_=self._search_snapshot
        local_start=tk.StringVar(value=start);local_end=tk.StringVar(value=end);local_guests=tk.StringVar(value=guests)
        for title,var in [('Ngày nhận phòng',local_start),('Ngày trả phòng',local_end),('Số khách',local_guests)]:
            text(panel,title,10,NAVY,WHITE,'bold').pack(anchor='w',pady=(6,3))
            if var is local_guests:rounded_field(panel,var,choices=range(1,31),visible_rows=10).pack(fill='x')
            else:booking_date_entry(panel,var,local_start,local_end,12,field=rounded_field).pack(fill='x')
        def refresh_detail():
            try:
                n=int(local_guests.get())
                if not 1<=n<=30:raise ValueError('Số khách phải từ 1 đến 30.')
                records=self.c.public_room_catalog(local_start.get(),local_end.get())
                current=next((r for r in records if r['id']==room['id']),None)
                if current is None:raise ValueError('Phòng không còn kinh doanh.')
                self.start.set(local_start.get());self.end.set(local_end.get());self.guests.set(local_guests.get())
                self._search_snapshot=(self.start.get(),self.end.get(),self.guests.get(),self.type_name.get())
                self._selected_rooms={};self._room_records=records
                self._room_details(current)
            except Exception as exc:error(self,exc)
        solid_button(panel,'Cập nhật lịch và giá',refresh_detail,light=True).pack(fill='x',pady=10)
        nights=(date.fromisoformat(end)-date.fromisoformat(start)).days
        text(panel,f'{nights} đêm · {guests} khách',10,MUTED,WHITE).pack(anchor='w')
        total=room['stay_total']
        text(panel,f'Tổng tiền phòng: {total:,.0f}đ',13,NAVY,WHITE,'bold',wraplength=270).pack(anchor='w',pady=8)
        text(panel,'Giá được kiểm tra lại khi thanh toán.',10,MUTED,WHITE,wraplength=245,justify='left').pack(anchor='w')
        def valid_dates():
            if (local_start.get(),local_end.get(),local_guests.get())!=(start,end,guests):
                error(self,ValueError('Vui lòng cập nhật lịch và giá trước khi chọn phòng.'));return False
            return True
        def book():
            if valid_dates():self.book_room(room)
        def select_room():
            if not valid_dates():return
            if room['id'] in self._selected_rooms:self._selected_rooms.pop(room['id'])
            else:self._selected_rooms[room['id']]=room
            if getattr(self, '_room_mode', 'search') == 'catalog' and self._selected_rooms:
                # Multi-room selection belongs to the date-based search page.
                self.type_name.set('Tất cả')
                self._search_snapshot=(self.start.get(),self.end.get(),self.guests.get(),self.type_name.get())
                self._room_filter_state={}
                self._render_room_list('search', restore=True)
            else:
                self._return_room_list()
        single_button=solid_button(panel,'Đặt phòng ngay' if room['bookable'] else 'Hết phòng',book);single_button.pack(fill='x',pady=(12,5));single_button.configure(state='normal' if room['bookable'] and int(guests)<=room['capacity'] else 'disabled')
        if room['bookable']:solid_button(panel,'Bỏ chọn phòng' if room['id'] in self._selected_rooms else 'Thêm vào danh sách chọn',select_room,light=True).pack(fill='x')
        related=[r for r in getattr(self,'_room_records',[]) if r['id']!=room['id']];related.sort(key=lambda r:(not r['bookable'],r['type']!=room['type']))
        if related:
            tk.Label(content,text='Các phòng tương tự',font=('Georgia',23),fg=NAVY,bg=BACKGROUND).pack(anchor='w',pady=(12,6))
            grid=tk.Frame(content,bg=BACKGROUND);grid.pack(fill='x')
            for i in range(3):grid.columnconfigure(i,weight=1,uniform='related')
            for i,r in enumerate(related[:3]):
                card=tk.Frame(grid,bg=WHITE,highlightbackground=EDGE,highlightthickness=1);card.grid(row=0,column=i,sticky='nsew',padx=5)
                photo=tk.Frame(card,bg=WHITE,height=150);photo.pack(fill='x');photo.pack_propagate(False);self._room_picture(photo,r,150)
                body=tk.Frame(card,bg=WHITE,padx=10,pady=10);body.pack(fill='x')
                text(body,f"{r['type']} · P.{r['number']}",11,NAVY,WHITE,'bold',wraplength=200).pack(anchor='w')
                text(body,r['price']+' / đêm TB',10,DEEP,WHITE).pack(anchor='w',pady=4)
                solid_button(body,'Xem chi tiết',lambda x=r:self._room_details(x),light=True).pack(fill='x')
        self._footer()

    def _update_selection(self):
        n=len(self._selected_rooms);capacity=sum(r['capacity'] for r in self._selected_rooms.values())
        names=', '.join(r['number'] for r in self._selected_rooms.values())
        if len(names)>32:names=names[:29]+'…'
        self._selection_label.set(f'{n} phòng · {capacity} chỗ · {names}' if n else 'Chưa chọn phòng')
        self._selection_button.configure(state='normal' if n and n<=int(self._search_snapshot[2])<=capacity else 'disabled')

    def _validate_search_snapshot(self):
        if getattr(self,'_search_snapshot',None) != (self.start.get(),self.end.get(),self.guests.get(),self.type_name.get()):
            raise ValueError('Điều kiện tìm phòng đã thay đổi. Bấm Tìm phòng trống để cập nhật kết quả.')

    def _book_selected_rooms(self):
        try:
            self._validate_search_snapshot()
            selected = list(self._selected_rooms.values())
            if not selected: raise ValueError('Hãy chọn ít nhất một phòng.')
            guests = int(self.guests.get())
            if not len(selected) <= guests <= sum(r['capacity'] for r in selected):
                raise ValueError('Số khách phải phù hợp với sức chứa và số phòng đã chọn.')
            quote = self.c.quote_rooms([r['id'] for r in selected], self.start.get(), self.end.get(), guests)
            bundle = dict(selected[0], room_ids=[r['id'] for r in selected], number=', '.join(r['number'] for r in selected),
                          type=f'{len(selected)} phòng', capacity=sum(r['capacity'] for r in selected),
                          description='; '.join(f"{r['number']} ({r['type']})" for r in selected), price=f"{quote['average']:,.0f}đ")
            self.book_room(bundle)
        except Exception as exc: error(self, exc)

    def book_room(self, room):
        from hotel.views.customer.booking_flow import begin
        return begin(self, room)

    def _submit_booking(self):
        from hotel.views.customer.booking_flow import submit
        return submit(self)
