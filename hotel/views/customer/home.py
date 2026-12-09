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
    return Image.blend(Image.new('RGB', photo.size, '#083554'), photo, 0.36)


def photo_background(parent):
    """One cover image behind opaque controls, sized to the visible viewport."""
    layer = tk.Canvas(parent, bg=DEEP, highlightthickness=0)
    layer.place(x=0, y=0, relwidth=1, relheight=1)
    picture = layer.create_image(0, 0, anchor='nw')
    start = monotonic()
    timer = None

    def resize(event):
        frame = ImageOps.fit(_banner_photo(), (event.width, event.height + 18))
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
        self._banner('', 'Đặt phòng khách sạn GrandStay', '')
        hero = tk.Frame(self.content, bg=BACKGROUND, padx=32, pady=14)
        hero.pack(fill='x', padx=28, pady=8)
        self._search_form(hero)
        self._home_types()
        self._footer()

    def _search_form(self, parent, include_type=True):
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
        solid_button(grid,'Tìm phòng trống →',self.show_rooms).grid(row=0,column=4 if include_type else 3,sticky='s',padx=8,pady=4)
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
        footer = tk.Frame(self.content, bg='#0f273a', padx=42, pady=26)
        footer.pack(fill='x')
        text(footer, 'GrandStay', 19, WHITE, '#0f273a', 'bold').pack(anchor='w')
        text(footer, 'Nâng niu từng khoảnh khắc nghỉ dưỡng của bạn.',
             10, '#a9c0d0', '#0f273a').pack(anchor='w', pady=(4, 0))
        text(footer, '© GrandStay · Dự án học tập Nhóm 11',
             8, '#a9c0d0', '#0f273a').pack(anchor='e')

    def _banner(self, eyebrow, title, description):
        layer = self.backdrop
        heading = layer.create_text(0, 0, text=title, fill=WHITE,
                                    font=(FONT, 22, 'bold'), anchor='nw')
        lines = [heading]
        if description:
            lines.append(layer.create_text(0, 0, text=description, fill=WHITE,
                                           font=(FONT, 11), anchor='nw'))
        heights = [layer.bbox(item)[3] - layer.bbox(item)[1] for item in lines]
        space = tk.Frame(self.content, width=1, height=sum(heights) + 4)
        space.pack(anchor='w', pady=(22, 8))
        space.lower(layer)

        def position(_event=None):
            y = space.winfo_y() - layer.winfo_y()
            for item, height in zip(lines, heights):
                layer.coords(item, 36, y)
                y += height + 4

        binding = layer.bind('<Configure>', position, add='+')
        space.bind('<Configure>', position)

        def remove(_event):
            if layer.winfo_exists():
                layer.unbind('<Configure>', binding)
                layer.delete(*lines)

        space.bind('<Destroy>', remove)
