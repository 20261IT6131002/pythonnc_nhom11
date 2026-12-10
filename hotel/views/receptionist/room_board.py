"""Compact interactive room board, grouped by floor; no direct database writes."""
import tkinter as tk
from tkinter import ttk
from datetime import date, timedelta
from collections import Counter
from hotel.models.common import hotel_today
from hotel.views.components.widget_helpers import date_entry
from hotel.views.operations_theme import (ACCENT, BACKGROUND, EDGE, INK, MUTED, NAVY, PANEL_TINT,
                                          SEMIBOLD, SIDEBAR, SUCCESS, SUCCESS_TINT, WARNING,
                                          WARNING_TINT, WHITE, text)

STATES = {
    'available': ('Có thể đặt', SUCCESS_TINT, SUCCESS),
    'reserved': ('Đã giữ/đặt', WARNING_TINT, WARNING),
    'occupied': ('Đang có khách', PANEL_TINT, ACCENT),
    'inactive': ('Ngừng bán', SIDEBAR, MUTED),
    'dirty': ('Chờ dọn', WARNING_TINT, WARNING),
}

def room_board(view):
    view._push_current_page(); view._current_page_callback=view._room_map_page
    for w in view.body.winfo_children(): w.destroy()
    view.tree,view.rows=None,[]
    text(view.body,'Sơ đồ phòng',22,NAVY,BACKGROUND,'bold').pack(anchor='w')
    text(view.body,'Xem tình trạng đặt phòng theo ngày. Chọn một phòng để mở thông tin hoặc đặt mới.',10,MUTED,BACKGROUND,wraplength=800).pack(anchor='w',pady=(4,10))
    controls=tk.Frame(view.body,bg=WHITE,padx=8,pady=8,highlightbackground=EDGE,highlightthickness=1)
    controls.pack(fill='x')
    day=tk.StringVar(value=hotel_today().isoformat());loaded_day=tk.StringVar(value=day.get()); kind=tk.StringVar(value='Tất cả'); floor=tk.StringVar(value='Tất cả tầng')
    ttk.Label(controls,text='Ngày xem').pack(side='left',padx=4);date_entry(controls,day,11,min_date=hotel_today).pack(side='left')
    ttk.Button(controls,text='Hôm nay',command=lambda:(day.set(hotel_today().isoformat()),view._safe(load))).pack(side='left',padx=4)
    ttk.Combobox(controls,textvariable=kind,values=['Tất cả']+[v[0] for v in STATES.values()],width=15,state='readonly').pack(side='left',padx=4)
    floor_box=ttk.Combobox(controls,textvariable=floor,values=['Tất cả tầng'],width=12,state='readonly');floor_box.pack(side='left',padx=4)
    ttk.Button(controls,text='Cập nhật',style='Accent.TButton',command=lambda:view._safe(load)).pack(side='right')
    summary=tk.Frame(view.body,bg=BACKGROUND);summary.pack(fill='x',pady=8)
    caption=text(view.body,'',9,MUTED,BACKGROUND,wraplength=850,justify='left');caption.pack(anchor='w')
    holder=tk.Frame(view.body,bg=BACKGROUND);holder.pack(fill='both',expand=True)
    canvas=tk.Canvas(holder,bg=BACKGROUND,highlightthickness=0);scroll=ttk.Scrollbar(holder,orient='vertical',command=canvas.yview)
    scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
    content=tk.Frame(canvas,bg=BACKGROUND);win=canvas.create_window(0,0,window=content,anchor='nw')
    content.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width))
    from hotel.views.components.wheel import attach_wheel
    attach_wheel(canvas)
    def open_room(room):
        if room.get('booking_code'):
            row=next((r for r in view.c.table('bookings') if r['code']==room['booking_code']),None)
            if not row: raise ValueError('Không tìm thấy đơn. Hãy làm mới sơ đồ.')
            from hotel.views.components.booking_detail import staff_detail
            def work():
                view._desk_filter='all';view._desk_query=row['code'];view._desk_selected=str(row['id']);view._on_nav('bookings')
            staff_detail(view,row,on_work=work if not view.admin else None)
        elif room['status']=='available':
            start=loaded_day.get();end=(date.fromisoformat(start)+timedelta(days=1)).isoformat()
            view._staff_booking_search=(start,end,'1');view._book(room_id=room['id'])
    def load():
        rooms=view.c.room_map(day.get()); loaded_day.set(day.get()); counts=Counter(r['status'] for r in rooms)
        floors=['Tất cả tầng']+[f'Tầng {f}' for f in sorted({r['floor'] for r in rooms})];floor_box.configure(values=floors)
        if floor.get() not in floors: floor.set(floors[0])
        for w in summary.winfo_children()+content.winfo_children():w.destroy()
        for i,(key,(label,bg,fg)) in enumerate(STATES.items()):
            tk.Label(summary,text=f'{label}: {counts[key]}',bg=bg,fg=fg,font=(SEMIBOLD,10),pady=9).grid(row=0,column=i,sticky='ew',padx=3);summary.columnconfigure(i,weight=1,uniform='status')
        caption.configure(text=f'Trạng thái ngày {date.fromisoformat(loaded_day.get()):%d/%m/%Y}; chỉ ngày hôm nay phản ánh khách đang lưu trú thực tế. Đặt nhiều đêm sẽ được kiểm tra lại.')
        shown=[r for r in rooms if (kind.get()=='Tất cả' or STATES[r['status']][0]==kind.get()) and (floor.get()=='Tất cả tầng' or floor.get()==f"Tầng {r['floor']}")]
        if not shown: text(content,'Không có phòng phù hợp bộ lọc.',11,MUTED,BACKGROUND).pack(pady=20)
        for f in sorted({r['floor'] for r in shown}):
            text(content,f'Tầng {f}',12,NAVY,BACKGROUND,'bold').pack(anchor='w',pady=(9,5));grid=tk.Frame(content,bg=BACKGROUND);grid.pack(fill='x')
            for col in range(3):grid.columnconfigure(col,weight=1,uniform='room')
            for i,r in enumerate(x for x in shown if x['floor']==f):
                label,bg,fg=STATES[r['status']];card=tk.Frame(grid,bg=WHITE,highlightbackground=EDGE,highlightthickness=1,padx=9,pady=8);card.grid(row=i//3,column=i%3,sticky='nsew',padx=3,pady=4)
                text(card,f"Phòng {r['number']} · {r['type']}",11,NAVY,WHITE,'bold',wraplength=210,justify='left').pack(anchor='w')
                tk.Label(card,text=label,bg=bg,fg=fg,font=(SEMIBOLD,9),padx=8,pady=4).pack(anchor='w',pady=5)
                if r.get('booking_code'): text(card,r['customer']+' · '+r['booking_code'],9,INK,WHITE,wraplength=210,justify='left').pack(anchor='w')
                if r['status']=='dirty':
                    def clean(room=r):
                        from tkinter import messagebox
                        if messagebox.askyesno('Dọn phòng', f"Xác nhận phòng {room['number']} đã dọn sạch?", parent=view):
                            view.c.mark_room_ready(room['id']);load()
                    ttk.Button(card,text='Đã dọn xong',style='Accent.TButton',command=lambda fn=clean:view._safe(fn)).pack(anchor='e',pady=5)
                if r.get('booking_code') or r['status']=='available':
                    ttk.Button(card, text='Chi tiết đơn' if r.get('booking_code') else 'Đặt phòng',
                               style='TButton' if r.get('booking_code') else 'Accent.TButton',
                               command=lambda room=r:view._safe(lambda:open_room(room))).pack(anchor='e',pady=(5,0))
        canvas.yview_moveto(0)
    for var in (kind,floor): var.trace_add('write',lambda *_:view._safe(load))
    load()
