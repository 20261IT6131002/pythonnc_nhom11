from __future__ import annotations
import tkinter as tk
from datetime import date, timedelta
from tkinter import messagebox, ttk
from hotel.models.common import hotel_today
from hotel.views.operations_theme import ACCENT, BACKGROUND, EDGE, INK, MUTED, NAVY, PANEL_TINT, WHITE, text
from hotel.views.components.widget_helpers import (
    add_tree, booking_date_entry, choice_id, date_entry, error, form_dialog, refresh_booking_dates,
)


class BookingsScreenMixin:
    def _book(self, room_id=None, room_ids=None):
        today = hotel_today()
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
             ('checkin', 'Ngày nhận (YYYY-MM-DD)', search[0] if search else str(today)),
             ('checkout', 'Ngày trả (YYYY-MM-DD)', search[1] if search else str(today + timedelta(days=1))),
             ('guests', 'Số khách', search[2] if search else '2'),
             ('notes', 'Ghi chú', '')], locked_fields=('rooms_label','checkin','checkout','guests') if room_ids and not self.admin else ())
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
            if not self.admin:
                ids=values.get('room_ids') or [values['room_id']]
                quote=self.c.quote_rooms(ids,values['checkin'],values['checkout'],values['guests'])
                if not messagebox.askyesno('Xác nhận tiền phòng',f"Phải thu đủ {quote['total']:,.0f} VNĐ cho {len(quote['nights'])} đêm. Khách hủy hoặc trả sớm không hoàn tiền. Tạo đơn và chuyển sang thu tiền?",parent=self):return
                values['total']=str(quote['total'])
            code = self.c.book(values)
            row = next((x for x in self.c.table('bookings') if x['code'] == code), None)
            if row is None:
                self._done(f'Đã tạo đơn {code}. Tra cứu đơn để thu tiền phòng.'); return
            self._desk_selected = str(row['id'])
            self._desk_filter = 'pending'; self._desk_query = code
            self._on_nav('bookings')
            self._collect_room_payment(row)

    def _available_rooms_page(self):
        if not self.admin:
            self._on_nav('walkin_booking');return
        self._push_current_page()
        self._current_page_callback = self._available_rooms_page
        for child in self.body.winfo_children():
            child.destroy()
        self.tree, self.rows = None, []
        text(self.body, 'Tìm phòng trống', 23, NAVY, BACKGROUND, 'bold').pack(anchor='w', pady=(0, 6))
        text(self.body, 'Danh sách được kiểm tra theo toàn bộ khoảng ngày và số khách; phòng đang được giữ hoặc đã xác nhận sẽ không hiện.',
             10, MUTED, BACKGROUND, wraplength=1000).pack(anchor='w', pady=(0, 16))
        filters = tk.Frame(self.body, bg=WHITE, padx=16, pady=14,
                           highlightbackground=EDGE, highlightthickness=1)
        filters.pack(fill='x')
        today = hotel_today()
        defaults = getattr(self, '_staff_booking_search',
                           (str(today), str(today + timedelta(days=1)), '2'))
        start, end, guests = (tk.StringVar(value=str(value)) for value in defaults)
        refresh_booking_dates(start, end)
        for column, (label, var, width) in enumerate([
                ('Ngày nhận phòng', start, 13), ('Ngày trả phòng', end, 13), ('Số khách', guests, 7)]):
            cell = tk.Frame(filters, bg=WHITE)
            cell.grid(row=0, column=column, sticky='ew', padx=(0, 12), pady=(0, 10))
            ttk.Label(cell, text=label).pack(anchor='w', pady=(0, 5))
            if var in (start, end):
                booking_date_entry(cell, var, start, end, width).pack(fill='x')
            else:
                ttk.Entry(cell, textvariable=var, width=width).pack(fill='x')
        type_choices = ['Tất cả loại phòng'] + [label for _, label in self.c.choices('types')]
        amenity_choices = ['Tất cả tiện nghi'] + [f"{item['id']} - {item['name']}"
                                                  for item in self.c.amenity_options()]
        room_type = tk.StringVar(value=type_choices[0])
        amenity = tk.StringVar(value=amenity_choices[0])
        min_price, max_price = tk.StringVar(), tk.StringVar()
        for grid_row, column, label, var, options in [
                (0, 3, 'Loại phòng', room_type, type_choices), (1, 0, 'Tiện nghi', amenity, amenity_choices)]:
            cell = tk.Frame(filters, bg=WHITE)
            cell.grid(row=grid_row, column=column, sticky='ew', padx=(0, 12), pady=(0, 10))
            ttk.Label(cell, text=label).pack(anchor='w', pady=(0, 5))
            ttk.Combobox(cell, textvariable=var, values=options, state='readonly',
                         width=16).pack(fill='x')
        for column, (label, var) in enumerate([('Giá từ', min_price), ('Giá đến', max_price)], 1):
            cell = tk.Frame(filters, bg=WHITE)
            cell.grid(row=1, column=column, sticky='ew', padx=(0, 12), pady=(0, 10))
            ttk.Label(cell, text=label).pack(anchor='w', pady=(0, 5))
            ttk.Entry(cell, textvariable=var, width=12).pack(fill='x')
        filters.columnconfigure((0, 1, 3), weight=1)

        result_panel = tk.Frame(self.body, bg=BACKGROUND)
        result_panel.pack(fill='both', expand=True, pady=(10, 0))
        canvas = tk.Canvas(result_panel, bg=BACKGROUND, highlightthickness=0, yscrollincrement=24)
        scrollbar = ttk.Scrollbar(result_panel, command=canvas.yview)
        scrollbar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        canvas.configure(yscrollcommand=scrollbar.set)
        results = tk.Frame(canvas, bg=BACKGROUND)
        results_window = canvas.create_window((0, 0), window=results, anchor='nw')
        results.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure(results_window, width=event.width))
        results.columnconfigure((0, 1), weight=1, uniform='room-cards')

        def wheel(event):
            up = getattr(event, 'num', None) == 4 or getattr(event, 'delta', 0) > 0
            canvas.yview_scroll(-2 if up else 2, 'units')

        def bind_scroll(widget):
            for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(event, wheel, add='+')
            for child in widget.winfo_children():
                bind_scroll(child)

        bind_scroll(canvas)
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
            multi_button.configure(state='disabled', text='Tạo một đơn gồm 0 phòng')
            canvas.yview_moveto(0)
            self._staff_booking_search = (start.get().strip(), end.get().strip(), guests.get().strip())
            try:
                type_id = choice_id(room_type.get()) if room_type.get() != type_choices[0] else None
                amenity_id = choice_id(amenity.get()) if amenity.get() != amenity_choices[0] else None
                rooms = self.c.available(start.get().strip(), end.get().strip(), 1,
                    room_type_id=type_id, amenity_id=amenity_id,
                    min_price=min_price.get(), max_price=max_price.get())
                if not rooms:
                    empty = text(results, 'Không có phòng trống phù hợp trong khoảng thời gian này.',
                                 11, MUTED, BACKGROUND)
                    empty.grid(row=0, column=0, columnspan=2, sticky='w', padx=10, pady=20)
                    bind_scroll(empty)
                    return
                for index, room in enumerate(rooms):
                    card = tk.Frame(results, bg=WHITE, highlightbackground=EDGE,
                                    highlightthickness=1, padx=14, pady=14)
                    card.grid(row=index // 2, column=index % 2, sticky='nsew', padx=6, pady=6)
                    picture = tk.Frame(card, bg=PANEL_TINT, height=138)
                    picture.pack(fill='x', pady=(0, 11))
                    picture.pack_propagate(False)
                    self._room_photo(picture, room.get('image_path'), 310, 135)
                    text(card, f"{room['type']} · Phòng {room['number']}", 14,
                         NAVY, WHITE, 'bold').pack(anchor='w')
                    text(card, f"Tầng {room['floor']} · {room['area_sqm']} m² · Tối đa {room['capacity']} khách",
                         9, ACCENT, WHITE, 'bold').pack(anchor='w', pady=(5, 3))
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
                    bind_scroll(card)
            except Exception as exc:
                error(self, exc)

        controls = ttk.Frame(filters)
        controls.grid(row=2, column=0, columnspan=4, sticky='ew', pady=(2, 0))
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
        if target=='checked_in' and not messagebox.askyesno('Xác nhận khách đã đến', f"Mã {row['code']} · Phòng {row['room']}\nĐã đối chiếu danh tính và kiểm tra phòng sẵn sàng?",parent=self):return
        try:
            self.c.set_booking_status(row['id'], target, enforce_schedule=True)
        except ValueError as exc:
            if target != 'checked_in' or 'Chỉ được nhận phòng' not in str(exc) or not messagebox.askyesno('Nhận phòng sớm',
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
        ], locked_fields=('checkin',) if row['status'] == 'checked_in' else ())
        if values is not None:
            preview=self.c.reschedule_preview(row['id'],values['checkin'],values['checkout'])
            if not messagebox.askyesno('Xác nhận đổi ngày',f"Tiền phòng: {preview['old']:,.0f}đ → {preview['new']:,.0f}đ\nChênh lệch: {preview['delta']:+,.0f}đ\nTiếp tục?",parent=self):return
            self.c.reschedule(row['id'], values['checkin'], values['checkout'])
            balance = self.c.booking_balance(row['id'])
            self._done(f"Đã cập nhật ngày đặt phòng.\nTiền phòng theo đơn: {balance['total']:,.0f}đ\nĐã thu ròng: {balance['paid']:,.0f}đ\nCòn phải thu: {balance['due']:,.0f}đ · Tiền thừa: {balance['excess']:,.0f}đ\nGiao dịch cũ được giữ nguyên.")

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
            preview = self.c.transfer_preview(row['id'], choice_id(values['target']), source_id)
            if not messagebox.askyesno('Xác nhận đổi phòng', f"Tiền phòng cũ: {preview['old']:,.0f}đ\nTiền phòng mới: {preview['new']:,.0f}đ\nChênh lệch: {preview['delta']:+,.0f}đ\nÁp dụng chênh lệch biểu giá cho các đêm còn lại. Xác nhận?", parent=self): return
            self.c.transfer_room(row['id'], choice_id(values['target']), values['reason'], source_id)
            history = self.c.stay_history(row['id'])
            detail = '\n'.join(f"{item['room']}: {item['started_at']} → {item['ended_at'] or 'đang ở'}"
                               for item in history)
            balance=self.c.booking_balance(row['id'])
            self._done(f"Đã chuyển phòng. Còn phải thu tiền phòng: {balance['due']:,.0f}đ · Tiền thừa: {balance['excess']:,.0f}đ\n" + detail)

    def _mark_no_show(self):
        row = self._chosen()
        if row['status'] != 'confirmed':
            raise ValueError('Chỉ đánh dấu khách không đến cho đơn đã xác nhận.')
        if not messagebox.askyesno('Xác nhận khách không đến',
                f"Đánh dấu đơn {row['code']} là khách không đến? Phòng sẽ được giải phóng; tiền phòng đã thu không hoàn lại.",
                parent=self.winfo_toplevel()):
            return
        self.c.set_booking_status(row['id'], 'no_show')
        self._done(f"Đã đánh dấu đơn {row['code']} là khách không đến; phòng được giải phóng.")

    def _room_map_page(self):
        from hotel.views.receptionist.room_board import room_board
        room_board(self)

    def _status(self):
        row = self._chosen()
        statuses = (['cancelled'] if row['status'] == 'expired' else
                    ['confirmed', 'checked_in', 'checked_out', 'cancelled'])
        current_status = 'hết hạn' if row['status'] == 'expired' else row['status']
        values = form_dialog(self, 'Chuyển trạng thái đặt phòng',
            [('status', f"Đơn {row['code']} đang {current_status}", statuses[0], statuses)])
        if values is not None:
            if values['status'] == 'cancelled' and not messagebox.askyesno('Hủy phòng', 'Khách hủy phòng không được hoàn lại tiền phòng đã thanh toán. Xác nhận hủy?', parent=self): return
            self.c.set_booking_status(row['id'], values['status'], enforce_schedule=True)
            self._done(f"Đơn {row['code']} đã chuyển sang {values['status']}.")

    def _booking_deposit(self):
        return self._collect_room_payment(self._chosen())

    def _collect_room_payment(self, row):
        info = self.c.lookup(row['code'], row['phone'])
        if info.get('online_payment') and info.get('online_payment_state') != 'verified':
            raise ValueError('Đơn online cần hoàn tất VNPay; không ghi nhận thu tại quầy thay thế.')
        amount = self.c.suggested_deposit(row['id'])
        if amount <= 0:
            if row['status'] == 'pending':
                self.c.set_booking_status(row['id'], 'confirmed')
                self._done('Đơn đã thanh toán đủ, đã xác nhận.')
            else: self._done('Đơn đã thanh toán đủ tiền phòng.')
            return
        methods = ['bank_transfer'] if info.get('online_payment') else ['cash', 'bank_transfer', 'card_manual']
        values = form_dialog(self, f"Thanh toán 100% tiền phòng · {row['code']}",
            [('amount', 'Toàn bộ số tiền còn thiếu (VND)', format(amount, 'f')),
             ('method', 'Phương thức thu', methods[0], methods),
             ('reference', 'Mã giao dịch ngân hàng/thẻ (nếu có)', ''),
             ('notes', 'Ghi chú', '')], locked_fields=('amount',))
        if values is None:
            self._done(f"Đơn {row['code']} đã lưu; chưa được nhận phòng nếu chưa thu đủ tiền."); return
        if not messagebox.askyesno('Xác nhận thực thu', f"Đã thực nhận đủ {amount:,.0f} VND? Chỉ xác nhận khi đã kiểm tra tiền thực tế và khách đã được thông báo chính sách hủy không hoàn tiền.", parent=self): return
        self.c.record_deposit(row['id'], values['amount'], values['method'], values['reference'], values['notes'])
        if not self.admin:
            self._desk_filter='arrivals';self._desk_query=row['code'];self._desk_selected=str(row['id'])
        self._done(f"Đã thu đủ tiền phòng cho đơn {row['code']}. Có thể nhận phòng theo lịch.")

    def _calendar(self):
        top = tk.Frame(self.body, bg=WHITE, padx=12, pady=8, highlightbackground=EDGE, highlightthickness=1)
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
