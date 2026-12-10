from __future__ import annotations
import tkinter as tk
from functools import lru_cache
from math import cos
from pathlib import Path
from time import monotonic
from PIL import Image, ImageOps, ImageTk
from datetime import date, timedelta
from tkinter import ttk, filedialog
from hotel.views.customer.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT, INK, MUTED, NAVY, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, hotel_art, rounded_field, solid_button, text)
from hotel.views.components.widget_helpers import (add_tree, choice_id, booking_date_entry, refresh_booking_dates, error, form_dialog, success)


@lru_cache(maxsize=1)
def _banner_photo():
    path = Path(__file__).resolve().parents[3] / 'assets' / 'grandstay-exterior.png'
    with Image.open(path) as image:
        photo = image.convert('RGB')
    return Image.blend(Image.new('RGB', photo.size, '#4a0a0a'), photo, 0.36)


def photo_background(parent):
    """One cover image behind opaque controls, sized to the visible viewport."""
    layer = tk.Canvas(parent, bg=DEEP, highlightthickness=0)
    layer.place(x=0, y=0, relwidth=1, relheight=1)
    picture = layer.create_image(0, 0, anchor='nw')
    start = monotonic()
    timer = None

    def resize(event):
        try:
            frame = ImageOps.fit(_banner_photo(), (max(1, event.width), max(1, event.height + 18)))
        except (OSError, ValueError):
            return
        layer.photo = ImageTk.PhotoImage(frame, master=layer)
        layer.itemconfigure(picture, image=layer.photo)

    def move():
        nonlocal timer
        layer.coords(picture, 0, -round(9 * (1 - cos((monotonic() - start) / 8))))
        timer = layer.after(180, move)

    layer.bind('<Configure>', resize)
    layer.bind('<Destroy>', lambda _: layer.after_cancel(timer) if timer else None)
    move()
    return layer


