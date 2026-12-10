from __future__ import annotations
import tkinter as tk
from collections import Counter
from tkinter import messagebox, ttk
from hotel.views.operations_theme import EDGE, MUTED, WHITE, text
from hotel.views.components.widget_helpers import add_tree, choice_id, date_entry, form_dialog
from hotel.views.components.service_forms import request_service_dialog
from hotel.views.components.service_details import show_booking_services
from hotel.views.components.service_picker import bind_service_table, service_search_key
from hotel.views.pages import TABLE_COLUMNS
from hotel.views.components.service_media import presentation_dialog


class ServicesScreenMixin:
    def _services_tab(self):
        categories = self.c.service_categories()
        items = self.c.service_catalog()
        if not self.admin:
            items = [row for row in items if row['active']]
        category_id = getattr(self, 'service_category_id', None)
        category = next((row for row in categories if row['id'] == category_id), None)
        self.service_category_id = category['id'] if category else None
        self._current_page_callback = lambda: self._show_service_catalog(category['id'] if category else None)

        panel = tk.Frame(self.body, bg=WHITE, highlightbackground=EDGE,
                         highlightthickness=1, padx=16, pady=16)
        panel.pack(fill='both', expand=True)
        from hotel.views.grandstay_ui import label, TEAL, MUTED as UI_MUTED
        header = tk.Frame(panel, bg=WHITE); header.pack(fill='x', pady=(0, 12))
        label(header, 'Danh mục dịch vụ', 17, TEAL, bold=True).pack(side='left')
        label(header, f'{len(categories)} nhóm · {len(items)} dịch vụ', 10, UI_MUTED).pack(side='right')
        if category:
            self._service_items_table(panel, category, items)
        else:
            self._service_categories_table(panel, categories, items)

    def _show_service_catalog(self, category_id=None):
        self.service_category_id = category_id
        self.render('services')

    def _service_categories_table(self, panel, categories, items):
        filters = ttk.Frame(panel)
        filters.pack(fill='x', pady=(0, 10))
        ttk.Label(filters, text='Tìm loại dịch vụ').pack(side='left', padx=(0, 8))
        entry = ttk.Entry(filters, width=28)
        entry.insert(0, getattr(self, 'service_category_query', ''))
        entry.pack(side='left', padx=(0, 8))
        self._button(filters, 'Làm mới', self.render)

        actions = ttk.Frame(panel)
        actions.pack(fill='x', pady=(0, 8))
        if self.admin:
            self._button(actions, 'Thêm loại', lambda: self._edit_service_category(False), True)
            self._button(actions, 'Đổi tên loại', lambda: self._edit_service_category(True))
        self._button(actions, 'Xem dịch vụ', self._open_service_category)
        text(panel, 'Nhấp đúp vào một loại để xem các dịch vụ bên trong.', 10, MUTED, WHITE).pack(anchor='w')
        table = ttk.Frame(panel)
        table.pack(fill='both', expand=True)
        summary = ttk.Label(panel)
        summary.pack(anchor='w', pady=(6, 0))
        counts = Counter(row['category_id'] for row in items)
        category_rows = [dict(row, item_count=counts[row['id']]) for row in categories]

        def search(_event=None):
            self.service_category_query = entry.get()
            query = service_search_key(self.service_category_query)
            self.rows = [row for row in category_rows if query in service_search_key(row['name'])]
            for child in table.winfo_children():
                child.destroy()
            self.tree = add_tree(table, TABLE_COLUMNS['service_categories'], self.rows)
            bind_service_table(self.tree, lambda _item: self._safe(self._open_service_category))
            summary.configure(text=f'{len(self.rows)} loại dịch vụ' if self.rows else 'Không tìm thấy loại dịch vụ.')

        entry.bind('<KeyRelease>', search)
        search()

    def _open_service_category(self):
        category_id = self._chosen()['id']
        self._push_current_page()
        self._show_service_catalog(category_id)

    def _service_items_table(self, panel, category, items):
        actions = ttk.Frame(panel)
        actions.pack(fill='x', pady=(0, 10))
        self._button(actions, '← Danh sách loại', self._go_back)
        self._button(actions, 'Làm mới', self.render)
        if self.admin:
            self._button(actions, 'Thêm dịch vụ', lambda: self._edit_service(False), True)
            self._button(actions, 'Sửa / bật tắt', lambda: self._edit_service(True))
            ttk.Button(actions, text='Xóa dịch vụ', command=lambda: self._safe(self._delete_service),
                       style='Danger.TButton').pack(side='left')
        self._button(actions, 'Xem chi tiết / ảnh', lambda: self._service_presentation(False))
        if self.admin:
            self._button(actions, 'Sửa ảnh & chi tiết', lambda: self._service_presentation(True), True)
        ttk.Label(panel, text=category['name'], style='FormTitle.TLabel').pack(anchor='w')
        self.rows = [row for row in items if row['category_id'] == category['id']]
        columns = [column for column in TABLE_COLUMNS['services'] if column[0] != 'category']
        self.tree = add_tree(panel, columns, self.rows)
        bind_service_table(self.tree, lambda _item: self._safe(lambda: self._service_presentation(False)))
        message = f'{len(self.rows)} dịch vụ' if self.rows else 'Loại này chưa có dịch vụ.'
        ttk.Label(panel, text=message).pack(anchor='w', pady=(6, 0))

    def _service_presentation(self, edit):
        if presentation_dialog(self, self.c, self._chosen(), edit=edit):
            self._done('Đã lưu ảnh và chi tiết dịch vụ.')

    def _edit_service_category(self, edit):
        row = self._chosen() if edit else None
        values = form_dialog(self, 'Đổi tên loại dịch vụ' if edit else 'Thêm loại dịch vụ',
                             [('name', 'Tên loại dịch vụ', row['name'] if row else '')])
        if values is not None:
            self.c.save_service_category(values['name'], row['id'] if row else None)
            if service_search_key(self.service_category_query) not in service_search_key(values['name']):
                self.service_category_query = ''
            self._done()

    def _edit_service(self, edit):
        row = self._chosen() if edit else {}
        categories = {item['id']: f"{item['id']} - {item['name']}" for item in self.c.service_categories()}
        if not categories:
            raise ValueError('Hãy thêm loại dịch vụ trước.')
        category_id = row.get('category_id') if edit else self.service_category_id
        if not edit and category_id not in categories:
            raise ValueError('Loại dịch vụ không còn tồn tại. Hãy làm mới danh mục.')
        values = form_dialog(self, 'Sửa dịch vụ' if edit else 'Thêm dịch vụ',
            [('category', 'Loại dịch vụ', categories.get(category_id, next(iter(categories.values()))),
              list(categories.values())),
             ('name', 'Tên dịch vụ cụ thể', row.get('name', '')),
             ('price', 'Đơn giá (VND)', row.get('price', '50000')),
             ('unit', 'Đơn vị tính', row.get('unit', 'lượt')),
             ('description', 'Mô tả', row.get('description', '')),
             ('requires_schedule', 'Giới hạn suất theo lịch', 'Có' if row.get('requires_schedule') else 'Không', ['Có', 'Không']),
             ('duration_minutes', 'Thời lượng mỗi lượt (phút)', row.get('duration_minutes', 60)),
             ('slot_capacity', 'Số suất phục vụ cùng lúc', row.get('slot_capacity', 1)),
             ('active', 'Đang cung cấp', 'Có' if row.get('active', True) else 'Không', ['Có', 'Không'])],
            locked_fields=() if edit else ('category',))
        if values is not None:
            values['category_id'] = choice_id(values.pop('category'))
            values['active'] = values['active'] == 'Có'
            values['requires_schedule'] = values['requires_schedule'] == 'Có'
            self.c.save_service(values, row.get('id'))
            self._done()

    def _delete_service(self):
        row = self._chosen()
        if messagebox.askyesno('Xóa dịch vụ', f"Xóa dịch vụ «{row['name']}» khỏi danh mục?", parent=self):
            self.c.delete_service(row['id'])
            self._done('Đã xóa dịch vụ.')

    def _request_service(self):
        from hotel.views.components.service_forms import collect_service_cart
        result=request_service_dialog(self,self.c)
        if result is not None:
            paid=collect_service_cart(self,self.c,result)
            self._done('Đã thu đủ tiền các dịch vụ.' if paid else 'Đã tạo yêu cầu. Hãy thu đủ tiền trước khi phục vụ.')

    def _service_order_status(self, status):
        row = self._chosen()
        labels={'confirmed':'Xác nhận khả dụng; khách sẽ thanh toán?', 'in_progress':'Bắt đầu phục vụ?', 'completed':'Xác nhận hoàn thành (không thu lại tiền)?', 'cancelled':'Từ chối/hủy yêu cầu chưa thanh toán?'}
        if not messagebox.askyesno('GrandStay',labels[status],parent=self):return
        self.c.set_service_order_status(row['id'],status)
        self._done('Đã cập nhật yêu cầu dịch vụ.')

    def _collect_service_payment(self, row=None):
        from hotel.views.components.widget_helpers import form_dialog
        row=row or self._chosen()
        if row['status']!='confirmed':raise ValueError('Chọn yêu cầu đang chờ thanh toán.')
        values=form_dialog(self,'Thu đủ tiền dịch vụ tại quầy',[
            ('amount','Số tiền phải thu (VNĐ)',row['amount_raw']),
            ('method','Phương thức','cash',['cash','bank_transfer','card_manual']),
            ('reference','Mã giao dịch ngân hàng/thẻ','')],locked_fields=('amount',))
        if values is None:self.render();return
        if not messagebox.askyesno('Xác nhận thực thu','Đã thực nhận đủ số tiền? Chỉ xác nhận sau khi kiểm tra.',parent=self):self.render();return
        self.c.collect_service_payment(row['id'],values['amount'],values['method'],values['reference'])
        if not self.admin and self.current_tab=='service_orders':
            self.service_order_filters={'status':'paid'};self._service_selected=str(row['id'])
        self._done('Đã thu đủ tiền dịch vụ. Có thể phục vụ.')

    def _service_orders_tab(self):
        saved = getattr(self, 'service_order_filters', {})
        statuses = {'Tất cả': '', 'Chưa hoàn thành': 'open', 'Chờ xác nhận': 'pending', 'Chờ thanh toán': 'confirmed', 'Đã thanh toán':'paid', 'Đang phục vụ':'in_progress',
                    'Đã hoàn thành': 'completed', 'Đã hủy': 'cancelled'}
        query = tk.StringVar(value=saved.get('query', ''))
        status = tk.StringVar(value=next(label for label, value in statuses.items()
                                         if value == saved.get('status', '')))
        date_from = tk.StringVar(value=saved.get('date_from', ''))
        date_to = tk.StringVar(value=saved.get('date_to', ''))
        panel = tk.Frame(self.body, bg=WHITE, padx=12, pady=10, highlightbackground=EDGE, highlightthickness=1)
        panel.pack(fill='x', pady=(0, 10))
        filters = ttk.Frame(panel)
        filters.pack(fill='x')
        ttk.Label(filters, text='Đơn / phòng / khách / SĐT / dịch vụ').grid(row=0, column=0, sticky='w')
        entry = ttk.Entry(filters, textvariable=query, width=23)
        entry.grid(row=0, column=1, padx=(8, 18), pady=5, sticky='w')
        ttk.Label(filters, text='Trạng thái').grid(row=0, column=2, sticky='w')
        ttk.Combobox(filters, textvariable=status, values=list(statuses), state='readonly', width=18).grid(
            row=0, column=3, padx=(8, 0), sticky='w')
        ttk.Label(filters, text='Ngày tạo từ (YYYY-MM-DD, giờ VN)').grid(row=1, column=0, sticky='w')
        date_entry(filters, date_from, 16).grid(row=1, column=1, padx=(8, 18), pady=5, sticky='w')
        ttk.Label(filters, text='Đến ngày').grid(row=1, column=2, sticky='w')
        date_entry(filters, date_to, 16).grid(row=1, column=3, padx=(8, 0), sticky='w')
        actions = ttk.Frame(panel)
        actions.pack(fill='x', pady=(8, 0))

        def apply():
            self.service_order_filters = dict(query=query.get(), status=statuses[status.get()],
                                             date_from=date_from.get(), date_to=date_to.get())
            self.render('service_orders')

        def clear():
            self.service_order_filters = {}
            self.render('service_orders')

        self._button(actions, 'Áp dụng bộ lọc', apply, True)
        self._button(actions, 'Xóa bộ lọc', clear)
        entry.bind('<Return>', lambda _event: self._safe(apply))
        self._table_tab('service_orders')

    def _booking_service_details(self, from_order=False):
        row = self._chosen()
        show_booking_services(self, self.c, row['booking_id'] if from_order else row['id'])
