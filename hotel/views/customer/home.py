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
        from hotel.views.customer.travel_ui import home
        return home(self)

    def _search_form(self, parent, include_type=True):
        from hotel.views.customer.travel_ui import search
        return search(self, parent, include_type)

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
        from hotel.views.customer.travel_ui import features
        return features(self)

    def _footer(self):
        from hotel.views.customer.travel_ui import footer
        return footer(self)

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
