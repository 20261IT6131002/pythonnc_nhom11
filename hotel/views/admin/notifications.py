"""Admin notices: role-scoped live data, card layout consistent with customer pages."""
import tkinter as tk
from tkinter import ttk, messagebox
from hotel.views.operations_theme import ACCENT, BACKGROUND, EDGE, FONT, GOLD_LIGHT, MUTED, NAVY, WHITE, text
from hotel.views.components.wheel import attach_wheel
from hotel.views.components.widget_helpers import error
from hotel.views.components.notifications import open_center


def filter_notices(rows, mode):
    return [r for r in rows if mode == 'all' or bool(r['read']) == (mode == 'read')]


def render_notifications(view):
    if not view.admin:
        raise PermissionError('Chỉ Admin được mở trang này.')
    top = tk.Frame(view.body, bg=BACKGROUND)
    top.pack(fill='x', pady=(0, 10))
    filters = tk.Frame(top, bg=BACKGROUND)
    filters.pack(side='left')
    commands = tk.Frame(view.body, bg=BACKGROUND)
    commands.pack(fill='x', pady=(0, 8))
    choice = tk.StringVar(master=top, value=getattr(view, '_admin_notice_filter', 'all'))
    rows = []
    mode_buttons = {}
    holder = tk.Frame(view.body, bg=BACKGROUND)
    holder.pack(fill='both', expand=True)
    canvas = tk.Canvas(holder, bg=BACKGROUND, bd=0, highlightthickness=0)
    scroll = ttk.Scrollbar(holder, orient='vertical', command=canvas.yview)
    scroll.pack(side='right', fill='y'); canvas.pack(side='left', fill='both', expand=True)
    canvas.configure(yscrollcommand=scroll.set)
    panel = tk.Frame(canvas, bg=BACKGROUND)
    win = canvas.create_window((0, 0), window=panel, anchor='nw')
    panel.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win, width=e.width))
    attach_wheel(canvas)

    def load():
        try:
            rows[:] = view.c.notifications()
        except Exception as exc:
            error(view, exc)
            return
        view._refresh_admin_notice_badge(rows)
        draw()

    def mark(r):
        try:
            view.c.mark_notification(r['id'])
        except Exception as exc:
            error(view, exc); return
        load()

    def mark_all():
        try:
            for r in rows:
                if not r['read']:
                    view.c.mark_notification(r['id'])
        except Exception as exc:
            error(view, exc)
        load()

    def detail(r):
        if not r['read']:
            mark(r)
        messagebox.showinfo(r['title'], f"{r.get('date','')}\n{r.get('code') or ''}\n\n{r.get('body') or ''}", parent=view.winfo_toplevel())

    def draw():
        view._admin_notice_filter = choice.get()
        unread = sum(not r['read'] for r in rows)
        for key, label in [('all', f'Tất cả ({len(rows)})'), ('unread', f'Chưa đọc ({unread})'), ('read', f'Đã đọc ({len(rows)-unread})')]:
            mode_buttons[key].configure(text=label)
        all_btn.configure(state='normal' if unread else 'disabled')
        for child in panel.winfo_children(): child.destroy()
        if len(rows) == 200:
            text(panel, 'Hiển thị tối đa 200 thông báo gần nhất. Đánh dấu tất cả áp dụng cho danh sách này.', 9, MUTED, BACKGROUND).pack(anchor='w', pady=5)
        visible = filter_notices(rows, choice.get())
        if not visible:
            text(panel, 'Không có thông báo phù hợp.', 11, MUTED, BACKGROUND).pack(anchor='w', pady=14)
        for r in visible:
            card = tk.Frame(panel, bg=WHITE, padx=12, pady=10, highlightthickness=1, highlightbackground=EDGE if r['read'] else ACCENT)
            card.pack(fill='x', pady=(0, 8), padx=(0, 4))
            tk.Label(card, text='✓' if r['read'] else '●', width=2, font=(FONT, 15), fg=NAVY, bg=BACKGROUND if r['read'] else GOLD_LIGHT).pack(side='left', anchor='n', padx=(0,10))
            actions = tk.Frame(card, bg=WHITE); actions.pack(side='right', padx=(8,0))
            ttk.Button(actions, text='Xem chi tiết', style='Accent.TButton' if not r['read'] else 'TButton', command=lambda r=r: detail(r)).pack(fill='x', pady=2)
            if not r['read']:
                ttk.Button(actions, text='Đánh dấu đã đọc', command=lambda r=r: mark(r)).pack(fill='x', pady=2)
            info = tk.Frame(card, bg=WHITE); info.pack(side='left', fill='both', expand=True)
            title = text(info, r['title'], 11, NAVY, WHITE, 'bold', justify='left', wraplength=360); title.pack(anchor='w')
            text(info, 'Đã đọc' if r['read'] else 'Chưa đọc', 9, MUTED if r['read'] else ACCENT, WHITE).pack(anchor='w')
            body = str(r.get('body') or '')
            desc = text(info, body if len(body) <= 240 else body[:237]+'…', 10, MUTED, WHITE, justify='left', wraplength=360); desc.pack(anchor='w', pady=4)
            text(info, ' · '.join(x for x in (str(r.get('date') or ''), str(r.get('code') or '')) if x), 9, MUTED, WHITE).pack(anchor='w')
            info.bind('<Configure>', lambda e, t=title, d=desc: (t.configure(wraplength=max(100,e.width-4)), d.configure(wraplength=max(100,e.width-4))))
        canvas.yview_moveto(0)

    for key in ('all', 'unread', 'read'):
        b = tk.Radiobutton(filters, variable=choice, value=key, indicatoron=False, command=draw,
                           bg=WHITE, fg=NAVY, selectcolor=GOLD_LIGHT, activebackground=BACKGROUND,
                           bd=0, font=(FONT,10), padx=12, pady=7)
        b.pack(side='left', padx=(0,5)); mode_buttons[key] = b
    all_btn = ttk.Button(commands, text='Đánh dấu tất cả đã đọc', command=mark_all)
    all_btn.pack(side='right')
    ttk.Button(commands, text='Làm mới', command=load).pack(side='right', padx=6)
    ttk.Button(commands, text='Hàng đợi email', command=lambda: view._safe(lambda: open_center(view, view.c, mail_only=True))).pack(side='left')
    load()

    def auto_refresh():
        latest=view.c.notifications()
        if latest==rows:return
        y=canvas.yview()[0];rows[:]=latest;view._refresh_admin_notice_badge(rows);draw();canvas.yview_moveto(y)
    view._task_refresh=auto_refresh
