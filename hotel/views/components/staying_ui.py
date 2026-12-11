from __future__ import annotations
import tkinter as tk
from tkinter import ttk
from datetime import date, datetime
from hotel.models.common import hotel_today
from hotel.views.operations_theme import BACKGROUND, EDGE, WHITE, NAVY, MUTED, PANEL_TINT, ACCENT
from hotel.views.components.presentation import matches, display_cell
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


def number(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return 0


def filter_rows(rows, query='', state='Tất cả'):
    return [r for r in rows
            if matches(query, (r.get(k, '') for k in ('code', 'customer', 'room', 'phone')))
            and (state == 'Tất cả' or
                 (number(r.get('registered')) >= number(r.get('guests'))) == (state == 'Đã đủ'))]


def render_staying(view):
    parent = view.body
    all_rows = list(view.c.staying_customers())
    view.rows = all_rows
    today = hotel_today()
    shell = tk.Frame(parent, bg=BACKGROUND)
    shell.pack(fill='both', expand=True)
    canvas = tk.Canvas(shell, bg=BACKGROUND, highlightthickness=0, bd=0, yscrollincrement=12)
    scroll = ttk.Scrollbar(shell, orient='vertical', command=canvas.yview)
    scroll.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    canvas.configure(yscrollcommand=scroll.set)
    page_body = tk.Frame(canvas, bg=BACKGROUND)
    win = canvas.create_window((0, 0), window=page_body, anchor='nw')
    page_body.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
    
    # A unique binding tag covers the entire screen, including buttons and labels.
    # No bind_all: scrolling other pages or open dialogs remains unaffected.
    wheel_tag = f'GrandStayStayingWheel_{str(canvas)}'
    wheel_remainder = 0.0
    def wheel(event):
        nonlocal wheel_remainder
        if getattr(event, 'num', None) in (4, 5):
            units = -3 if event.num == 4 else 3
        else:
            wheel_remainder += -getattr(event, 'delta', 0) / 120.0 * 3
            units = int(wheel_remainder)
            wheel_remainder -= units
        if units:
            canvas.yview_scroll(units, 'units')
        return 'break'
    for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        canvas.bind_class(wheel_tag, event, wheel)
    def bind_scroll(widget):
        tags = widget.bindtags()
        if wheel_tag not in tags:
            widget.bindtags((wheel_tag,) + tags)
        for child in widget.winfo_children():
            bind_scroll(child)
    def cleanup(event):
        if event.widget is canvas:
            for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                try: canvas.unbind_class(wheel_tag, sequence)
                except tk.TclError: pass
    canvas.bind('<Destroy>', cleanup, add='+')

    def label(parent, value, *, bg=WHITE, fg=NAVY, size=9, bold=False, **kwargs):
        return tk.Label(parent, text=value, bg=bg, fg=fg,
                        font=('Segoe UI', size, 'bold' if bold else 'normal'), **kwargs)
    def action(parent, caption, callback, primary=False):
        return tk.Button(parent, text=caption, command=callback,
                         bg=ACCENT if primary else PANEL_TINT,
                         fg=WHITE if primary else NAVY,
                         activebackground=NAVY if primary else '#eadbd8',
                         activeforeground=WHITE if primary else NAVY,
                         relief='flat', bd=0, highlightthickness=1,
                         highlightbackground=ACCENT if primary else EDGE,
                         font=('Segoe UI', 9, 'bold' if primary else 'normal'),
                         cursor='hand2', padx=10, pady=5, takefocus=True)

    stats = tk.Frame(page_body, bg=BACKGROUND)
    stats.pack(fill='x', pady=(0, 9))
    metrics = [
        ('Đơn đang ở', len(all_rows), ACCENT),
        ('Tổng số khách', sum(number(r.get('guests')) for r in all_rows), '#236449'),
        ('Trả hôm nay', sum(day(r.get('checkout')) == today for r in all_rows), '#9a611b'),
        ('Chưa khai báo đủ', sum(number(r.get('registered')) < number(r.get('guests')) for r in all_rows), '#a43b3b'),
    ]
    metric_cards = []
    for caption, value, color in metrics:
        card = tk.Frame(stats, bg=WHITE, highlightbackground=EDGE, highlightthickness=1)
        tk.Frame(card, bg=color, width=3).pack(side='left', fill='y')
        inner = tk.Frame(card, bg=WHITE, padx=9, pady=6)
        inner.pack(fill='both', expand=True)
        label(inner, str(value), fg=color, size=19, bold=True, anchor='w').pack(side='left', padx=(0, 8))
        label(inner, caption, fg=MUTED, size=9, anchor='w', justify='left', wraplength=100).pack(side='left', fill='x', expand=True)
        metric_cards.append(card)

    panel = tk.Frame(page_body, bg=WHITE, padx=10, pady=10, highlightbackground=EDGE, highlightthickness=1)
    panel.pack(fill='both', expand=True)
    query = tk.StringVar(master=panel)
    state = tk.StringVar(master=panel, value='Tất cả')
    size = tk.StringVar(master=panel, value='20')
    summary = tk.StringVar(master=panel)
    filters = tk.Frame(panel, bg=WHITE)
    filters.pack(fill='x', pady=(0, 9))
    filters.columnconfigure(0, weight=1)
    search_box = tk.Frame(filters, bg=WHITE)
    label(search_box, 'Tìm mã đặt / khách / phòng / SĐT', fg=MUTED, anchor='w').pack(fill='x', pady=(0, 3))
    search = ttk.Entry(search_box, textvariable=query, width=18)
    search.pack(fill='x')
    state_box = tk.Frame(filters, bg=WHITE)
    label(state_box, 'Khai báo lưu trú', fg=MUTED, anchor='w').pack(fill='x', pady=(0, 3))
    state_combo = ttk.Combobox(state_box, textvariable=state, values=('Tất cả', 'Đã đủ', 'Chưa đủ'), state='readonly', width=12)
    state_combo.pack(fill='x')
    controls = tk.Frame(filters, bg=WHITE)
    table_header = tk.Frame(panel, bg=PANEL_TINT)
    table_header.pack(fill='x')
    rows_holder = tk.Frame(panel, bg=WHITE)
    rows_holder.pack(fill='x')
    footer = tk.Frame(panel, bg=WHITE)
    footer.pack(fill='x', pady=(8, 0))
    ttk.Label(footer, textvariable=summary).pack(side='left')
    selection = ttk.Treeview(panel)  # preserves view._chosen() used by the guest dialog
    view.tree = selection
    page = 0
    visible = []
    # Use compact, stretchable columns; keep the action button fully visible.
    headings = ('Mã đặt', 'Khách hàng / SĐT', 'Phòng', 'Ngày nhận', 'Ngày trả', 'Khai báo', 'Thao tác')
    weights = (15, 22, 8, 15, 13, 10, 17)
    mins = (58, 70, 36, 54, 54, 42, 112)
    cells = []
    def configure_columns(container):
        for i, (weight, minimum) in enumerate(zip(weights, mins)):
            container.columnconfigure(i, weight=weight, minsize=minimum, uniform='staycol')
    configure_columns(table_header)
    configure_columns(rows_holder)
    for i, title in enumerate(headings):
        h = label(table_header, title, bg=PANEL_TINT, size=9, bold=True, width=1, anchor='w', justify='left', padx=5, pady=8)
        h.grid(row=0, column=i, sticky='nsew')
    def open_row(row, guests=False):
        iid = str(row['id'])
        if not selection.exists(iid):
            selection.insert('', 'end', iid=iid)
        selection.selection_set(iid)
        if guests:
            view._safe(view._booking_guests)
        else:
            view._safe(lambda: show_booking_services(view, view.c, row['id']))
    def update_wraps():
        for w in table_header.winfo_children():
            w.configure(wraplength=max(30, w.winfo_width()-10))
        for w in cells:
            if w.winfo_exists():
                w.configure(wraplength=max(25, w.winfo_width()-10))
    def draw(reset_scroll=False):
        nonlocal page, cells
        for child in rows_holder.winfo_children():
            child.destroy()
        cells = []
        n = int(size.get())
        pages = max(1, (len(visible)+n-1)//n)
        page = max(0, min(page, pages-1))
        for idx, row in enumerate(visible[page*n:(page+1)*n]):
            bg = WHITE if idx % 2 == 0 else '#fbf7f6'
            reg, guests = number(row.get('registered')), number(row.get('guests'))
            # Existing date presentation converts actual UTC timestamps to local time.
            checkin = display_cell('checkin', row.get('checkin'), 'Nhận thực tế (UTC)')
            checkout = display_cell('checkout', row.get('checkout'), 'Ngày trả')
            customer = str(row.get('customer') or '—')
            if row.get('phone'):
                customer += '\n' + str(row['phone'])
            values = (row.get('code'), customer, row.get('room'), checkin, checkout, f'{reg}/{guests}')
            for c, val in enumerate(values):
                color = ('#236449' if reg >= guests else '#a26320') if c == 5 else NAVY
                item = label(rows_holder, str(val or '—'), bg=bg, fg=color, size=9,
                             bold=c in (0, 2, 5), width=1, padx=5, pady=7,
                             anchor='w', justify='left', wraplength=85)
                item.grid(row=idx*2, column=c, sticky='nsew')
                cells.append(item)
            actions = tk.Frame(rows_holder, bg=bg, padx=4, pady=5)
            actions.grid(row=idx*2, column=6, sticky='nsew')
            action(actions, 'Xem chi tiết', lambda r=row: open_row(r), True).pack(fill='x')
            action(actions, 'Người lưu trú', lambda r=row: open_row(r, True)).pack(fill='x', pady=(3, 0))
            tk.Frame(rows_holder, bg=EDGE, height=1).grid(row=idx*2+1, column=0, columnspan=7, sticky='ew')
        if not visible:
            label(rows_holder, 'Không có khách đang lưu trú phù hợp.', fg=MUTED, pady=24).grid(row=0, column=0, columnspan=7, sticky='ew')
        summary.set(f'{len(visible)}/{len(all_rows)} đơn · Trang {page+1}/{pages}')
        prev.configure(state='normal' if page else 'disabled')
        nxt.configure(state='normal' if page+1 < pages else 'disabled')
        bind_scroll(rows_holder)
        rows_holder.after_idle(update_wraps)
        if reset_scroll:
            canvas.yview_moveto(0)
    def apply():
        nonlocal page, visible
        visible = filter_rows(all_rows, query.get().strip(), state.get())
        page = 0
        draw(True)
    def clear():
        query.set('')
        state.set('Tất cả')
        apply()
    def refresh():
        view.render('staying')
    def move(delta):
        nonlocal page
        page += delta
        draw(True)
    action(controls, 'Lọc', lambda: view._safe(apply), True).pack(side='left', padx=(0, 4))
    action(controls, 'Xóa lọc', clear).pack(side='left', padx=(0, 4))
    action(controls, 'Làm mới', lambda: view._safe(refresh)).pack(side='left')
    search.bind('<Return>', lambda _: view._safe(apply))
    state_combo.bind('<<ComboboxSelected>>', lambda _: view._safe(apply))
    nxt = ttk.Button(footer, text='Sau ›', command=lambda: move(1)); nxt.pack(side='right')
    prev = ttk.Button(footer, text='‹ Trước', command=lambda: move(-1)); prev.pack(side='right', padx=3)
    combo = ttk.Combobox(footer, textvariable=size, values=('10', '20', '50'), state='readonly', width=4)
    combo.pack(side='right', padx=3)
    combo.bind('<<ComboboxSelected>>', lambda _: apply())
    layout_mode = None
    def resize(event):
        nonlocal layout_mode
        canvas.itemconfigure(win, width=event.width)
        mode = (event.width >= 700, event.width >= 820)
        if mode != layout_mode:
            layout_mode = mode
            cols = 4 if mode[0] else 2
            for i in range(4):
                stats.columnconfigure(i, weight=1 if i < cols else 0, uniform='metrics' if i < cols else '')
            for i, card in enumerate(metric_cards):
                card.grid_forget()
                card.grid(row=i//cols, column=i%cols, sticky='nsew', padx=3, pady=3)
            for w in (search_box, state_box, controls):
                w.grid_forget()
            search_box.grid(row=0, column=0, sticky='ew', padx=(0, 8))
            state_box.grid(row=0, column=1, sticky='ew')
            if mode[1]:
                controls.grid(row=0, column=2, sticky='se', padx=(8, 0))
            else:
                controls.grid(row=1, column=0, columnspan=2, sticky='w', pady=(6, 0))
        canvas.after_idle(update_wraps)
    canvas.bind('<Configure>', resize)
    bind_scroll(shell)
    apply()
