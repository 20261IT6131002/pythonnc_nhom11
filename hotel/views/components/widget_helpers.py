from __future__ import annotations

import tkinter as tk
import calendar
from datetime import date
from tkinter import messagebox, ttk


def date_entry(parent, variable, width=16):
    """Read-only date field with an in-app calendar picker (YYYY-MM-DD)."""
    holder = ttk.Frame(parent)
    entry = ttk.Entry(holder, textvariable=variable, width=width, state='readonly')
    entry.pack(side='left', fill='x', expand=True)

    def open_picker():
        try:
            current = date.fromisoformat(variable.get())
        except (ValueError, TypeError):
            current = date.today()
        year, month = current.year, current.month
        popup = tk.Toplevel(parent.winfo_toplevel())
        popup.title('Chọn ngày')
        popup.transient(parent.winfo_toplevel())
        popup.resizable(False, False)
        panel = ttk.Frame(popup, padding=12)
        panel.pack(fill='both', expand=True)
        heading = ttk.Frame(panel)
        heading.pack(fill='x', pady=(0, 8))
        title = ttk.Label(heading, anchor='center')
        title.pack(side='left', fill='x', expand=True)
        grid = ttk.Frame(panel)
        grid.pack()

        def draw():
            title.configure(text=f'{calendar.month_name[month]} {year}')
            for child in grid.winfo_children():
                child.destroy()
            for col, name in enumerate(('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')):
                ttk.Label(grid, text=name, width=4, anchor='center').grid(row=0, column=col, pady=3)
            for row, week in enumerate(calendar.monthcalendar(year, month), 1):
                for col, number in enumerate(week):
                    if number:
                        ttk.Button(grid, text=str(number), width=3,
                            command=lambda day=number: choose(day)).grid(row=row, column=col, padx=1, pady=1)

        def choose(day):
            variable.set(date(year, month, day).isoformat())
            popup.destroy()

        def shift(amount):
            nonlocal year, month
            year, month = (year + (month - 1 + amount) // 12,
                           (month - 1 + amount) % 12 + 1)
            draw()

        ttk.Button(heading, text='‹', width=3, command=lambda: shift(-1)).pack(side='left')
        ttk.Button(heading, text='›', width=3, command=lambda: shift(1)).pack(side='right')
        ttk.Button(panel, text='Hôm nay', command=lambda: (variable.set(date.today().isoformat()), popup.destroy())).pack(fill='x', pady=(8, 0))
        draw()
        popup.grab_set()
        popup.update_idletasks()
        x = parent.winfo_toplevel().winfo_rootx() + 40
        y = parent.winfo_toplevel().winfo_rooty() + 40
        popup.geometry(f'+{x}+{y}')

    ttk.Button(holder, text='📅', width=3, command=open_picker).pack(side='left', padx=(4, 0))
    ttk.Button(holder, text='×', width=2, command=lambda: variable.set('')).pack(side='left', padx=(2, 0))
    return holder


def form_dialog(parent, title, fields):
    """fields: (key, label, initial, choices or None, secret optional)."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    dialog.resizable(False, False)
    dialog.configure(background='#f5f8fb')
    panel = ttk.Frame(dialog, padding=22)
    panel.pack(fill='both', expand=True)
    ttk.Label(panel, text=title, style='FormTitle.TLabel').grid(
        row=0, column=0, columnspan=2, pady=(0, 16), sticky='w')
    vars_ = {}
    first = None
    for i, field in enumerate(fields, 1):
        key, label, default = field[:3]
        choices = field[3] if len(field) > 3 else None
        secret = field[4] if len(field) > 4 else False
        ttk.Label(panel, text=label).grid(row=i, column=0, sticky='w', padx=(0, 12), pady=6)
        v = tk.StringVar(value=str(default))
        vars_[key] = v
        date_field = key in {'checkin', 'checkout', 'birth_date', 'starts_on', 'ends_on', 'scheduled_date',
                             'start_date', 'end_date', 'date_from', 'date_to'}
        if choices is not None:
            widget = ttk.Combobox(panel, textvariable=v, values=choices,
                                  state='readonly', width=35)
        elif date_field:
            widget = date_entry(panel, v, 32)
        else:
            widget = ttk.Entry(panel, textvariable=v, show='•' if secret else '', width=38)
        widget.grid(row=i, column=1, sticky='ew', pady=6)
        first = first or widget
    dialog.result = None

    def submit(event=None):
        dialog.result = {key: var.get().strip() for key, var in vars_.items()}
        dialog.destroy()

    def cancel(event=None):
        dialog.destroy()

    bar = ttk.Frame(panel)
    bar.grid(row=len(fields) + 1, column=0, columnspan=2, pady=(16, 0), sticky='e')
    ttk.Button(bar, text='Hủy', command=cancel).pack(side='left', padx=6)
    ttk.Button(bar, text='Lưu', command=submit, style='Accent.TButton').pack(side='left')
    dialog.bind('<Return>', submit)
    dialog.bind('<Escape>', cancel)
    dialog.protocol('WM_DELETE_WINDOW', cancel)
    dialog.update_idletasks()
    root = parent.winfo_toplevel()
    x = root.winfo_rootx() + max(0, (root.winfo_width() - dialog.winfo_width()) // 2)
    y = root.winfo_rooty() + max(0, (root.winfo_height() - dialog.winfo_height()) // 2)
    dialog.geometry(f'+{x}+{y}')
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
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=min(width, 80), stretch=False, anchor='w')
    for index, row in enumerate(rows):
        iid = str(row.get(row_key, index))
        status = row.get('status')
        tag = status if status in {'pending', 'confirmed', 'checked_in', 'checked_out',
                                   'cancelled', 'expired'} else ('alt' if index % 2 else 'normal')
        tree.insert('', 'end', iid=iid, values=[pretty(row.get(c[0], '')) for c in columns],
                    tags=(tag,))
    tree.tag_configure('alt', background='#edf4fb')
    tree.tag_configure('pending', background='#fff8e9')
    tree.tag_configure('confirmed', background='#eaf7ed')
    tree.tag_configure('checked_in', background='#eaf1fc')
    tree.tag_configure('checked_out', background='#ecf8f0')
    tree.tag_configure('cancelled', background='#f9ebed')
    tree.tag_configure('expired', background='#f3eeee')
    return tree


def pretty(value):
    labels = {'pending': 'Chờ xác nhận', 'confirmed': 'Đã xác nhận',
              'checked_in': 'Đang ở', 'checked_out': 'Đã trả phòng',
              'cancelled': 'Đã hủy', 'expired': 'Hết hạn',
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
