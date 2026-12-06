from __future__ import annotations
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk, filedialog, messagebox
from hotel.views.components.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT, INK, MUTED, NAVY, SIDEBAR, SIDEBAR_HOVER, WHITE, brand, hotel_art, solid_button, text)
from hotel.views.components.widget_helpers import (add_tree, choice_id, date_entry, error, form_dialog, success)


class BookingsScreenMixin:
    def _book(self, room_id=None, room_ids=None):
        today = date.today()
        room_choices = self.c.choices('rooms')
        choices = [label for _, label in room_choices]
        search = getattr(self, '_staff_booking_search', None)
        selected = next((label for row_id, label in room_choices if row_id == room_id),
                        choices[0] if choices else '')
        selected_labels = [label for row_id, label in room_choices if room_ids and row_id in room_ids]
        room_fields = ([('rooms_label', 'Các phòng trong đơn', ', '.join(selected_labels))]
                       if room_ids else [('room_id', 'Phòng', selected, choices)])
        values = form_dialog(self, 'Đặt phòng tại quầy lễ tân',
            [('name', 'Họ tên khách', ''), ('phone', 'Điện thoại', ''),
             ('email', 'Email', '')] + room_fields + [
             ('checkin', 'Ngày nhận (YYYY-MM-DD)', search[0] if search else str(today + timedelta(days=1))),
             ('checkout', 'Ngày trả (YYYY-MM-DD)', search[1] if search else str(today + timedelta(days=3))),
             ('guests', 'Số khách', search[2] if search else '2'), ('promotion_code', 'Mã khuyến mãi (nếu có)', ''),
             ('notes', 'Ghi chú', '')])
        if values is not None:
            if room_ids:
                values.pop('rooms_label', None)
                values['room_ids'] = list(room_ids)
            else:
                values['room_id'] = choice_id(values['room_id'])
            matches = self.c.find_customers_by_phone(values['phone'])
            if matches:
                choices = ['Tạo hồ sơ mới (khách vãng lai)'] + [
                    f"{row['id']} - {row['name']} ({row['phone']})" for row in matches]
                chosen = form_dialog(self, 'Đã tìm thấy hồ sơ theo số điện thoại', [
                    ('profile', 'Hãy đối chiếu danh tính rồi chọn hồ sơ', choices[0], choices),
                ])
                if chosen is None:
                    return
                if chosen['profile'] != choices[0]:
                    if not messagebox.askyesno('Xác minh khách tại quầy',
                            'Bạn đã đối chiếu danh tính người đặt phòng với hồ sơ cũ?\n'
                            'Chỉ chọn Có khi chắc chắn đúng người.',
                            parent=self.winfo_toplevel()):
                        return
                    values['customer_id'] = choice_id(chosen['profile'])
            code = self.c.book(values)
            self._done(f'Đặt phòng thành công: {code}\nTrạng thái: confirmed.\n'
                       'Hệ thống đã kiểm tra phòng trống trong toàn bộ khoảng ngày.')

    def _available_rooms_page(self):
        self._push_current_page()
        self._current_page_callback = self._available_rooms_page
        for child in self.body.winfo_children():
            child.destroy()
        self.tree, self.rows = None, []
        text(self.body, 'TÌM PHÒNG TRỐNG', 9, '#a68255', BACKGROUND, 'bold').pack(anchor='w')
        text(self.body, 'Chọn phòng phù hợp cho khách', 23, NAVY, BACKGROUND, 'bold').pack(anchor='w', pady=(6, 8))
        text(self.body, 'Danh sách được kiểm tra theo toàn bộ khoảng ngày và số khách; phòng đang được giữ hoặc đã xác nhận sẽ không hiện.',
             10, MUTED, BACKGROUND, wraplength=1000).pack(anchor='w', pady=(0, 16))
        filters = tk.Frame(self.body, bg=WHITE, padx=16, pady=14,
                           highlightbackground=EDGE, highlightthickness=1)
        filters.pack(fill='x')
        today = date.today()
        defaults = getattr(self, '_staff_booking_search',
                           (str(today + timedelta(days=1)), str(today + timedelta(days=3)), '2'))
        start, end, guests = (tk.StringVar(value=str(value)) for value in defaults)
        for label, var, width in [('Ngày nhận (YYYY-MM-DD)', start, 16),
                                  ('Ngày trả (YYYY-MM-DD)', end, 16), ('Số khách', guests, 7)]:
            cell = tk.Frame(filters, bg=WHITE)
            cell.pack(side='left', padx=(0, 14))
            ttk.Label(cell, text=label).pack(anchor='w', pady=(0, 5))
            if var in (start, end):
                date_entry(cell, var, width).pack()
            else:
                ttk.Entry(cell, textvariable=var, width=width).pack(ipady=5)
        type_choices = ['Tất cả loại phòng'] + [label for _, label in self.c.choices('types')]
        amenity_choices = ['Tất cả tiện nghi'] + [f"{item['id']} - {item['name']}"
                                                  for item in self.c.amenity_options()]
        room_type = tk.StringVar(value=type_choices[0])
        amenity = tk.StringVar(value=amenity_choices[0])
        min_price, max_price = tk.StringVar(), tk.StringVar()
        for label, var, options in [('Loại phòng', room_type, type_choices),
                                    ('Tiện nghi', amenity, amenity_choices)]:
            cell = tk.Frame(filters, bg=WHITE)
            cell.pack(side='left', padx=(0, 14))
            ttk.Label(cell, text=label).pack(anchor='w', pady=(0, 5))
            ttk.Combobox(cell, textvariable=var, values=options, state='readonly',
                         width=20).pack(ipady=4)
        for label, var in [('Giá từ', min_price), ('Giá đến', max_price)]:
            cell = tk.Frame(filters, bg=WHITE)
            cell.pack(side='left', padx=(0, 12))
            ttk.Label(cell, text=label).pack(anchor='w', pady=(0, 5))
            ttk.Entry(cell, textvariable=var, width=13).pack(ipady=5)
        results = tk.Frame(self.body, bg=BACKGROUND)
        results.pack(fill='both', expand=True, pady=(15, 0))
        selected_room_ids = set()
        multi_button = None

        def book_selected_rooms():
            if not selected_room_ids:
                error(self, ValueError('Chọn ít nhất một phòng cho đơn nhiều phòng.'))
                return
            self._book(room_ids=sorted(selected_room_ids))

        def search_rooms():
            for child in results.winfo_children():
                child.destroy()
            selected_room_ids.clear()
            multi_button.configure(state='disabled')
            self._staff_booking_search = (start.get().strip(), end.get().strip(), guests.get().strip())
            try:
                type_id = choice_id(room_type.get()) if room_type.get() != type_choices[0] else None
                amenity_id = choice_id(amenity.get()) if amenity.get() != amenity_choices[0] else None
                rooms = self.c.available(start.get().strip(), end.get().strip(), guests.get().strip(),
                    room_type_id=type_id, amenity_id=amenity_id,
                    min_price=min_price.get(), max_price=max_price.get())
                if not rooms:
                    text(results, 'Không có phòng trống phù hợp trong khoảng thời gian này.',
                         12, MUTED, BACKGROUND).pack(anchor='w', padx=10, pady=20)
                    return
                for index, room in enumerate(rooms):
                    card = tk.Frame(results, bg=WHITE, highlightbackground=EDGE,
                                    highlightthickness=1, padx=14, pady=14)
                    card.grid(row=index // 3, column=index % 3, sticky='nsew', padx=7, pady=7)
                    results.grid_columnconfigure(index % 3, weight=1, uniform='staffroom')
                    picture = tk.Frame(card, bg='#eaf0f5', height=155)
                    picture.pack(fill='x', pady=(0, 11))
                    picture.pack_propagate(False)
                    self._room_photo(picture, room.get('image_path'), 310, 150)
                    text(card, f"{room['type']} · Phòng {room['number']}", 14,
                         NAVY, WHITE, 'bold').pack(anchor='w')
                    text(card, f"Tầng {room['floor']} · {room['area_sqm']} m² · Tối đa {room['capacity']} khách",
                         9, GOLD, WHITE, 'bold').pack(anchor='w', pady=(5, 3))
                    text(card, room.get('description') or 'Chưa có mô tả.', 9,
                         MUTED, WHITE, wraplength=300, justify='left').pack(anchor='w', pady=(0, 8))
                    text(card, 'Tiện nghi: ' + (', '.join(room.get('amenities', [])) or 'Chưa khai báo'),
                         9, INK, WHITE, wraplength=300, justify='left').pack(anchor='w', pady=(0, 8))
                    text(card, room['price'] + ' / đêm', 12, NAVY, WHITE,
                         'bold').pack(anchor='w', pady=(0, 9))
                    selected_var = tk.BooleanVar(value=False)
                    def toggle_room(rid=room['id'], var=selected_var):
                        if var.get():
                            selected_room_ids.add(rid)
                        else:
                            selected_room_ids.discard(rid)
                        multi_button.configure(state='normal' if selected_room_ids else 'disabled',
                            text=f"Tạo một đơn gồm {len(selected_room_ids)} phòng")
                    ttk.Checkbutton(card, text='Chọn cho đơn nhiều phòng',
                                    variable=selected_var, command=toggle_room).pack(anchor='w', pady=(0, 7))
                    ttk.Button(card, text='Chọn phòng này',
                               command=lambda rid=room['id']: self._book(rid),
                               style='Accent.TButton').pack(anchor='e')
            except Exception as exc:
                error(self, exc)

        controls = ttk.Frame(filters)
        controls.pack(side='left', padx=(8, 0), pady=(17, 0))
        ttk.Button(controls, text='Tìm phòng trống', command=search_rooms,
                   style='Accent.TButton').pack(side='left', padx=(0, 8))
        ttk.Button(controls, text='← Quay lại đơn đặt',
                   command=self._go_back).pack(side='left')
        multi_button = ttk.Button(controls, text='Tạo một đơn gồm 0 phòng',
                                  command=book_selected_rooms, state='disabled')
        multi_button.pack(side='left', padx=(8, 0))
        search_rooms()

    def _booking_transition(self, target):
        row = self._chosen()
        expected = {'confirmed': 'pending', 'checked_in': 'confirmed', 'checked_out': 'checked_in'}[target]
        if row['status'] != expected:
            labels = {'confirmed': 'đang chờ xác nhận', 'checked_in': 'đã xác nhận',
                      'checked_out': 'đang lưu trú'}
            raise ValueError(f"Chỉ thực hiện thao tác này với đơn {labels[target]}.")
        try:
            self.c.set_booking_status(row['id'], target, enforce_schedule=True)
        except ValueError as exc:
            if target != 'checked_in' or not messagebox.askyesno('Nhận phòng sớm',
                    f'{exc}\n\nBạn có xác nhận cho khách nhận phòng sớm không?',
                    parent=self.winfo_toplevel()):
                raise
            self.c.set_booking_status(row['id'], target, enforce_schedule=True, allow_early=True)
        captions = {'confirmed': 'Đã xác nhận đơn đặt phòng.',
                    'checked_in': 'Đã check-in; thời điểm nhận thực tế đã được ghi nhận.',
                    'checked_out': 'Đã check-out; thời điểm trả thực tế đã được ghi nhận.'}
        self._done(captions[target])

    def _reschedule_booking(self):
        row = self._chosen()
        if row['status'] not in ('pending', 'confirmed', 'checked_in'):
            raise ValueError('Chỉ đổi ngày cho đơn đang hiệu lực hoặc khách đang lưu trú.')
        values = form_dialog(self, f"Đổi ngày / gia hạn đơn {row['code']}", [
            ('checkin', 'Ngày nhận mới (YYYY-MM-DD)', row['checkin']),
            ('checkout', 'Ngày trả mới (YYYY-MM-DD)', row['checkout']),
        ])
        if values is not None:
            self.c.reschedule(row['id'], values['checkin'], values['checkout'])
            self._done('Đã cập nhật ngày đặt phòng. Giá phòng được tính lại theo biểu giá hiện hành.')

    def _transfer_booking_room(self):
        row = self._chosen()
        if row['status'] != 'checked_in':
            raise ValueError('Chỉ đổi phòng cho đơn đang lưu trú.')
        sources = self.c.booking_room_options(row['id'])
        source_choices = [f"{item['id']} - {item['label']}" for item in sources]
        selected = form_dialog(self, 'Chọn phòng khách đang ở', [
            ('source', 'Phòng cần chuyển', source_choices[0], source_choices)])
        if selected is None:
            return
        source_id = choice_id(selected['source'])
        targets = self.c.transfer_options(row['id'], source_id)
        target_choices = [f"{item['id']} - {item['label']}" for item in targets]
        if not target_choices:
            raise ValueError('Không có phòng trống phù hợp cho thời gian lưu trú còn lại.')
        values = form_dialog(self, f"Chuyển phòng đơn {row['code']}", [
            ('target', 'Phòng trống đích', target_choices[0], target_choices),
            ('reason', 'Lý do chuyển phòng', 'Theo yêu cầu khách'),
        ])
        if values is not None:
            self.c.transfer_room(row['id'], choice_id(values['target']), values['reason'], source_id)
            history = self.c.stay_history(row['id'])
            detail = '\n'.join(f"{item['room']}: {item['started_at']} → {item['ended_at'] or 'đang ở'}"
                               for item in history)
            self._done('Đã chuyển phòng. Lịch sử phòng cũ được giữ lại.\n' + detail)

    def _mark_no_show(self):
        row = self._chosen()
        if row['status'] != 'confirmed':
            raise ValueError('Chỉ đánh dấu khách không đến cho đơn đã xác nhận.')
        if not messagebox.askyesno('Xác nhận khách không đến',
                f"Đánh dấu đơn {row['code']} là khách không đến? Phòng sẽ được giải phóng.",
                parent=self.winfo_toplevel()):
            return
        self.c.set_booking_status(row['id'], 'no_show')
        self._done(f"Đã đánh dấu đơn {row['code']} là khách không đến; phòng được giải phóng.")

    def _room_map_page(self):
        self._push_current_page()
        self._current_page_callback = self._room_map_page
        for child in self.body.winfo_children():
            child.destroy()
        self.tree, self.rows = None, []
        text(self.body, 'SƠ ĐỒ PHÒNG', 9, '#a68255', BACKGROUND, 'bold').pack(anchor='w')
        text(self.body, 'Trạng thái phòng theo ngày', 23, NAVY, BACKGROUND, 'bold').pack(anchor='w', pady=(6, 14))
        controls = tk.Frame(self.body, bg=WHITE, padx=14, pady=12)
        controls.pack(fill='x')
        day = tk.StringVar(value=str(date.today()))
        ttk.Label(controls, text='Ngày xem (YYYY-MM-DD)').pack(side='left', padx=(0, 8))
        date_entry(controls, day, 16).pack(side='left', padx=(0, 12))
        content = tk.Frame(self.body, bg=BACKGROUND)
        content.pack(fill='both', expand=True, pady=(12, 0))

        def load():
            for child in content.winfo_children():
                child.destroy()
            try:
                rooms = self.c.room_map(day.get().strip())
                colors = {'available': '#e8f7ed', 'reserved': '#fff4da',
                          'occupied': '#eaf1fc', 'inactive': '#f2eeee'}
                labels = {'available': 'TRỐNG', 'reserved': 'ĐÃ ĐẶT',
                          'occupied': 'ĐANG Ở', 'inactive': 'NGỪNG KINH DOANH'}
                if not rooms:
                    text(content, 'Chưa có phòng trong hệ thống.', 11, MUTED, BACKGROUND).pack(anchor='w')
                for index, room in enumerate(rooms):
                    card = tk.Frame(content, bg=WHITE, highlightbackground=EDGE,
                                    highlightthickness=1, padx=12, pady=12)
                    card.grid(row=index // 4, column=index % 4, sticky='nsew', padx=6, pady=6)
                    content.grid_columnconfigure(index % 4, weight=1, uniform='roommap')
                    picture = tk.Frame(card, bg='#eaf0f5', height=115)
                    picture.pack(fill='x', pady=(0, 8))
                    picture.pack_propagate(False)
                    self._room_photo(picture, room.get('image_path'), 220, 110)
                    tk.Label(card, text=f"Phòng {room['number']} · {room['type']}",
                             bg=WHITE, fg=NAVY, font=(FONT, 12, 'bold')).pack(anchor='w')
                    tk.Label(card, text=f"Tầng {room['floor']} · {room['area_sqm']} m² · {room['capacity']} khách",
                             bg=WHITE, fg=MUTED, font=(FONT, 9)).pack(anchor='w', pady=(4, 6))
                    tk.Label(card, text=labels[room['status']], bg=colors[room['status']],
                             fg=NAVY, font=(FONT, 9, 'bold'), padx=8, pady=5).pack(anchor='w')
                    if room['booking_code']:
                        tk.Label(card, text=f"{room['booking_code']} · {room['customer']}",
                                 bg=WHITE, fg=INK, font=(FONT, 8), wraplength=230,
                                 justify='left').pack(anchor='w', pady=(6, 0))
            except Exception as exc:
                error(self, exc)

        ttk.Button(controls, text='Cập nhật sơ đồ', command=load,
                   style='Accent.TButton').pack(side='left')
        ttk.Button(controls, text='Tìm phòng trống theo ngày',
                   command=self._available_rooms_page).pack(side='left', padx=8)
        ttk.Button(controls, text='← Quay lại danh sách phòng',
                   command=self._go_back).pack(side='left')
        load()

    def _status(self):
        row = self._chosen()
        statuses = (['cancelled'] if row['status'] == 'expired' else
                    ['confirmed', 'checked_in', 'checked_out', 'cancelled'])
        current_status = 'hết hạn' if row['status'] == 'expired' else row['status']
        values = form_dialog(self, 'Chuyển trạng thái đặt phòng',
            [('status', f"Đơn {row['code']} đang {current_status}", statuses[0], statuses)])
        if values is not None:
            self.c.set_booking_status(row['id'], values['status'], enforce_schedule=True)
            self._done(f"Đơn {row['code']} đã chuyển sang {values['status']}.")

    def _usage(self):
        row = self._chosen()
        choices = [label for _, label in self.c.choices('services')]
        values = form_dialog(self, 'Ghi nhận dịch vụ phát sinh',
            [('service', f"Đơn {row['code']} / Dịch vụ", choices[0] if choices else '', choices),
             ('quantity', 'Số lượng', '1')])
        if values is not None:
            self.c.add_usage(row['id'], choice_id(values['service']), values['quantity'])
            self._done('Đã ghi nhận dịch vụ cho khách đang lưu trú.')

    def _booking_deposit(self):
        row = self._chosen()
        values = form_dialog(self, f"Thu tiền đặt cọc đơn #{row['code']} (Phòng {row['room']})",
            [('amount', 'Số tiền đặt cọc (VND)', ''),
             ('method', 'Phương thức thu', 'cash', ['cash', 'bank_transfer', 'card_manual']),
             ('reference', 'Mã tham chiếu / Số tài khoản', ''),
             ('notes', 'Ghi chú', '')])
        if values is not None:
            dep_id = self.c.record_deposit(row['id'], values['amount'], values['method'],
                                           values['reference'], values['notes'])
            self._done(f"Đã ghi nhận tiền đặt cọc thành công cho đơn {row['code']}.")

    def _booking_refund(self):
        row = self._chosen()
        suggest = self.c.suggest_refund(row['id'])
        limit = suggest['refundable_limit']
        if limit <= 0:
            raise ValueError(f"Đơn {row['code']} chưa có khoản thanh toán hay tiền cọc nào để hoàn lại.")

        values = form_dialog(self, f"Xử lý hoàn tiền cho đơn #{row['code']}",
            [('policy', 'Quy định khách sạn', suggest['policy']),
             ('amount', f"Số tiền hoàn (Tối đa {limit:,.0f} VND)", str(int(suggest['suggested_amount']))),
             ('method', 'Hình thức hoàn', 'bank_transfer', ['bank_transfer', 'cash', 'card_manual']),
             ('reason', 'Lý do hoàn tiền', 'Khách hủy phòng / Trả cọc')])
        if values is not None:
            ref_id = self.c.record_refund(row['id'], values['amount'], values['method'], values['reason'])
            self._done(f"Đã hoàn {values['amount']} VND thành công cho đơn {row['code']} (Mã phiếu: REF-{ref_id}).")

    def _calendar(self):
        top = ttk.Frame(self.body)
        top.pack(fill='x')
        start = tk.StringVar(value=str(date.today()))
        days = tk.StringVar(value='7')
        ttk.Label(top, text='Bắt đầu (YYYY-MM-DD)').pack(side='left', padx=(0, 7))
        date_entry(top, start, 16).pack(side='left', padx=(0, 15))
        ttk.Label(top, text='Khoảng ngày').pack(side='left', padx=(0, 7))
        ttk.Combobox(top, textvariable=days, values=['7', '14', '30'], state='readonly',
                     width=5).pack(side='left', padx=(0, 15))
        content = ttk.Frame(self.body)
        content.pack(fill='both', expand=True, pady=(12, 0))

        def load():
            for child in content.winfo_children():
                child.destroy()
            dates, rows = self.c.calendar(start.get(), int(days.get()))
            columns = [('room', 'Phòng', 85)] + [(f'd{i}', label, 145)
                                                for i, label in enumerate(dates)]
            normalized = [dict(room=r['room'], **{f'd{i}': x for i, x in enumerate(r['cells'])})
                          for r in rows]
            add_tree(content, columns, normalized, height=18, row_key='room')

        self._button(top, 'Xem lịch', load, True)
        ttk.Label(self.body, text='“Trống” là có thể bán; mã BK-... là ngày đã giữ/đang ở;'
                  ' “—” là phòng đã ngừng hoạt động.').pack(anchor='w', pady=(9, 0))
        load()
