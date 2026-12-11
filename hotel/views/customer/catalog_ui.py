"""Customer browsing catalog; the date-based search and booking flow stay separate."""
from __future__ import annotations
import tkinter as tk
from decimal import Decimal, InvalidOperation
from datetime import date
import re
from hotel.views.customer.theme import (BACKGROUND, DEEP, EDGE, FONT, GOLD, INK, MUTED, NAVY, WHITE, rounded_field, solid_button, text)
from hotel.views.components.presentation import matches
from hotel.views.components.widget_helpers import refresh_booking_dates, error

ALL = 'Tất cả'
BUDGETS = ('Mọi mức giá', 'Dưới 1 triệu', '1 – 2 triệu', 'Trên 2 triệu')
SORTS = ('Giá thấp trước', 'Giá cao trước', 'Sức chứa lớn trước', 'Số phòng')


def base_amount(value):
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    raw = str(value or '').strip()
    if re.fullmatch(r'\d+(?:\.\d{1,2})?', raw):
        return Decimal(raw)
    raw = re.sub(r'(?i)\s*(?:vnđ|vnd|đ|₫)\s*$', '', raw).strip()
    if re.fullmatch(r'\d{1,3}(?:[,.]\d{3})+|\d+', raw):
        return Decimal(raw.replace(',', '').replace('.', ''))
    return None


def filtered_rooms(rooms, query='', kind=ALL, budget=BUDGETS[0], amenity=ALL, sort=SORTS[0]):
    result = []
    for r in rooms:
        if kind != ALL and r['type'] != kind:
            continue
        if amenity != ALL and amenity not in (r.get('amenities') or []):
            continue
        if query and not matches(query, [r.get('number'), r.get('type'), r.get('description'), r.get('view_label'), *(r.get('amenities') or [])]):
            continue
        p = r.get('_base_amount')
        if budget != BUDGETS[0]:
            if p is None:
                continue
            if budget == BUDGETS[1] and p >= 1000000: continue
            if budget == BUDGETS[2] and not 1000000 <= p <= 2000000: continue
            if budget == BUDGETS[3] and p <= 2000000: continue
        result.append(r)
    if sort in SORTS[:2]:
        result.sort(key=lambda r: (r.get('_base_amount') is None, (r.get('_base_amount') or 0) * (-1 if sort == SORTS[1] else 1), str(r['number'])))
    elif sort == SORTS[2]:
        result.sort(key=lambda r: (-int(r['capacity']), str(r['number'])))
    else:
        result.sort(key=lambda r: (not str(r['number']).isdigit(), int(r['number']) if str(r['number']).isdigit() else str(r['number'])))
    return result


