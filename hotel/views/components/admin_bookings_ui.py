from __future__ import annotations
import tkinter as tk
from tkinter import ttk
from datetime import date, datetime
from hotel.models.common import hotel_today
from hotel.views.operations_theme import BACKGROUND, EDGE, WHITE, NAVY, MUTED, PANEL_TINT, ACCENT
from hotel.views.components.presentation import matches
from hotel.views.components.widget_helpers import add_tree, pretty
from hotel.views.components.booking_detail import staff_detail
from hotel.views.components.service_details import show_booking_services


def day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value or '').strip()
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def render_admin_bookings(view):
    parent = view.body
    all_rows = [dict(r) for r in view.c.table('bookings')]
    today = hotel_today()
    shell = tk.Frame(parent, bg=BACKGROUND)
    shell.pack(fill='both', expand=True)

    def label(parent, value, *, bg=WHITE, fg=NAVY, size=9, bold=False, **kwargs):
        return tk.Label(parent, text=value, bg=bg, fg=fg,
                        font=('Segoe UI', size, 'bold' if bold else 'normal'), **kwargs)

    def action(parent, caption, callback, primary=False):
        return tk.Button(parent, text=caption, command=lambda: view._safe(callback),
                         bg=ACCENT if primary else PANEL_TINT,
                         fg=WHITE if primary else NAVY,
                         activebackground=NAVY if primary else '#eadbd8',
                         activeforeground=WHITE if primary else NAVY,
                         relief='flat', bd=0, highlightthickness=1,
                         highlightbackground=ACCENT if primary else EDGE,
                         font=('Segoe UI', 9, 'bold' if primary else 'normal'),
                         cursor='hand2', padx=11, pady=7, takefocus=True)

    def money_text(row):
        return row.get('estimate') or row.get('total') or row.get('payment') or ''

    def filter_rows(rows, query='', status='Tất cả'):
        status_map = {
            'Chờ xác nhận': 'pending', 'Đã xác nhận': 'confirmed', 'Đang ở': 'checked_in',
            'Đã trả phòng': 'checked_out', 'Đã hủy': 'cancelled', 'Hết hạn': 'expired', 'Không đến': 'no_show',
        }
        key = status_map.get(status)
        out = []
        for row in rows:
            if query and not matches(query, (row.get(k, '') for k in ('code', 'customer', 'room', 'phone'))):
                continue
            if key and row.get('status') != key:
                continue
            out.append(dict(row,
                status_label=pretty(row.get('status')),
                room_total=money_text(row)))
        return out

    stats = tk.Frame(shell, bg=BACKGROUND)
    stats.pack(fill='x', pady=(0, 9))
    metrics = [
        ('Tổng đơn', len(all_rows), ACCENT),
        ('Chờ xác nhận', sum(r.get('status') == 'pending' for r in all_rows), '#9a611b'),
        ('Đang lưu trú', sum(r.get('status') == 'checked_in' for r in all_rows), '#236449'),
        ('Trả hôm nay', sum(day(r.get('checkout')) == today and r.get('status') == 'checked_in' for r in all_rows), '#8b3d3d'),
    ]
    for index, (caption, value, color) in enumerate(metrics):
        stats.columnconfigure(index, weight=1, uniform='booking-metrics')
        card = tk.Frame(stats, bg=WHITE, highlightbackground=EDGE, highlightthickness=1)
        card.grid(row=0, column=index, sticky='nsew', padx=(0 if index == 0 else 6, 0), pady=0)
        tk.Frame(card, bg=color, width=3).pack(side='left', fill='y')
        inner = tk.Frame(card, bg=WHITE, padx=9, pady=6)
        inner.pack(fill='both', expand=True)
        label(inner, str(value), fg=color, size=18, bold=True).pack(side='left', padx=(0, 8))
        label(inner, caption, fg=MUTED, size=9, anchor='w', justify='left', wraplength=90).pack(side='left', fill='x', expand=True)

    panel = tk.Frame(shell, bg=WHITE, padx=12, pady=12, highlightbackground=EDGE, highlightthickness=1)
    panel.pack(fill='both', expand=True)

    filters = tk.Frame(panel, bg=WHITE)
    filters.pack(fill='x', pady=(0, 8))
    query = tk.StringVar(master=panel)
    status = tk.StringVar(master=panel, value='Tất cả')
    count_text = tk.StringVar(master=panel)
    filter_box = tk.Frame(filters, bg=WHITE)
    filter_box.pack(side='left', fill='x', expand=True)
    filter_box.columnconfigure(1, weight=1)

    status_box = tk.Frame(filter_box, bg=WHITE)
    status_box.grid(row=0, column=0, sticky='w', padx=(0, 10))
    label(status_box, 'Trạng thái', fg=MUTED, anchor='w').pack(fill='x', pady=(0, 3))
    status_combo = ttk.Combobox(status_box, textvariable=status,
                                values=('Tất cả', 'Chờ xác nhận', 'Đã xác nhận', 'Đang ở', 'Đã trả phòng', 'Đã hủy', 'Hết hạn', 'Không đến'),
                                state='readonly', width=16)
    status_combo.pack(fill='x')

    query_box = tk.Frame(filter_box, bg=WHITE)
    query_box.grid(row=0, column=1, sticky='ew')
    label(query_box, 'Mã / khách / phòng / SĐT', fg=MUTED, anchor='w').pack(fill='x', pady=(0, 3))
    query_entry = ttk.Entry(query_box, textvariable=query)
    query_entry.pack(fill='x')

    button_box = tk.Frame(filters, bg=WHITE)
    button_box.pack(side='right', anchor='ne', padx=(12, 0))

    body = tk.Frame(panel, bg=WHITE)
    body.pack(fill='both', expand=True)
    ttk.Label(body, textvariable=count_text).pack(anchor='w', pady=(0, 6))
    table_holder = tk.Frame(body, bg=WHITE)
    table_holder.pack(fill='both', expand=True)

    columns = [
        ('code', 'Mã đặt', 125), ('customer', 'Khách hàng', 170), ('room', 'Phòng', 70),
        ('checkin', 'Nhận', 108), ('checkout', 'Trả', 108), ('status_label', 'Trạng thái', 120),
        ('room_total', 'Tiền phòng', 130),
    ]

    def chosen_row():
        return view._chosen()

    def open_detail():
        staff_detail(view, chosen_row())

    def open_guests():
        view._booking_guests()

    def open_services():
        row = chosen_row()
        show_booking_services(view, view.c, row['id'])

    action(button_box, 'Xem chi tiết đơn', open_detail, True).pack(side='left', padx=(0, 6))
    action(button_box, 'Khách lưu trú', open_guests).pack(side='left', padx=(0, 6))
    action(button_box, 'Dịch vụ & chi phí', open_services).pack(side='left')

    bottom = tk.Frame(panel, bg=WHITE)
    bottom.pack(fill='x', pady=(8, 0))
    left = tk.Frame(bottom, bg=WHITE)
    left.pack(side='left')
    action(left, 'Lọc', lambda: apply(), True).pack(side='left', padx=(0, 4))
    action(left, 'Xóa lọc', lambda: clear()).pack(side='left', padx=(0, 4))
    action(left, 'Làm mới', lambda: view.render('bookings')).pack(side='left')

    visible_rows = []

    def render_table(rows):
        view.rows = rows
        for child in table_holder.winfo_children():
            child.destroy()
        selected = None
        if getattr(view, 'tree', None) is not None:
            try:
                selected = view.tree.selection()[0] if view.tree.selection() else None
            except Exception:
                selected = None
        view.tree = add_tree(table_holder, columns, rows, paged=True, page_size=20, selected_id=selected)
        if rows and not view.tree.selection():
            first = view.tree.get_children()
            if first:
                view.tree.selection_set(first[0])
        count_text.set(f'{len(rows)}/{len(all_rows)} đơn đặt phòng · chọn 1 dòng rồi bấm nút bên phải để xem chi tiết.')

    def apply(*_):
        nonlocal visible_rows
        visible_rows = filter_rows(all_rows, query.get().strip(), status.get())
        render_table(visible_rows)

    def clear():
        query.set('')
        status.set('Tất cả')
        apply()

    query_entry.bind('<Return>', apply)
    status_combo.bind('<<ComboboxSelected>>', apply)
    apply()