class CustomerHomeMixin:
    def show_home(self):
        self._remember_page('home')
        self._clear()

        def section(bg=BACKGROUND, padding=36):
            outer = tk.Frame(self.content, bg=bg)
            outer.pack(fill='x')
            inner = tk.Frame(outer, bg=bg, padx=padding, pady=24)
            inner.pack(fill='x')
            return inner

        def heading(parent, eyebrow, title, description, action=None):
            bg = parent.cget('bg')
            text(parent, eyebrow, 10, GOLD, bg, 'bold').pack(anchor='w')
            row = tk.Frame(parent, bg=bg)
            row.pack(fill='x', pady=(5, 5))
            tk.Label(row, text=title, font=('Georgia', 23),
                     fg=NAVY, bg=bg).pack(side='left')
            if action:
                solid_button(row, action[0], action[1], light=True).pack(side='right')
            text(parent, description, 10, MUTED, bg, wraplength=700,
                 justify='left').pack(anchor='w', pady=(0, 18))

        def all_rooms():
            self.type_name.set('Tất cả')
            self.show_catalog()

        def image(parent, path, height, caption='Chưa có ảnh'):
            canvas = tk.Canvas(parent, width=1, height=height,
                               bg='#f3ebe8', highlightthickness=0)
            canvas.pack(fill='x')
            photo = None
            if path:
                try:
                    source = Path(path)
                    if not source.is_absolute():
                        source = Path(__file__).resolve().parents[3] / source
                    with Image.open(source) as src:
                        photo = ImageOps.exif_transpose(src).convert('RGB')
                except (OSError, ValueError):
                    pass

            def draw(event):
                canvas.delete('all')
                if photo is not None:
                    cropped = ImageOps.fit(photo, (max(1, event.width),
                                                   max(1, event.height)))
                    canvas.photo = ImageTk.PhotoImage(cropped, master=canvas)
                    canvas.create_image(0, 0, image=canvas.photo, anchor='nw')
                else:
                    canvas.create_text(event.width / 2, event.height / 2,
                                       text=caption, fill=MUTED,
                                       font=(FONT, 10), width=max(20, event.width-16))
            canvas.bind('<Configure>', draw)
            return canvas

        # 1. Banner: ảnh giới thiệu có sẵn, không phải ảnh phòng mẫu.
        hero = tk.Canvas(self.content, bg=NAVY, height=350,
                         highlightthickness=0, bd=0)
        hero.pack(fill='x')
        try:
            banner = _banner_photo()
        except (OSError, ValueError):
            banner = None
        picture = hero.create_image(0, 0, anchor='nw')
        hero.create_text(44, 46, text='GRANDSTAY HOTEL  •  HOTEL & RESORT',
                         fill=GOLD_LIGHT, anchor='nw', font=(FONT, 10, 'bold'))
        hero.create_text(40, 85, text='Tận hưởng kỳ nghỉ\ntheo cách của bạn',
                         fill=WHITE, anchor='nw', font=('Georgia', 34))
        hero.create_text(44, 200, text='Khám phá phòng nghỉ và dịch vụ khách sạn.\n'
                         'Chủ động tìm phòng và đặt phòng trực tuyến.',
                         fill=WHITE, anchor='nw', font=(FONT, 12), width=500)
        hero.create_window(44, 270, anchor='nw', window=solid_button(
            hero, 'Đặt phòng ngay →', lambda: self._jump_home('_home_search_anchor')))
        hero.create_window(230, 270, anchor='nw', window=solid_button(
            hero, 'Khám phá phòng nghỉ', all_rooms, light=True))

        def resize_banner(event):
            if banner is not None:
                cropped = ImageOps.fit(banner, (max(1, event.width),
                                               max(1, event.height)))
                hero.photo = ImageTk.PhotoImage(cropped, master=hero)
                hero.itemconfigure(picture, image=hero.photo)
        hero.bind('<Configure>', resize_banner)

        # 2. Giữ nguyên form tìm phòng và kiểm tra ngày hiện có.
        search_area = section()
        self._home_search_anchor = search_area
        self._search_form(search_area, manual=True)

        # 3. Hạng phòng: dữ liệu từ controller, không tạo phòng/giá mẫu.
        rooms = section()
        self._home_rooms_anchor = rooms
        heading(rooms, 'HỆ THỐNG PHÒNG NGHỈ', 'Các hạng phòng nổi bật',
                'Khám phá các hạng phòng và kiểm tra phòng trống theo ngày lưu trú.',
                ('Xem tất cả →', all_rooms))
        grid = tk.Frame(rooms, bg=BACKGROUND)
        grid.pack(fill='x')
        try:
            types = self.c.public_types()
        except Exception:
            types = []
            text(rooms, 'Không tải được danh sách hạng phòng.', 11, MUTED,
                 BACKGROUND).pack(anchor='w')
        else:
            if not types:
                text(rooms, 'Hiện chưa có hạng phòng.', 11, MUTED,
                     BACKGROUND).pack(anchor='w')
        for col in range(4):
            grid.columnconfigure(col, weight=1, uniform='home_rooms')
        for i, item in enumerate(types[:4]):
            card = tk.Frame(grid, bg=WHITE, highlightbackground=EDGE,
                            highlightthickness=1)
            card.grid(row=i//4, column=i%4, sticky='nsew', padx=6, pady=6)
            image(card, item.get('image_path'), 160, 'Chưa có ảnh phòng')
            body = tk.Frame(card, bg=WHITE, padx=12, pady=12)
            body.pack(fill='both', expand=True)
            tk.Label(body, text=item['name'], font=('Georgia', 14),
                     fg=NAVY, bg=WHITE, wraplength=180, justify='left').pack(anchor='w')
            text(body, f"Tối đa {item['capacity']} khách", 10, MUTED,
                 WHITE).pack(anchor='w', pady=(5, 5))
            desc = str(item.get('description') or '').strip()
            if len(desc) > 125:
                desc = desc[:122] + '…'
            text(body, desc, 10, MUTED, WHITE, wraplength=180,
                 justify='left').pack(anchor='w', pady=(0, 10))
            tk.Frame(body, bg=EDGE, height=1).pack(fill='x', pady=6)
            text(body, f"{item['price']} / đêm", 12, DEEP, WHITE,
                 'bold').pack(anchor='w')
            solid_button(body, 'Xem phòng →', lambda name=item['name']:
                         (self.type_name.set(name), self.show_catalog()),
                         light=True).pack(fill='x', pady=(10, 0))

        # 4. Dịch vụ: chỉ các dịch vụ đang hoạt động trong MySQL.
        services = section(WHITE)
        self._home_services_anchor = services
        heading(services, 'TIỆN ÍCH & DỊCH VỤ', 'Dịch vụ khách sạn',
                'Khám phá các dịch vụ đang được cung cấp tại GrandStay.',
                ('Xem tất cả →', self.show_services))
        grid = tk.Frame(services, bg=WHITE)
        grid.pack(fill='x')
        try:
            records = self.c.service_catalog(public=True)
        except Exception:
            records = []
            text(services, 'Không tải được danh sách dịch vụ.', 11, MUTED,
                 WHITE).pack(anchor='w')
        else:
            if not records:
                text(services, 'Hiện chưa có dịch vụ.', 11, MUTED,
                     WHITE).pack(anchor='w')
        for col in range(3):
            grid.columnconfigure(col, weight=1, uniform='home_services')
        for i, item in enumerate(records[:3]):
            card = tk.Frame(grid, bg=WHITE, highlightbackground=EDGE,
                            highlightthickness=1, padx=16, pady=14)
            card.grid(row=i//3, column=i%3, sticky='nsew', padx=6, pady=6)
            from hotel.views.components.service_media import service_picture
            service_picture(card,self.c,item,145).pack(fill='x',pady=(0,8))
            text(card, item.get('category') or '', 10, GOLD, WHITE,
                 'bold').pack(anchor='w')
            text(card, item['name'], 15, NAVY, WHITE, 'bold',
                 wraplength=240, justify='left').pack(anchor='w', pady=8)
            desc = str(item.get('description') or '').strip()
            text(card, desc[:157] + '…' if len(desc) > 160 else desc,
                 10, MUTED, WHITE, wraplength=240, justify='left').pack(anchor='w')
            text(card, f"{item['price_label']} / {item['unit']}", 12, DEEP,
                 WHITE, 'bold').pack(anchor='w', pady=(12, 8))
            if item.get('requires_schedule'):
                text(card, 'Cần đặt lịch trước', 10, MUTED, WHITE).pack(anchor='w')
            solid_button(card, 'Xem chi tiết →', lambda sid=item['id']: self.show_service_detail(sid),
                         light=True).pack(fill='x', pady=(10, 0))

        # 5. Giới thiệu: nội dung tĩnh, không phải dữ liệu giao dịch.
        about = section()
        self._home_about_anchor = about
        about.columnconfigure(0, weight=1, uniform='about')
        about.columnconfigure(1, weight=1, uniform='about')
        photo = tk.Frame(about, bg=BACKGROUND)
        photo.grid(row=0, column=0, sticky='nsew', padx=(0, 22))
        image(photo, 'assets/grandstay-exterior.png', 250)
        info = tk.Frame(about, bg=BACKGROUND)
        info.grid(row=0, column=1, sticky='nsew')
        text(info, 'GIỚI THIỆU GRANDSTAY HOTEL', 10, GOLD, BACKGROUND,
             'bold').pack(anchor='w')
        tk.Label(info, text='Nghỉ dưỡng tiện nghi\n& đặt phòng thông minh',
                 fg=NAVY, bg=BACKGROUND, font=('Georgia', 23),
                 justify='left').pack(anchor='w', pady=12)
        text(info, 'Tìm phòng theo ngày lưu trú, xem thông tin dịch vụ và '
             'theo dõi đặt phòng của bạn ngay trong ứng dụng.', 11, MUTED,
             BACKGROUND, wraplength=350, justify='left').pack(anchor='w')
        solid_button(info, 'Khám phá phòng nghỉ →', all_rooms).pack(anchor='w', pady=16)

        # 6. Footer riêng của trang chủ, không đổi footer các trang khác.
        footer = section(DEEP)
        self._home_footer_anchor = footer
        for col in range(3):
            footer.columnconfigure(col, weight=1, uniform='home_footer')
        left = tk.Frame(footer, bg=DEEP)
        left.grid(row=0, column=0, sticky='nw', padx=(0, 12))
        tk.Label(left, text='GrandStay Hotel', bg=DEEP, fg=WHITE,
                 font=('Georgia', 19)).pack(anchor='w')
        text(left, 'HOTEL & RESORT', 10, GOLD_LIGHT, DEEP,
             'bold').pack(anchor='w', pady=(3, 8))
        text(left, 'Đặt phòng trực tuyến và khám phá dịch vụ khách sạn.',
             10, GOLD_LIGHT, DEEP, wraplength=240,
             justify='left').pack(anchor='w')
        for col, title, links in (
            (1, 'Điều hướng nhanh', [('Trang chủ', self.show_home),
                                     ('Các hạng phòng', all_rooms),
                                     ('Dịch vụ khách sạn', self.show_services)]),
            (2, 'Hỗ trợ khách hàng', [('Lịch sử đặt phòng', self.show_lookup),
                                      ('GrandStay AI Assistant', self.ask)]),
        ):
            panel = tk.Frame(footer, bg=DEEP)
            panel.grid(row=0, column=col, sticky='nw', padx=12)
            text(panel, title, 12, WHITE, DEEP, 'bold').pack(anchor='w', pady=(0, 8))
            for caption, callback in links:
                tk.Button(panel, text=caption, command=callback, bg=DEEP,
                          fg=GOLD_LIGHT, activebackground=DEEP,
                          activeforeground=WHITE, bd=0, relief='flat',
                          cursor='hand2', font=(FONT, 10), padx=0,
                          pady=4).pack(anchor='w')
        tk.Frame(footer, bg=GOLD, height=1).grid(row=1, column=0,
            columnspan=3, sticky='ew', pady=(22, 10))
        text(footer, '© GrandStay Hotel', 10, GOLD_LIGHT, DEEP).grid(
            row=2, column=0, sticky='w')
        text(footer, 'Đơn vị tiền tệ: VND', 10, GOLD_LIGHT, DEEP).grid(
            row=2, column=2, sticky='e')
        footer.bind('<Configure>', lambda event: self._fit_page(), add='+')

    def _search_form(self, parent, include_type=True, *, on_search=None, button_title=None, manual=False):
        card = tk.Frame(parent, bg=WHITE, highlightbackground=EDGE,
                        highlightthickness=1, padx=16, pady=14)
        card.pack(fill='x')
        refresh_booking_dates(self.start, self.end)
        title = tk.Frame(card,bg=WHITE);title.pack(fill='x',pady=(0,10))
        text(title,'Tìm phòng cho kỳ nghỉ của bạn',13,NAVY,WHITE,'bold').pack(side='left')
        text(title,'Chọn ngày và số khách',9,MUTED,WHITE).pack(side='right')
        grid=tk.Frame(card,bg=WHITE);grid.pack(fill='x')
        for i,(label,variable) in enumerate([('Ngày nhận phòng',self.start),('Ngày trả phòng',self.end),('Số khách',self.guests)]):
            cell=tk.Frame(grid,bg=WHITE);cell.grid(row=0,column=i,sticky='ew',padx=5,pady=4)
            grid.columnconfigure(i,weight=2 if i<2 else 1)
            text(cell,label,10,INK,WHITE,'bold').pack(anchor='w',pady=(0,5))
            if i<2: booking_date_entry(cell,variable,self.start,self.end,12, field=rounded_field).pack(fill='x')
            else: rounded_field(cell, variable, choices=range(1, 31), visible_rows=10).pack(fill='x')
        if include_type:
            type_ids = {t['name']: t['id'] for t in self.c.public_types()}
            choices=['Tất cả', *type_ids]
            if self.type_name.get() not in choices:self.type_name.set('Tất cả')
            cell=tk.Frame(grid,bg=WHITE);cell.grid(row=0,column=3,sticky='ew',padx=5,pady=4)
            text(cell,'Loại phòng',10,INK,WHITE,'bold').pack(anchor='w',pady=(0,5))
            rounded_field(cell, self.type_name, choices=choices).pack(fill='x')
        solid_button(grid,button_title or 'Tìm phòng trống →',on_search or self.show_rooms).grid(row=0,column=4 if include_type else 3,sticky='s',padx=8,pady=4)
        if manual:
            return
        on_results = self._current_page == 'rooms'
        pending = None
        if not on_results:
            count_label = text(card, '', 11, DEEP, WHITE, 'bold')
            count_label.pack(anchor='w', padx=5, pady=(10, 0))

        def refresh():
            nonlocal pending
            pending = None
            if on_results:
                self.show_rooms()
                return
            try:
                type_id = type_ids.get(self.type_name.get()) if include_type else None
                count = self.c.available_room_count(self.start.get(), self.end.get(), type_id)
                count_label.configure(text=f'Còn {count} phòng trống trong khoảng ngày đã chọn.')
            except ValueError as exc:
                count_label.configure(text=str(exc))
            except Exception:
                count_label.configure(text='Không tải được số phòng trống. Vui lòng thử lại.')

        def schedule(*_):
            nonlocal pending
            if pending is not None:
                card.after_cancel(pending)
            pending = card.after_idle(refresh)

        variables = [self.start, self.end, self.type_name]
        if on_results:
            variables.append(self.guests)
        traces = [(var, var.trace_add('write', schedule)) for var in variables]

        def cleanup(_):
            if pending is not None:
                card.after_cancel(pending)
            for var, trace in traces:
                var.trace_remove('write', trace)

        card.bind('<Destroy>', cleanup)
        if not on_results:
            schedule()

    def _home_types(self):
        self._banner('', 'Phòng nghỉ dành cho bạn', 'Chọn loại phòng để xem các phòng còn trống.')
        section = self._section(bg=BACKGROUND)
        cards = tk.Frame(section, bg=BACKGROUND)
        cards.pack(fill='x')
        items = self.c.public_types()[:6]
        for i, item in enumerate(items):
            self._type_card(cards, item, i)
        if not items:
            text(cards, 'Hiện khách sạn chưa có loại phòng để giới thiệu.',
                 11, MUTED).pack(anchor='w')

    def _type_card(self, parent, item, index):
        card = tk.Frame(parent, bg=WHITE, highlightbackground=EDGE,
                        highlightthickness=1)
        card.grid(row=index // 3, column=index % 3, sticky='nsew', padx=8, pady=8)
        parent.grid_columnconfigure(index % 3, weight=1, uniform='typecards')
        self._room_picture(card, item, 210)
        details = tk.Frame(card, bg=WHITE, padx=18, pady=15)
        details.pack(fill='x')
        text(details, f"Tối đa {item['capacity']} khách", 9, GOLD, WHITE,
             'bold').pack(anchor='w')
        text(details, item['name'], 16, NAVY, WHITE, 'bold').pack(anchor='w', pady=(6, 5))
        text(details, item.get('description') or 'Phòng nghỉ tiện nghi với dịch vụ chu đáo.',
             9, MUTED, WHITE, wraplength=290, justify='left').pack(anchor='w')
        text(details, f"Từ {item['price']} / đêm", 12, NAVY, WHITE,
             'bold').pack(anchor='w', pady=(17, 10))
        solid_button(details, 'Xem phòng →', lambda name=item['name']: (self.type_name.set(name), self.show_rooms())).pack(anchor='w')
        self._highlight_room_card(card)

    def _service_features(self):
        section = self._section(bg=BACKGROUND)
        text(section, 'DỊCH VỤ TIỆN ÍCH', 9, '#a68255', BACKGROUND,
             'bold').pack(anchor='w')
        text(section, 'Chăm sóc bạn trong từng chi tiết', 23, NAVY,
             BACKGROUND, 'bold').pack(anchor='w', pady=(8, 22))
        row = tk.Frame(section, bg=BACKGROUND)
        row.pack(fill='x')
        blocks = [('✦', 'Không gian tiện nghi',
                   'Hệ thống phòng với nhiều lựa chọn phù hợp nhu cầu lưu trú.'),
                  ('☕', 'Ẩm thực & dịch vụ',
                   'Thêm các tiện ích ngay trong quá trình lưu trú.'),
                  ('◈', 'Đặt phòng dễ dàng',
                   'Chủ động chọn ngày, tìm phòng trống và tra cứu mã đặt phòng.')]
        for symbol, title, message in blocks:
            card = tk.Frame(row, bg=WHITE, padx=23, pady=22)
            card.pack(side='left', expand=True, fill='both', padx=8)
            text(card, symbol, 24, GOLD, WHITE).pack(anchor='w')
            text(card, title, 13, NAVY, WHITE, 'bold').pack(anchor='w', pady=(5, 5))
            text(card, message, 9, MUTED, WHITE, wraplength=260,
                 justify='left').pack(anchor='w')

    def _footer(self):
        NAVY = DEEP
        footer = tk.Frame(self.content, bg=DEEP, padx=36, pady=28)
        footer.pack(fill='x', pady=(20, 0))
        for i in range(3): footer.columnconfigure(i, weight=1, uniform='footer')
        intro = tk.Frame(footer, bg=NAVY); intro.grid(row=0,column=0,sticky='nw',padx=(0,18))
        tk.Label(intro,text='GrandStay Hotel',font=('Georgia',20),fg=WHITE,bg=NAVY).pack(anchor='w')
        text(intro,'HOTEL & RESORT',10,GOLD_LIGHT,NAVY,'bold').pack(anchor='w',pady=5)
        text(intro,'Khám phá không gian lưu trú và đặt phòng trực tuyến.',10,WHITE,NAVY,wraplength=235,justify='left').pack(anchor='w')
        for col, title, links in [(1,'Điều hướng nhanh', [('Trang chủ',self.show_home),('Các hạng phòng',self.show_catalog),('Tìm phòng',self.show_rooms),('Dịch vụ',self.show_services)]), (2,'Hỗ trợ khách hàng',[('Lịch sử đặt phòng',self.show_lookup),('GrandStay AI Assistant',self.ask),('Giới thiệu',lambda:self._jump_home('_home_about_anchor'))])]:
            block=tk.Frame(footer,bg=NAVY);block.grid(row=0,column=col,sticky='nw')
            text(block,title,12,WHITE,NAVY,'bold').pack(anchor='w',pady=(0,8))
            for name, fn in links:
                tk.Button(block,text=name,command=fn,bg=NAVY,fg=WHITE,activebackground=DEEP,activeforeground=WHITE,bd=0,relief='flat',cursor='hand2',font=(FONT,10)).pack(anchor='w',pady=2)
        tk.Frame(footer,bg='#965854',height=1).grid(row=1,column=0,columnspan=3,sticky='ew',pady=16)
        text(footer,'© GrandStay Hotel · Đặt phòng trực tuyến · VND',9,GOLD_LIGHT,NAVY).grid(row=2,column=0,columnspan=3,sticky='w')

    def _banner(self, eyebrow, title, description):
        banner = tk.Frame(self.content, bg=NAVY, padx=36, pady=24)
        banner.pack(fill='x')
        if eyebrow:
            text(banner, eyebrow, 10, GOLD_LIGHT, NAVY, 'bold').pack(anchor='w')
        tk.Label(banner, text=title, fg=WHITE, bg=NAVY, font=('Georgia', 24), justify='left', wraplength=850).pack(anchor='w', pady=(5, 4))
        if description:
            text(banner, description, 11, GOLD_LIGHT, NAVY, wraplength=850, justify='left').pack(anchor='w')
