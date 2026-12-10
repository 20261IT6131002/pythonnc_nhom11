"""Choose an item from the type and service tables at the front desk."""
import tkinter as tk
from tkinter import messagebox, ttk
from unicodedata import combining, normalize

from hotel.views.components.widget_helpers import add_tree, center_dialog
from hotel.views.operations_theme import BACKGROUND
from hotel.views.pages import TABLE_COLUMNS


def service_search_key(value):
    normalized = normalize('NFD', value.strip().casefold()).replace('đ', 'd')
    return ''.join(char for char in normalized if not combining(char))


def bind_service_table(tree, open_item):
    """Activate a row by double click or Enter; return a command for buttons."""
    tree.configure(selectmode='browse')

    def open_selection(_event=None):
        selection = tree.selection()
        if selection:
            open_item(selection[0])
        return 'break'

    def open_at_pointer(event):
        item = tree.identify_row(event.y)
        if item and tree.identify_region(event.x, event.y) in ('tree', 'cell'):
            tree.selection_set(item)
            return open_selection()

    tree.bind('<Double-Button-1>', open_at_pointer)
    tree.bind('<Return>', open_selection)
    return open_selection


def pick_service(parent, bookings, services, controller=None):
    groups = {}
    for row in sorted(services, key=lambda item: (service_search_key(item['category']),
                                                 service_search_key(item['name']))):
        groups.setdefault(row['category'], []).append(row)
    category_rows = [{'name': name, 'item_count': len(rows)} for name, rows in groups.items()]
    by_id = {str(row['id']): row for row in services}

    root = parent.winfo_toplevel()
    dialog = tk.Toplevel(parent)
    dialog.title('Chọn phòng và dịch vụ')
    dialog.transient(root)
    dialog.configure(background=BACKGROUND)
    dialog.minsize(580, 380)
    panel = ttk.Frame(dialog, padding=16)
    panel.pack(fill='both', expand=True)
    rooms = {f"{row['room']} · {row['code']} · {row['customer']}": row for row in bookings}
    room_bar = ttk.Frame(panel, style='DialogHeader.TFrame', padding=(10, 8))
    room_bar.pack(fill='x', pady=(0, 12))
    ttk.Label(room_bar, text='Phòng đang lưu trú', style='DialogLabel.TLabel').pack(side='left', padx=(0, 8))
    room = ttk.Combobox(room_bar, values=list(rooms), state='readonly')
    room.pack(side='left', fill='x', expand=True)
    if len(rooms) == 1:
        room.current(0)
    actions = ttk.Frame(panel)
    actions.pack(side='bottom', fill='x', pady=(12, 0))
    ttk.Button(actions, text='Hủy', command=dialog.destroy).pack(side='right', padx=(8, 0))
    select = ttk.Button(actions, style='Accent.TButton')
    select.pack(side='right')
    body = ttk.Frame(panel)
    body.pack(fill='both', expand=True)
    query = tk.StringVar(master=dialog)
    selected = None

    def finish(item):
        nonlocal selected
        booking = rooms.get(room.get())
        if booking is None:
            messagebox.showwarning('GrandStay', 'Hãy chọn phòng đang lưu trú trước khi tiếp tục.', parent=dialog)
            room.focus_set()
            return
        selected = booking, by_id[item]
        dialog.destroy()

    def show_table(tree, label, callback):
        select.configure(text=label, command=bind_service_table(tree, callback))

        def update_action(_event=None):
            select.state(['!disabled'] if tree.selection() else ['disabled'])

        tree.bind('<<TreeviewSelect>>', update_action)
        update_action()
        return update_action

    def clear_body():
        for child in body.winfo_children():
            child.destroy()

    def list_items(category):
        clear_body()
        line = ttk.Frame(body)
        line.pack(fill='x', pady=(0, 6))
        ttk.Button(line, text='← Danh sách loại', command=list_categories).pack(side='left', padx=(0, 12))
        ttk.Label(line, text=category, style='FormTitle.TLabel').pack(side='left')
        columns = [column for column in TABLE_COLUMNS['services']
                   if column[0] in ('name', 'unit', 'price_label')]
        tree = add_tree(body, columns, groups[category], height=9)
        show_table(tree, 'Chọn dịch vụ', finish)
        detailbar=ttk.Frame(body);detailbar.pack(fill='x',pady=5)
        preview = ttk.Label(detailbar, text='Chọn một dịch vụ để xem mô tả và điều kiện.', wraplength=410, justify='left')
        preview.pack(side='left',fill='x',expand=True)
        def open_detail():
            if controller and tree.selection():
                from hotel.views.components.service_media import presentation_dialog
                presentation_dialog(dialog,controller,by_id[tree.selection()[0]],edit=False)
                if dialog.winfo_exists():dialog.grab_set()
        if controller:ttk.Button(detailbar,text='Ảnh & chi tiết',command=open_detail).pack(side='right')
        def details(_event=None):
            if tree.selection():
                item = by_id[tree.selection()[0]]
                preview.configure(text=' • '.join(filter(None,[item.get('description'),item.get('location'),item.get('hours'), 'Cần hẹn trước' if item.get('requires_schedule') else 'Không giới hạn suất theo lịch'])))
        tree.bind('<<TreeviewSelect>>',details,add='+')

    def list_categories():
        clear_body()
        filters = ttk.Frame(body)
        filters.pack(fill='x')
        ttk.Label(filters, text='Tìm loại dịch vụ').pack(side='left', padx=(0, 8))
        entry = ttk.Entry(filters, textvariable=query, width=28)
        entry.pack(side='left')
        ttk.Label(body, text='Nhấp đúp vào một loại để xem các dịch vụ bên trong.').pack(anchor='w', pady=(8, 0))
        columns = [column for column in TABLE_COLUMNS['service_categories'] if column[0] != 'id']
        tree = add_tree(body, columns, category_rows, height=9, row_key='name')
        empty = ttk.Label(body)
        empty.pack(anchor='w', pady=(4, 0))
        update_action = show_table(tree, 'Xem dịch vụ', list_items)

        def search(_event=None):
            needle = service_search_key(query.get())
            for name in groups:
                if needle in service_search_key(name):
                    tree.move(name, '', 'end')
                else:
                    tree.selection_remove(name)
                    tree.detach(name)
            empty.configure(text='' if tree.get_children() else 'Không tìm thấy loại dịch vụ.')
            update_action()

        entry.bind('<KeyRelease>', search)
        search()
        entry.focus_set()

    list_categories()
    dialog.bind('<Escape>', lambda _event: dialog.destroy())
    center_dialog(dialog, 650, 475)
    dialog.grab_set()
    dialog.wait_window()
    return selected
