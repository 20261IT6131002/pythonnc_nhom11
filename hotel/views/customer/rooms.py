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
        from hotel.views.customer.travel_ui import rooms
        return rooms(self)

    def _room_card(self, parent, room, index):
        from hotel.views.customer.travel_ui import room_card
        return room_card(self, parent, room, index)

    def _room_details(self, room, selected, toggle):
        from hotel.views.customer.travel_ui import details
        return details(self, room, selected, toggle)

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
        from hotel.views.customer.travel_ui import checkout
        return checkout(self, room)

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
            show_booking_payment(self, self.c, code, on_verified=lambda _: self.show_lookup(code))
        except Exception as exc:
            if self._booking_status.winfo_exists():
                self._booking_status.configure(text=str(exc), fg='#a33b32',wraplength=300)
                error(self,exc)
            else:
                error(self, exc)
