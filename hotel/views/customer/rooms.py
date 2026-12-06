from __future__ import annotations
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk, filedialog
from hotel.views.components.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT, INK, MUTED, NAVY, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, hotel_art, solid_button, text)
from hotel.views.components.widget_helpers import (add_tree, choice_id, date_entry, error, form_dialog, success)


class CustomerRoomsMixin:
    def show_rooms(self):
        self._remember_page('rooms')
        self._clear()
        self._banner('GRANDSTAY COLLECTION', 'Tìm phòng nghỉ phù hợp',
                     'Chọn ngày lưu trú và xem chính xác các phòng còn khả dụng.')
        content = self._section(35)
        self._search_form(content)
        list_area = tk.Frame(content, bg=WHITE)
        list_area.pack(fill='x', pady=(28, 0))
        try:
            type_id = next((t['id'] for t in self.c.public_types()
                            if t['name'] == self.type_name.get()), None)
            rooms = self.c.available(self.start.get(), self.end.get(),
                                     self.guests.get(), room_type_id=type_id)
            text(list_area, 'DANH SÁCH PHÒNG', 9, '#a68255', WHITE,
                 'bold').pack(anchor='w')
            text(list_area, f'{len(rooms)} phòng phù hợp', 23, NAVY, WHITE,
                 'bold').pack(anchor='w', pady=(7, 20))
            cards = tk.Frame(list_area, bg=WHITE)
            cards.pack(fill='x')
            if not rooms:
                empty = tk.Frame(cards, bg=BACKGROUND, padx=30, pady=45)
                empty.pack(fill='x')
                text(empty, 'Không tìm thấy phòng phù hợp. Hãy đổi ngày hoặc số khách.',
                     11, MUTED, BACKGROUND).pack()
            for i, room in enumerate(rooms):
                self._room_card(cards, room, i)
        except Exception as exc:
            error(self, exc)
        self._footer()

    def _room_card(self, parent, room, index):
        card = tk.Frame(parent, bg=WHITE, highlightbackground=EDGE, highlightthickness=1)
        card.grid(row=index // 3, column=index % 3, sticky='nsew', padx=8, pady=8)
        parent.grid_columnconfigure(index % 3, weight=1, uniform='roomcards')
        art = tk.Canvas(card, height=170, bg='#b3c7d4', highlightthickness=0)
        art.pack(fill='x')
        art.bind('<Configure>', lambda e: hotel_art(art, e.width, 170, room=True))
        details = tk.Frame(card, bg=WHITE, padx=18, pady=16)
        details.pack(fill='x')
        text(details, f"Tầng {room['floor']} · Tối đa {room['capacity']} khách",
             9, GOLD, WHITE, 'bold').pack(anchor='w')
        text(details, f"{room['type']} · {room['number']}", 15, NAVY,
             WHITE, 'bold').pack(anchor='w', pady=(6, 7))
        text(details, room['description'] or 'Không gian hiện đại, tiện nghi.',
             9, MUTED, WHITE, wraplength=280, justify='left').pack(anchor='w')
        price = tk.Frame(details, bg=WHITE)
        price.pack(fill='x', pady=(18, 0))
        text(price, room['price'] + ' / đêm', 12, NAVY, WHITE,
             'bold').pack(side='left')
        solid_button(details, 'Đặt phòng →',
                     lambda selected=room: self.book_room(selected)).pack(
                         anchor='e', pady=(10, 0))

    def book_room(self, room):
        """Open the booking workflow as a full customer page, never a modal."""
        self._remember_page('booking')
        account = self.c.user if self.c.user and self.c.user['role'] == 'customer' else None
        if not account:
            # Keep the selected room in memory so a successful customer login
            # returns directly to this room's booking page.
            self.app.pending_booking_room = room
            self.app.show_login()
            return
        self._clear()
        self._banner('GRANDSTAY COLLECTION', 'Thông tin đặt phòng',
                     'Kiểm tra thông tin phòng và hoàn tất biểu mẫu bên dưới.')
        section = self._section(35)
        solid_button(section, '← Quay lại danh sách phòng', self._go_back,
                     light=True).pack(anchor='w', pady=(0, 18))

        details = tk.Frame(section, bg=WHITE, highlightbackground=EDGE,
                           highlightthickness=1, padx=24, pady=22)
        details.pack(fill='x')
        photo = tk.Canvas(details, height=210, bg='#b3c7d4', highlightthickness=0)
        photo.pack(fill='x', pady=(0, 20))
        photo.bind('<Configure>', lambda e: hotel_art(photo, e.width, 210, room=True))
        text(details, f"{room['type']} · Phòng {room['number']}", 22, NAVY,
             WHITE, 'bold').pack(anchor='w')
        text(details, f"Tầng {room['floor']}  ·  Tối đa {room['capacity']} khách",
             10, GOLD, WHITE, 'bold').pack(anchor='w', pady=(7, 10))
        text(details, room.get('description') or 'Không gian hiện đại, tiện nghi.',
             10, MUTED, WHITE, wraplength=850, justify='left').pack(anchor='w')
        text(details, f"Giá tham khảo: {room['price']} / đêm",
             14, NAVY, WHITE, 'bold').pack(anchor='w', pady=(14, 0))

        form = tk.Frame(section, bg=WHITE, highlightbackground=EDGE,
                        highlightthickness=1, padx=26, pady=24)
        form.pack(fill='x', pady=(20, 0))
        text(form, 'Thông tin khách lưu trú', 19, NAVY, WHITE, 'bold').pack(anchor='w')
        text(form, 'Các mục có dấu * là bắt buộc. Ngày theo định dạng YYYY-MM-DD.',
             10, MUTED, WHITE).pack(anchor='w', pady=(5, 18))

        defaults = {
            'name': account['name'] if account else '',
            'phone': account.get('phone', '') if account else '',
            'email': account.get('email', '') if account else '',
            'guests': self.guests.get(), 'checkin': self.start.get(),
            'checkout': self.end.get(), 'promotion_code': '', 'notes': '',
        }
        labels = [
            ('name', 'Họ và tên *'), ('phone', 'Số điện thoại *'),
            ('email', 'Email'),
            ('guests', 'Số khách *'), ('checkin', 'Ngày nhận phòng *'),
            ('checkout', 'Ngày trả phòng *'), ('promotion_code', 'Mã khuyến mãi'),
            ('notes', 'Ghi chú'),
        ]
        self._booking_fields = {key: tk.StringVar(value=str(defaults[key])) for key, _ in labels}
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
                date_entry(cell, self._booking_fields[key]).pack(fill='x')
            else:
                ttk.Entry(cell, textvariable=self._booking_fields[key]).pack(fill='x', ipady=7)
            grid.grid_columnconfigure(col, weight=1, uniform='bookingform')

        self._booking_status = tk.Label(form, text='', bg=WHITE, fg='#a33b32',
                                        font=(FONT, 10), justify='left', anchor='w')
        self._booking_status.pack(fill='x', pady=(12, 0))
        buttons = tk.Frame(form, bg=WHITE)
        buttons.pack(fill='x', pady=(18, 0))
        solid_button(buttons, 'Xác nhận đặt phòng', self._submit_booking).pack(side='right')
        self._footer()

    def _submit_booking(self):
        try:
<<<<<<< Updated upstream
            value['room_id'] = room_id
            if not account:
                self.c.request_guest_booking_otp(value['email'])
                otp_values = form_dialog(self, 'Xác minh email trước khi đặt phòng', [
                    ('otp', 'Mã OTP 6 chữ số gửi tới Gmail', ''),
                ])
                if otp_values is None:
                    return
                value['guest_otp'] = otp_values['otp']
            code = self.c.book(value, online_payment=True)
            from hotel.views.components.booking_payment import show_booking_payment
            self.show_rooms()
            show_booking_payment(self, self.c, code)
=======
            if not self.c.user or self.c.user.get('role') != 'customer':
                self.app.pending_booking_room = self._booking_room
                self.app.show_login()
                return
            value = {key: variable.get().strip()
                     for key, variable in self._booking_fields.items()}
            value['room_id'] = self._booking_room['id']
            code = self.c.book(value)
            self._clear()
            self._banner('GRANDSTAY COLLECTION', 'Đã tiếp nhận đặt phòng',
                         'Thông tin đặt phòng của bạn đã được lưu thành công.')
            done = self._section(45)
            text(done, 'ĐẶT PHÒNG THÀNH CÔNG', 10, GOLD, WHITE, 'bold').pack(anchor='w')
            text(done, f'Mã đặt phòng: {code}', 25, NAVY, WHITE, 'bold').pack(anchor='w', pady=(10, 8))
            text(done, 'Hãy lưu mã đặt phòng và số điện thoại để tra cứu. Lễ tân sẽ xác nhận yêu cầu.',
                 11, MUTED, WHITE, wraplength=780, justify='left').pack(anchor='w', pady=(0, 20))
            solid_button(done, 'Tra cứu đặt phòng', self.show_lookup).pack(side='left')
            solid_button(done, 'Tiếp tục tìm phòng', self.show_rooms, light=True).pack(side='left', padx=12)
            self._footer()
>>>>>>> Stashed changes
        except Exception as exc:
            self._booking_status.configure(text=str(exc), fg='#a33b32')
