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
                    cropped = ImageOps.fit(img, (event.width, event.height), Image.Resampling.LANCZOS)
                    canvas.photo = ImageTk.PhotoImage(cropped, master=canvas)
                    canvas.itemconfigure(picture, image=canvas.photo)

                canvas.bind('<Configure>', fit)
                return
            except (OSError, ValueError):
                pass
        art = tk.Canvas(parent, height=height, bg='#b3c7d4', highlightthickness=0)
        art.pack(fill='x')
        art.bind('<Configure>', lambda event: hotel_art(art, event.width, height, room=True))

    def show_rooms(self):
        self._remember_page('rooms')
        self._clear()
        self._banner('GRANDSTAY COLLECTION', 'Tìm phòng nghỉ phù hợp',
                     'Chọn ngày lưu trú và xem chính xác các phòng còn khả dụng.')
        content = self._section(35)
        self._search_form(content)
        list_area = tk.Frame(content, bg=WHITE)
        list_area.pack(fill='x', pady=(14, 0))
        try:
            type_id = next((t['id'] for t in self.c.public_types()
                            if t['name'] == self.type_name.get()), None)
            guests = int(self.guests.get())
            if not 1 <= guests <= 30: raise ValueError('Số khách phải từ 1 đến 30.')
            rooms = self.c.available(self.start.get(), self.end.get(),
                                     1, room_type_id=type_id)
            self._search_snapshot=(self.start.get(),self.end.get(),self.guests.get(),self.type_name.get())
            self._selected_rooms = {}
            self._room_checks = {}
            self._selection_label = tk.StringVar(value='Chưa chọn phòng')
            self._selection_button = None
            text(list_area, f'{len(rooms)} phòng còn trống', 21, NAVY, WHITE,'bold').pack(anchor='w')
            nights=(date.fromisoformat(self.end.get())-date.fromisoformat(self.start.get())).days
            text(list_area,f'{nights} đêm · {guests} khách · Chọn một hoặc nhiều phòng phù hợp sức chứa.',10,MUTED,WHITE).pack(anchor='w',pady=(4,10))
            tools = tk.Frame(list_area, bg=BACKGROUND,padx=10,pady=8); tools.pack(fill='x', pady=(0, 8))
            ttk.Label(tools, textvariable=self._selection_label,style='Page.TLabel').pack(side='left')
            self._selection_button=solid_button(tools,'Tiếp tục đặt phòng →',self._book_selected_rooms)
            self._selection_button.configure(state='disabled');self._selection_button.pack(side='right')
            sort=tk.StringVar(value='Giá thấp trước');filter_single=tk.BooleanVar(value=False)
            filters=tk.Frame(list_area,bg=WHITE);filters.pack(fill='x',pady=6)
            ttk.Label(filters,text='Sắp xếp').pack(side='left',padx=(0,6))
            ttk.Combobox(filters,textvariable=sort,state='readonly',values=['Giá thấp trước','Giá cao trước','Sức chứa lớn trước'],width=20).pack(side='left')
            ttk.Checkbutton(filters,text='Chỉ hiện phòng đủ chỗ cho cả nhóm',variable=filter_single).pack(side='right')
            cards = tk.Frame(list_area, bg=WHITE);cards.pack(fill='x')
            cards.columnconfigure(0, weight=1)
            def draw(*_):
                for w in cards.winfo_children():w.destroy()
                self._room_checks={}
                visible=[r for r in rooms if not filter_single.get() or r['capacity']>=guests]
                if filter_single.get():
                    self._selected_rooms={r['id']:r for r in visible if r['id'] in self._selected_rooms}
                self._update_selection()
                visible.sort(key=lambda r: r['capacity'] if sort.get()=='Sức chứa lớn trước' else r['nightly_price'],reverse=sort.get()!='Giá thấp trước')
                if not visible: text(cards,'Không có phòng phù hợp. Hãy điều chỉnh bộ lọc hoặc ngày lưu trú.',11,MUTED,WHITE).pack(pady=24)
                for i,room in enumerate(visible):self._room_card(cards,room,i)
            sort.trace_add('write',draw);filter_single.trace_add('write',draw);draw()
        except Exception as exc:
            error(self, exc)
        self._footer()

    def _room_card(self, parent, room, index):
        card = tk.Frame(parent, bg=WHITE, highlightbackground=EDGE, highlightthickness=1)
        card.grid(row=index, column=0, sticky='ew', pady=6)
        photo = tk.Frame(card, bg=BACKGROUND, width=205, height=160)
        photo.pack(side='left', fill='y')
        photo.pack_propagate(False)
        self._room_picture(photo, room, 160)
        price = tk.Frame(card, bg=WHITE, padx=14, pady=12)
        price.pack(side='right', fill='y')
        details = tk.Frame(card, bg=WHITE, padx=18, pady=14)
        details.pack(side='left', fill='both', expand=True)
        text(details, f"Tầng {room['floor']} · Tối đa {room['capacity']} khách",
             9, GOLD, WHITE, 'bold').pack(anchor='w')
        text(details, f"{room['type']} · {room['number']}", 15, NAVY,
             WHITE, 'bold').pack(anchor='w', pady=(6, 7))
        if room.get('amenities'):
            text(details, ' · '.join(room['amenities']), 9, MUTED, WHITE, wraplength=240).pack(anchor='w')
        text(details, room['description'] or 'Không gian hiện đại, tiện nghi.',
             9, MUTED, WHITE, wraplength=240, justify='left').pack(anchor='w')

        text(price, room['price'] + ' / đêm TB', 15, '#af490c', WHITE, 'bold').pack(anchor='w')
        nights=(date.fromisoformat(self._search_snapshot[1])-date.fromisoformat(self._search_snapshot[0])).days
        text(price,f"{room['nightly_price']*nights:,.0f}đ / {nights} đêm (trước ưu đãi)",9,MUTED,WHITE).pack(anchor='w')
        selected = tk.BooleanVar(value=room['id'] in self._selected_rooms)
        def toggle():
            if selected.get(): self._selected_rooms[room['id']] = room
            else: self._selected_rooms.pop(room['id'], None)
            self._update_selection()
        ttk.Checkbutton(price, text='Chọn phòng này', variable=selected, command=toggle).pack(anchor='w', pady=5)
        ttk.Button(details, text='Xem chi tiết phòng', command=lambda: self._room_details(room, selected, toggle)).pack(anchor='w')
        single=solid_button(price,'Đặt riêng phòng này →',lambda selected=room:self.book_room(selected))
        single.configure(state='normal' if int(self._search_snapshot[2])<=room['capacity'] else 'disabled')
        single.pack(anchor='e',pady=(5,0))
        self._highlight_room_card(card)

    def _room_details(self, room, selected, toggle):
        try:
            self._validate_search_snapshot()
            album = self.c.public_room_album(room['id'])
        except Exception as exc:
            error(self, exc)
            return
        window = tk.Toplevel(self)
        window.title(f"{room['type']} · Phòng {room['number']}")
        window.transient(self.winfo_toplevel())
        screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
        width, height = min(1100, int(screen_w * .90)), min(680, int(screen_h * .82))
        window.geometry(f'{width}x{height}+{(screen_w-width)//2}+{(screen_h-height)//2}')
        window.grab_set()
        window.bind('<Escape>', lambda _: window.destroy())
        from hotel.views.customer.home import photo_background
        photo_background(window)
        header = tk.Frame(window, bg=NAVY, padx=18, pady=12)
        header.pack(fill='x', padx=14, pady=(12, 0))
        text(header, window.title(), 16, WHITE, NAVY, 'bold').pack(side='left')
        ttk.Button(header, text='Quay lại', command=window.destroy).pack(side='right')
        gallery = ttk.Frame(window, padding=12)
        gallery.pack(side='left', fill='both', expand=True, padx=14, pady=14)
        viewer = tk.Label(gallery, width=1, height=1, bd=0, anchor='center')
        viewer.pack(fill='both', expand=True)
        caption = ttk.Label(gallery, wraplength=440)
        caption.pack(pady=6)
        strip = ttk.Frame(gallery)
        strip.pack()

        def picture(path, size, cover=False):
            source_path = Path(path)
            if not source_path.is_absolute():
                source_path = Path(__file__).resolve().parents[3] / source_path
            try:
                with Image.open(source_path) as source:
                    img = source.convert('RGB')
                    if cover:
                        img = ImageOps.fit(img, size, Image.Resampling.LANCZOS)
                    else:
                        img.thumbnail(size, Image.Resampling.LANCZOS)
                    return ImageTk.PhotoImage(img, master=window)
            except (OSError, ValueError):
                return None

        def display(index):
            path, label = album[index]
            def fit_photo(event=None):
                size = (max(1, viewer.winfo_width()), max(1, viewer.winfo_height()))
                viewer.image = picture(path, size, cover=True)
                viewer.configure(image=viewer.image or '', text='' if viewer.image else 'Không mở được ảnh này')
            viewer.bind('<Configure>', fit_photo)
            fit_photo()
            caption.configure(text=f"{index+1}/{len(album)}  ·  {label or room['type']}")
            for child in strip.winfo_children():
                child.destroy()
            for i in range(index // 4 * 4, min(index // 4 * 4 + 4, len(album))):
                thumb = picture(album[i][0], (74, 48))
                button = tk.Button(strip, image=thumb or '', text=str(i+1),
                                   relief='sunken' if i == index else 'raised',
                                   command=lambda pos=i: display(pos))
                button.image = thumb
                button.pack(side='left', padx=2)
            prev.configure(state='normal' if index else 'disabled', command=lambda: display(index-1))
            nxt.configure(state='normal' if index+1 < len(album) else 'disabled', command=lambda: display(index+1))

        if album:
            nav = ttk.Frame(gallery)
            nav.pack(pady=6)
            prev, nxt = ttk.Button(nav, text='‹ Ảnh trước'), ttk.Button(nav, text='Ảnh sau ›')
            prev.pack(side='left')
            nxt.pack(side='left')
            display(0)
        else:
            viewer.configure(text='Loại phòng này chưa có ảnh.')

        shell = tk.Canvas(window, bg=DEEP, bd=0, highlightthickness=0)
        shell.pack(side='right', anchor='n', padx=(0, 14), pady=14)
        info = tk.Frame(shell, bg=WHITE)
        text(info, 'Thông tin phòng', 15, NAVY, WHITE, 'bold').pack(anchor='w', pady=(0, 6))
        start, end, guests, _ = self._search_snapshot
        nights = (date.fromisoformat(end) - date.fromisoformat(start)).days
        facts = [f"Tầng {room['floor']} · Tối đa {room['capacity']} khách"]
        if float(room.get('area_sqm') or 0) > 0:
            facts.append(f"Diện tích: {room['area_sqm']} m²")
        def checked(line, emphasis=False):
            row = tk.Frame(info, bg=WHITE)
            row.pack(fill='x', pady=3)
            text(row, '✓', 11, '#087759', WHITE, 'bold').pack(side='left', anchor='n', padx=(0, 7))
            text(row, line, 11 if emphasis else 10, NAVY if emphasis else INK, WHITE,
                 'bold' if emphasis else 'normal', wraplength=250, justify='left').pack(side='left')

        for line in [*facts, room['description'], 'Tiện nghi: ' + (', '.join(room['amenities']) or 'Chưa cập nhật')]:
            if line:
                checked(line)
        tk.Frame(info, height=1, bg=EDGE).pack(fill='x', pady=7)
        dates = [date.fromisoformat(value).strftime('%d/%m/%Y') for value in (start, end)]
        checked(' → '.join(dates))
        checked(room['price'] + ' / đêm trung bình')
        checked(f"{nights} đêm: {room['nightly_price'] * nights:,.0f} đ (trước ưu đãi)", True)

        def select_room():
            selected.set(not selected.get())
            toggle()
            window.destroy()

        solid_button(info, 'Bỏ chọn phòng' if selected.get() else 'Thêm vào phòng đã chọn',
                     select_room, light=True).pack(fill='x', pady=(10, 4))
        def book():
            window.destroy()
            self.book_room(room)
        single = solid_button(info, 'Đặt riêng phòng này', book)
        single.configure(state='normal' if int(guests) <= room['capacity'] else 'disabled')
        single.pack(fill='x')
        info.update_idletasks()
        w, h = info.winfo_reqwidth() + 32, info.winfo_reqheight() + 24
        shell.configure(width=w, height=h)
        radius = 14
        shell.create_polygon(radius, 0, w-radius, 0, w, 0, w, radius, w, h-radius,
                             w, h, w-radius, h, radius, h, 0, h, 0, h-radius,
                             0, radius, 0, 0, smooth=True, fill=WHITE)
        shell.create_window(16, 12, anchor='nw', window=info)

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
        """Open the booking workflow as a full customer page, never a modal."""
        try:
            if 'search_checkin' not in room and getattr(self,'_current_page',None)=='rooms':self._validate_search_snapshot()
            count=int(room.get('search_guests',self.guests.get()))
            if not 1<=count<=room['capacity']:
                raise ValueError('Phòng không đủ sức chứa. Hãy chọn nhiều phòng hoặc điều chỉnh số khách.')
        except (ValueError, TypeError) as exc:
            error(self,exc);return
        self._remember_page('booking')
        account = self.c.user if self.c.user and self.c.user['role'] == 'customer' else None
        if not account:
            # Keep the selected room in memory so a successful customer login
            # returns directly to this room's booking page.
            self.app.pending_booking_room = dict(room, search_guests=self.guests.get(), search_checkin=self.start.get(), search_checkout=self.end.get())
            self.app.show_login()
            return
        self._clear()
        self._banner('GRANDSTAY COLLECTION', 'Thông tin đặt phòng',
                     'Kiểm tra thông tin phòng và hoàn tất biểu mẫu bên dưới.')
        section = self._section(35)
        solid_button(section, '← Quay lại danh sách phòng', self._go_back,
                     light=True).pack(anchor='w', pady=(0, 18))

        layout=tk.Frame(section,bg=WHITE);layout.pack(fill='x')
        layout.columnconfigure(0,weight=3);layout.columnconfigure(1,weight=2)
        details = tk.Frame(layout, bg=WHITE, highlightbackground=EDGE,
                           highlightthickness=1, padx=16, pady=14)
        details.grid(row=0,column=1,sticky='nsew',padx=(10,0))
        text(details,'2 / 3 · KIỂM TRA ĐẶT PHÒNG',9,GOLD,WHITE,'bold').pack(anchor='w',pady=(0,8))
        if not room.get('room_ids'): self._room_picture(details, room, 125)
        text(details, f"{room['type']} · Phòng {room['number']}", 22, NAVY,
             WHITE, 'bold').pack(anchor='w')
        text(details, (f"Tổng sức chứa {room['capacity']} khách" if room.get('room_ids') else f"Tầng {room['floor']}  ·  Tối đa {room['capacity']} khách"),
             10, GOLD, WHITE, 'bold').pack(anchor='w', pady=(7, 10))
        text(details, room.get('description') or 'Không gian hiện đại, tiện nghi.',
             10, MUTED, WHITE, wraplength=250, justify='left').pack(anchor='w')
        text(details, f"Giá tham khảo: {room['price']} / đêm TB",
             14, NAVY, WHITE, 'bold').pack(anchor='w', pady=(14, 0))

        form = tk.Frame(layout, bg=WHITE, highlightbackground=EDGE,
                        highlightthickness=1, padx=16, pady=14)
        form.grid(row=0,column=0,sticky='nsew')
        text(form, 'Thông tin khách lưu trú', 19, NAVY, WHITE, 'bold').pack(anchor='w')
        text(form, 'Các mục có dấu * là bắt buộc. Chọn ngày trên lịch.',
             10, MUTED, WHITE).pack(anchor='w', pady=(5, 18))

        defaults = {
            'name': account['name'] if account else '',
            'phone': account.get('phone', '') if account else '',
            'email': account.get('email', '') if account else '',
            'guests': room.get('search_guests', self.guests.get()), 'checkin': room.get('search_checkin', self.start.get()),
            'checkout': room.get('search_checkout', self.end.get()), 'promotion_code': '', 'notes': '',
        }
        labels = [
            ('name', 'Họ và tên *'), ('phone', 'Số điện thoại *'),
            ('email', 'Email'),
            ('guests', 'Số khách *'), ('checkin', 'Ngày nhận phòng *'),
            ('checkout', 'Ngày trả phòng *'), ('promotion_code', 'Mã khuyến mãi'),
            ('notes', 'Ghi chú'),
        ]
        self._booking_fields = {key: tk.StringVar(value=str(defaults[key])) for key, _ in labels}
        refresh_booking_dates(self._booking_fields['checkin'], self._booking_fields['checkout'])
        self._booking_room = room
        self._booking_account = True
        grid = tk.Frame(form, bg=WHITE)
        grid.pack(fill='x')
        for index, (key, label) in enumerate(labels):
            row, col = divmod(index, 2)
            cell = tk.Frame(grid, bg=WHITE)
            cell.grid(row=row, column=col, sticky='ew', padx=(0, 18) if col == 0 else (0, 0),
                      pady=(0, 13))
            text(cell, label, 10, INK, WHITE, 'bold').pack(anchor='w', pady=(0, 6))
            if key in {'checkin', 'checkout'}:
                booking_date_entry(cell, self._booking_fields[key], self._booking_fields['checkin'], self._booking_fields['checkout'], 10, field=rounded_field).pack(fill='x')
            else:
                rounded_field(cell, self._booking_fields[key]).pack(fill='x')
            grid.grid_columnconfigure(col, weight=1, uniform='bookingform')

        quote_label=text(details,'',12,NAVY,WHITE,'bold',wraplength=250,justify='left');quote_label.pack(anchor='w',pady=12)
        def update_quote():
            try:
                f=self._booking_fields;ids=room.get('room_ids') or [room['id']]
                q=self.c.quote_rooms(ids,f['checkin'].get(),f['checkout'].get(),f['guests'].get())
                quote_label.configure(text=f"{len(q['nights'])} đêm · {len(ids)} phòng\nTổng tiền phòng: {q['total']:,.0f}đ\nTrước ưu đãi")
            except Exception as exc:quote_label.configure(text='Chưa có báo giá hợp lệ. '+str(exc))
        action_bar=tk.Frame(details,bg=WHITE);action_bar.pack(fill='x')
        solid_button(action_bar,'Cập nhật báo giá',update_quote,light=True).pack(anchor='w')
        solid_button(action_bar,'Tiếp tục thanh toán →',self._submit_booking).pack(anchor='w',pady=(5,0))
        for key in ('checkin','checkout','guests'):
            self._booking_fields[key].trace_add('write',lambda *_:quote_label.configure(text='Thông tin đã thay đổi. Cập nhật báo giá để xem tổng mới.'))
        update_quote()
        self._booking_status = tk.Label(form, text='', bg=WHITE, fg='#a33b32',
                                        font=(FONT, 10), justify='left', anchor='w')
        self._booking_status.pack(fill='x', pady=(6, 0))
        self._footer()

    def _submit_booking(self):
        try:
            if not self.c.user or self.c.user.get('role') != 'customer':
                self.app.pending_booking_room = self._booking_room
                self.app.show_login()
                return
            value = {key: variable.get().strip()
                     for key, variable in self._booking_fields.items()}
            value['room_id'] = self._booking_room['id']
            ids = self._booking_room.get('room_ids') or [value['room_id']]
            if len(ids)>1: value['room_ids'] = ids
            quote = self.c.quote_rooms(ids, value['checkin'], value['checkout'], value['guests'])
            detail = '\n'.join(f"{row['day']}: {row['amount']:,.0f}đ" for row in quote['nights'][:14])
            if len(quote['nights']) > 14:
                detail += '\n…'
            if not messagebox.askyesno('Kiểm tra giá phòng', f"{detail}\nTổng tiền phòng: {quote['total']:,.0f}đ\nMã ưu đãi (nếu có) sẽ được kiểm tra và áp dụng trước khi thanh toán.\nTiếp tục?", parent=self):
                return
            value['nightly_price'] = str(quote['average'])
            value['total'] = str(quote['total'])
            code = self.c.book(value, online_payment=True)
            from hotel.views.components.booking_payment import show_booking_payment
            self.show_lookup(code, value['phone'])
            show_booking_payment(self, self.c, code)
        except Exception as exc:
            if self._booking_status.winfo_exists():
                self._booking_status.configure(text=str(exc), fg='#a33b32',wraplength=300)
                error(self,exc)
            else:
                error(self, exc)
