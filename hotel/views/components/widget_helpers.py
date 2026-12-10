from __future__ import annotations

import tkinter as tk
import calendar
from datetime import date, timedelta
from hotel.models.common import hotel_today
from tkinter import messagebox, ttk
from hotel.views import operations_theme


_CUSTOMER_ROW_BACKGROUNDS = {
    'alt': '#fbf6f5', 'pending': '#fff8e9', 'confirmed': '#eaf7ed', 'checked_in': '#fcf5f4',
    'checked_out': '#ecf8f0', 'cancelled': '#f9ebed', 'expired': '#f3eeee', 'no_show': '#f9ebed',
}
_STAFF_ROW_BACKGROUNDS = {
    'alt': operations_theme.PANEL_TINT, 'pending': operations_theme.WARNING_TINT,
    'confirmed': operations_theme.SUCCESS_TINT, 'checked_in': operations_theme.BACKGROUND,
    'checked_out': operations_theme.SUCCESS_TINT, 'completed': operations_theme.SUCCESS_TINT,
    'cancelled': operations_theme.DANGER_TINT, 'expired': '#f0f3f6', 'no_show': operations_theme.DANGER_TINT,
}


def _read_date(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def checkout_minimum(checkin):
    """The earliest checkout is today or one day after arrival, whichever is later."""
    start = _read_date(checkin.get()) or hotel_today()
    return max(hotel_today(), start + timedelta(days=1))


def adjust_checkout(checkin, checkout):
    start = _read_date(checkin.get())
    end = _read_date(checkout.get())
    if start is not None and (end is None or end < checkout_minimum(checkin)):
        checkout.set(checkout_minimum(checkin).isoformat())


def refresh_booking_dates(checkin, checkout):
    """Refresh stale search defaults, without replacing an intentionally blank date."""
    start = _read_date(checkin.get())
    if start is not None and start < hotel_today():
        checkin.set(hotel_today().isoformat())
    if checkout.get():
        adjust_checkout(checkin, checkout)


def date_entry(parent, variable, width=16, *, min_date=None, on_select=None, field=None):
    """Read-only calendar. min_date may be a date or a callable evaluated on selection.

    Historical filters remain unrestricted unless the caller explicitly supplies a bound.
    """

    def lower_bound():
        return min_date() if callable(min_date) else min_date

    def open_picker():
        current = _read_date(variable.get()) or hotel_today()
        lower = lower_bound()
        if lower is not None and current < lower:
            current = lower
        year, month = current.year, current.month
        owner = parent.winfo_toplevel()
        old_grab = owner.grab_current()
        popup = tk.Toplevel(owner)
        popup.title('Chọn ngày')
        popup.transient(owner)
        popup.resizable(False, False)
        panel = ttk.Frame(popup, padding=12)
        panel.pack(fill='both', expand=True)
        heading = ttk.Frame(panel)
        heading.pack(fill='x', pady=(0, 8))
        title = ttk.Label(heading, anchor='center')
        title.pack(side='left', fill='x', expand=True)
        grid = ttk.Frame(panel)
        grid.pack()
        if not operations_theme.is_staff_theme(popup):
            style = ttk.Style(popup)
            style.map('CalendarDay.TButton', foreground=[('disabled', '#b5adab')],
                      background=[('disabled', '#eef0f3')])

        def close():
            popup.destroy()
            if old_grab is not None and old_grab.winfo_exists():
                old_grab.grab_set()

        def draw():
            lower = lower_bound()
            title.configure(text=f'Tháng {month:02d}/{year}')
            prev.configure(state='disabled' if year == 1 and month == 1 or
                           (lower is not None and (year, month) <= (lower.year, lower.month)) else 'normal')
            nxt.configure(state='disabled' if (year, month) == (9999, 12) else 'normal')
            today_button.configure(state='disabled' if lower is not None and hotel_today() < lower else 'normal')
            for child in grid.winfo_children():
                child.destroy()
            for col, name in enumerate(('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')):
                ttk.Label(grid, text=name, width=4, anchor='center').grid(row=0, column=col, pady=3)
            for row, week in enumerate(calendar.Calendar(0).monthdayscalendar(year, month), 1):
                for col, number in enumerate(week):
                    if number:
                        value = date(year, month, number)
                        blocked = lower is not None and value < lower
                        ttk.Button(grid, text=str(number), width=3, style='CalendarDay.TButton',
                                   state='disabled' if blocked else 'normal',
                                   command=lambda day=value: choose(day)).grid(row=row, column=col, padx=1, pady=1)

        def choose(value):
            lower = lower_bound()
            if lower is not None and value < lower:
                draw()
                return
            variable.set(value.isoformat())
            if on_select is not None:
                on_select()
            close()

        def shift(amount):
            nonlocal year, month
            y, m = (year + (month - 1 + amount) // 12, (month - 1 + amount) % 12 + 1)
            lower = lower_bound()
            if not 1 <= y <= 9999 or (lower is not None and (y, m) < (lower.year, lower.month)):
                return
            year, month = y, m
            draw()

        prev = ttk.Button(heading, text='‹', width=3, command=lambda: shift(-1))
        prev.pack(side='left')
        nxt = ttk.Button(heading, text='›', width=3, command=lambda: shift(1))
        nxt.pack(side='right')
        today_button = ttk.Button(panel, text='Hôm nay', style='CalendarDay.TButton', command=lambda: choose(hotel_today()))
        today_button.pack(fill='x', pady=(8, 0))
        if min_date is not None:
            ttk.Label(panel, text='Các ngày màu xám không thể chọn.').pack(pady=(6, 0))
        draw()
        popup.protocol('WM_DELETE_WINDOW', close)
        popup.bind('<Escape>', lambda _event: close())
        popup.grab_set()
        popup.update_idletasks()
        x = owner.winfo_rootx() + 40
        y = owner.winfo_rooty() + 40
        popup.geometry(f'+{x}+{y}')

    if field:
        return field(parent, variable, command=open_picker)
    holder = ttk.Frame(parent)
    entry = ttk.Entry(holder, textvariable=variable, width=width, state='readonly')
    entry.pack(side='left', fill='x', expand=True)
    ttk.Button(holder, text='📅', width=3, command=open_picker).pack(side='left', padx=(4, 0))
    ttk.Button(holder, text='×', width=2, command=lambda: variable.set('')).pack(side='left', padx=(2, 0))
    return holder


def booking_date_entry(parent, variable, checkin, checkout, width=16, *, field=None):
    if variable is checkin:
        return date_entry(parent, variable, width, min_date=hotel_today,
                          on_select=lambda: adjust_checkout(checkin, checkout), field=field)
    return date_entry(parent, variable, width, min_date=lambda: checkout_minimum(checkin), field=field)


def center_dialog(dialog, width=0, height=0):
    dialog.update_idletasks()
    screen_w, screen_h = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
    w = min(width or dialog.winfo_reqwidth(), screen_w - 32)
    h = min(height or dialog.winfo_reqheight(), screen_h - 90)
    dialog.geometry(f'{w}x{h}+{(screen_w-w)//2}+{(screen_h-h)//2-12}')


def form_dialog(parent, title, fields, *, locked_fields=(), validate_fields=None, submit_label='Lưu'):
    """fields: (key, label, initial, choices or None, secret optional)."""
    staff = operations_theme.is_staff_theme(parent)
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    dialog.resizable(False, False)
    dialog.configure(background=operations_theme.BACKGROUND if staff else '#f5f8fb')
    panel = ttk.Frame(dialog, padding=22)
    panel.pack(fill='both', expand=True)
    ttk.Label(panel, text=title, style='DialogTitle.TLabel' if staff else 'FormTitle.TLabel',
              padding=(12, 8) if staff else 0).grid(
        row=0, column=0, columnspan=2, pady=(0, 16), sticky='ew' if staff else 'w')
    vars_ = {field[0]: tk.StringVar(value=str(field[2])) for field in fields}
    first = None
    for i, field in enumerate(fields, 1):
        key, label, default = field[:3]
        choices = field[3] if len(field) > 3 else None
        secret = field[4] if len(field) > 4 else False
        ttk.Label(panel, text=label).grid(row=i, column=0, sticky='w', padx=(0, 12), pady=6)
        v = vars_[key]
        date_field = key in {'checkin', 'checkout', 'birth_date', 'starts_on', 'ends_on', 'scheduled_date',
                             'start_date', 'end_date', 'date_from', 'date_to'}
        if key in locked_fields:
            widget = ttk.Entry(panel, textvariable=v, width=38, state='readonly')
        elif choices is not None:
            widget = ttk.Combobox(panel, textvariable=v, values=choices,
                                  state='readonly', width=35)
        elif key in {'checkin', 'checkout'} and {'checkin', 'checkout'} <= vars_.keys():
            widget = booking_date_entry(panel, v, vars_['checkin'], vars_['checkout'], 32)
        elif key in {'checkin', 'checkout', 'scheduled_date'}:
            widget = date_entry(panel, v, 32, min_date=hotel_today)
        elif date_field:
            widget = date_entry(panel, v, 32)
        else:
            widget = ttk.Entry(panel, textvariable=v, show='•' if secret else '', width=38)
        widget.grid(row=i, column=1, sticky='ew', pady=6)
        first = first or widget
    dialog.result = None

    def submit(event=None):
        values = {key: var.get().strip() for key, var in vars_.items()}
        for key in ('checkin', 'checkout', 'scheduled_date'):
            if key not in values or key in locked_fields or (key == 'scheduled_date' and not values[key]):
                continue
            lower = checkout_minimum(vars_['checkin']) if key == 'checkout' and 'checkin' in vars_ else hotel_today()
            chosen = _read_date(values[key])
            if chosen is None or chosen < lower:
                label = {'checkin': 'Ngày nhận phòng', 'checkout': 'Ngày trả phòng', 'scheduled_date': 'Ngày hẹn'}[key]
                messagebox.showwarning('GrandStay', f'{label} phải từ {lower:%d/%m/%Y} trở đi.', parent=dialog)
                return
        if validate_fields is not None:
            try:
                validate_fields(values)
            except ValueError as exc:
                messagebox.showwarning('GrandStay', str(exc), parent=dialog)
                return
        dialog.result = values
        dialog.destroy()

    def cancel(event=None):
        dialog.destroy()

    bar = ttk.Frame(panel)
    bar.grid(row=len(fields) + 1, column=0, columnspan=2, pady=(16, 0), sticky='e')
    ttk.Button(bar, text='Hủy', command=cancel).pack(side='left', padx=6)
    ttk.Button(bar, text=submit_label, command=submit, style='Accent.TButton').pack(side='left')
    dialog.bind('<Return>', submit)
    dialog.bind('<Escape>', cancel)
    dialog.protocol('WM_DELETE_WINDOW', cancel)
    center_dialog(dialog)
    dialog.grab_set()
    if first:
        first.focus_set()
    dialog.wait_window()
    return dialog.result


def add_tree(parent, columns, rows, height=17, row_key='id'):
    """columns: sequence (field, title, width). Creates a scrollable Treeview."""
    wrapper = ttk.Frame(parent)
    wrapper.pack(fill='both', expand=True, pady=(10, 0))
    tree = ttk.Treeview(wrapper, columns=[c[0] for c in columns], show='headings', height=height)
    xscroll = ttk.Scrollbar(wrapper, orient='horizontal', command=tree.xview)
    yscroll = ttk.Scrollbar(wrapper, orient='vertical', command=tree.yview)
    tree.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)
    tree.grid(row=0, column=0, sticky='nsew')
    yscroll.grid(row=0, column=1, sticky='ns')
    xscroll.grid(row=1, column=0, sticky='ew')
    wrapper.columnconfigure(0, weight=1)
    wrapper.rowconfigure(0, weight=1)
    backgrounds = _STAFF_ROW_BACKGROUNDS if operations_theme.is_staff_theme(parent) else _CUSTOMER_ROW_BACKGROUNDS
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=min(width, 80), stretch=key in ('customer','name','description','details'), anchor='w')
    for index, row in enumerate(rows):
        iid = str(row.get(row_key, index))
        status = row.get('status')
        tag = status if status in backgrounds else ('alt' if index % 2 else 'normal')
        tree.insert('', 'end', iid=iid, values=[pretty(row.get(c[0], '')) for c in columns],
                    tags=(tag,))
    for tag, background in backgrounds.items():
        tree.tag_configure(tag, background=background)
    return tree


def pretty(value):
    labels = {'pending': 'Chờ xác nhận', 'confirmed': 'Đã xác nhận',
              'checked_in': 'Đang ở', 'checked_out': 'Đã trả phòng',
              'cancelled': 'Đã hủy', 'expired': 'Hết hạn', 'no_show': 'Không đến',
              'completed': 'Đã hoàn thành',
              'percent': 'Phần trăm', 'fixed': 'Số tiền'}
    if isinstance(value, str) and value in labels:
        return labels[value]
    if value is True:
        return 'Hoạt động'
    if value is False:
        return 'Ngừng'
    if value is None:
        return ''
    return str(value)


def choice_id(value):
    try:
        return int(str(value).split(' - ', 1)[0].strip())
    except ValueError as exc:
        raise ValueError('Vui lòng chọn một mục trong danh sách.') from exc


def success(parent, text='Thao tác thành công.'):
    messagebox.showinfo('GrandStay', text, parent=parent.winfo_toplevel())


def error(parent, exc):
    messagebox.showerror('GrandStay - Thông báo', str(exc), parent=parent.winfo_toplevel())