def render_catalog(view, restore=False):
    old_snapshot = getattr(view, '_search_snapshot', None)
    old_selection = getattr(view, '_selected_rooms', {}) if restore else {}
    saved = getattr(view, '_catalog_filter_state', {}) if restore else {}
    view._room_detail_open = False
    view._room_mode = 'catalog'
    view._remember_page('rooms')
    view._clear()
    page = tk.Frame(view.content, bg=BACKGROUND, padx=24, pady=18)
    page.pack(fill='x')
    text(page, 'GRANDSTAY HOTEL  /  PHÒNG NGHỈ', 9, GOLD, BACKGROUND, 'bold').pack(anchor='w')
    tk.Label(page, text='Khám phá các phòng nghỉ', font=('Georgia', 25), bg=BACKGROUND, fg=NAVY, anchor='w').pack(fill='x', pady=(3, 3))
    text(page, 'Tìm không gian nghỉ phù hợp với phong cách của bạn.', 10, MUTED, BACKGROUND).pack(anchor='w', pady=(0, 12))
    try:
        # Existing controller returns all active rooms, including rooms occupied on
        # the selected dates. Date inputs are intentionally not shown on this page.
        refresh_booking_dates(view.start, view.end)
        types = list(view.c.public_types())
        by_name = {t['name']: t for t in types}
        if view.type_name.get() not in (ALL, *by_name): view.type_name.set(ALL)
        guests = int(view.guests.get())
        if not 1 <= guests <= 30: raise ValueError('Số khách phải từ 1 đến 30.')
        rooms = [dict(r) for r in view.c.public_room_catalog(view.start.get(), view.end.get())]
        for r in rooms:
            value = by_name.get(r['type'], {}).get('price')
            r['_base_amount'] = base_amount(value)
            r['_base_label'] = (f"{r['_base_amount']:,.0f} đ".replace(',', '.') if r['_base_amount'] is not None else 'Xem giá chi tiết')
        view._search_snapshot = (view.start.get(), view.end.get(), view.guests.get(), view.type_name.get())
    except Exception as exc:
        text(page, f'Không tải được danh sách phòng: {exc}', 11, MUTED, BACKGROUND, wraplength=700, justify='left').pack(anchor='w', pady=12)
        solid_button(page, 'Về trang chủ', view.show_home, light=True).pack(anchor='w')
        view._footer(); return
    view._room_records = rooms
    view._selected_rooms = {r['id']:r for r in rooms if old_snapshot == view._search_snapshot and r['id'] in old_selection and r['bookable']}
    view._room_checks = {}
    # The original detail page does not use these controls, but selection helpers
    # expect them. Keep a real hidden button, never a second visible booking bar.
    view._selection_label = tk.StringVar(master=page, value='')
    view._selection_button = tk.Button(page, command=view._book_selected_rooms)
    filters = tk.Frame(page, bg=WHITE, padx=13, pady=10, highlightbackground=EDGE, highlightthickness=1)
    filters.pack(fill='x', pady=(0, 12))
    filter_head = tk.Frame(filters, bg=WHITE); filter_head.pack(fill='x', pady=(0, 7))
    text(filter_head, 'Tìm kiếm & bộ lọc', 12, NAVY, WHITE, 'bold').pack(side='left')
    query = tk.StringVar(master=page, value=saved.get('query', ''))
    kind = tk.StringVar(master=page, value=saved.get('kind', view.type_name.get()))
    budget = tk.StringVar(master=page, value=saved.get('budget', BUDGETS[0]))
    amenity = tk.StringVar(master=page, value=saved.get('amenity', ALL))
    sort = tk.StringVar(master=page, value=saved.get('sort', SORTS[0]))
    fields = tk.Frame(filters, bg=WHITE); fields.pack(fill='x')
    controls = []
    def field(caption, var, choices=None):
        cell = tk.Frame(fields, bg=WHITE)
        text(cell, caption, 9, MUTED, WHITE, 'bold').pack(anchor='w', pady=(0, 3))
        if choices and var.get() not in choices: var.set(choices[0])
        rounded_field(cell, var, choices=choices).pack(fill='x')
        controls.append(cell)
    field('Tên hạng / số phòng / tiện nghi', query)
    field('Hạng phòng', kind, [ALL] + sorted({r['type'] for r in rooms}))
    field('Giá cơ bản / đêm', budget, BUDGETS)
    field('Tiện nghi', amenity, [ALL] + sorted({a for r in rooms for a in (r.get('amenities') or [])}))
    field('Sắp xếp', sort, SORTS)
    reset_box = tk.Frame(fields, bg=WHITE)
    controls.append(reset_box)
    def reset():
        query.set(''); kind.set(ALL); budget.set(BUDGETS[0]); amenity.set(ALL); sort.set(SORTS[0])
    solid_button(reset_box, 'Xóa lọc', reset, light=True).pack(fill='x')
    result_head = tk.Frame(page, bg=BACKGROUND); result_head.pack(fill='x', pady=(0, 4))
    result_count = text(result_head, '', 12, NAVY, BACKGROUND, 'bold'); result_count.pack(side='left')
    text(result_head, 'Giá thực tế theo lịch lưu trú', 9, MUTED, BACKGROUND).pack(side='right')
    cards = tk.Frame(page, bg=BACKGROUND); cards.pack(fill='x')
    tiles = []
    current_cols = 2
    filter_mode = None
    pending = None

    def make_card(room):
        tile = tk.Frame(cards, bg=WHITE, highlightbackground=EDGE, highlightthickness=1)
        pic = tk.Frame(tile, bg=BACKGROUND, height=170, width=1); pic.pack(fill='x'); pic.pack_propagate(False)
        view._room_picture(pic, room, 170)
        tk.Label(pic, text=room['type'], bg=DEEP, fg=WHITE, font=(FONT, 9, 'bold'), padx=9, pady=4).place(x=9,y=9)
        body = tk.Frame(tile, bg=WHITE, padx=12, pady=10); body.pack(fill='both', expand=True)
        title = tk.Label(body, text=f"Phòng {room['number']}", font=('Georgia',17), bg=WHITE, fg=NAVY, anchor='w'); title.pack(fill='x')
        area = room.get('area_sqm')
        try: area_text = f'{Decimal(str(area)):g} m² · ' if Decimal(str(area or 0))>0 else ''
        except (InvalidOperation, ValueError): area_text = ''
        facts = text(body, f"{area_text}{room['capacity']} khách · Tầng {room['floor']}", 10, MUTED, WHITE, anchor='w', justify='left'); facts.pack(fill='x', pady=(4,5))
        amenities = list(room.get('amenities') or [])
        details = ' · '.join(amenities[:3]) + (f' +{len(amenities)-3}' if len(amenities)>3 else '')
        extra = text(body, details or 'Xem thông tin phòng', 9, DEEP, WHITE, anchor='w', justify='left'); extra.pack(fill='x', pady=(0,7))
        body.bind('<Configure>', lambda e: (facts.configure(wraplength=max(70,e.width-24)), extra.configure(wraplength=max(70,e.width-24))))
        tk.Frame(body,bg=EDGE,height=1).pack(fill='x',pady=(1,8))
        price = tk.Frame(body,bg=WHITE); price.pack(fill='x')
        text(price, 'Giá cơ bản / đêm' if room['_base_amount'] is not None else 'Giá phòng', 9, MUTED, WHITE).pack(anchor='w')
        text(price, room['_base_label'], 14, DEEP, WHITE, 'bold').pack(anchor='w')
        solid_button(body, 'Xem chi tiết  →', lambda r=room:view._room_details(r), light=True).pack(fill='x',pady=(8,0))
        view._highlight_room_card(tile)
        return tile

    def place_tiles():
        for col in range(3): cards.columnconfigure(col, weight=1 if col<current_cols else 0, uniform='catalog' if col<current_cols else '')
        for i,tile in enumerate(tiles): tile.grid(row=i//current_cols,column=i%current_cols,sticky='nsew',padx=5,pady=5)

    def draw():
        nonlocal pending, tiles
        pending = None
        visible = filtered_rooms(rooms,query.get(),kind.get(),budget.get(),amenity.get(),sort.get())
        view._catalog_filter_state = dict(query=query.get(),kind=kind.get(),budget=budget.get(),amenity=amenity.get(),sort=sort.get())
        for w in cards.winfo_children(): w.destroy()
        tiles = []
        result_count.configure(text=f'{len(visible)} phòng phù hợp')
        if visible:
            tiles = [make_card(r) for r in visible]; place_tiles()
        else:
            text(cards,'Không có phòng phù hợp. Hãy thử đổi bộ lọc.',11,MUTED,BACKGROUND).grid(row=0,column=0,columnspan=3,sticky='w',pady=25)
        view._fit_page()

    def schedule(*_):
        nonlocal pending
        if pending is not None: page.after_cancel(pending)
        pending = page.after(150,draw)
    traces = [(var,var.trace_add('write',schedule)) for var in (query,kind,budget,amenity,sort)]
    def cleanup(event):
        nonlocal pending
        if event.widget is not page: return
        if pending is not None:
            try: page.after_cancel(pending)
            except tk.TclError: pass
            pending = None
        for var,token in traces:
            try: var.trace_remove('write',token)
            except tk.TclError: pass
    page.bind('<Destroy>',cleanup,add='+')
    def resize(event):
        nonlocal current_cols,filter_mode
        width = event.width - 48
        cols = 3 if width >= 960 else 2 if width >= 570 else 1
        if cols != current_cols: current_cols = cols; place_tiles()
        mode = 3 if width >= 1000 else 2 if width >= 560 else 1
        if mode == filter_mode: return
        filter_mode = mode
        for i in range(5): fields.columnconfigure(i,weight=0,uniform='')
        for w in controls: w.grid_forget()
        if mode == 2:
            for i in range(2): fields.columnconfigure(i,weight=1,uniform='filter')
            positions = [(0,0,2),(1,0,1),(1,1,1),(2,0,1),(2,1,1),(3,1,1)]
        elif mode == 1:
            fields.columnconfigure(0,weight=1)
            positions = [(i,0,1) for i in range(len(controls))]
        else:
            # wide: single search row, 4 filter controls + clear below
            for i in range(5): fields.columnconfigure(i,weight=1 if i<4 else 0,uniform='wide' if i<4 else '')
            positions = [(0,0,4),(1,0,1),(1,1,1),(1,2,1),(1,3,1),(0,4,1)]
        for w,(row,col,span) in zip(controls,positions): w.grid(row=row,column=col,columnspan=span,sticky='sew',padx=4,pady=3)
    page.bind('<Configure>',resize,add='+')
    # Initial layout even before Tk emits the first Configure event.
    class Initial: width=max(600,view.canvas.winfo_width())
    resize(Initial())
    draw(); view._footer()
