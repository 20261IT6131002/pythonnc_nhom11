"""Thanh menu trái dùng chung cho trang quản trị và lễ tân."""
import tkinter as tk
from tkinter import ttk

from hotel.views.operations_theme import (
    ACCENT, ACCENT_HOVER, EDGE, NAVY, SEMIBOLD, SIDEBAR, SIDEBAR_HOVER, WHITE, brand,
)


NAV_GROUPS = [
    ('LỄ TÂN', [('dashboard','Tổng quan hôm nay'), ('bookings','Đặt / nhận / trả phòng'), ('calendar','Lịch phòng'), ('staying','Khách đang lưu trú')]),
    ('TRA CỨU', [('rooms','Danh sách phòng'), ('types','Loại phòng & giá'), ('customers','Hồ sơ khách hàng')]),
    ('DỊCH VỤ', [('service_orders','Yêu cầu dịch vụ'), ('services','Danh mục dịch vụ'), ('promotions','Khuyến mãi')]),
    ('THANH TOÁN', [('invoices','Hóa đơn & thanh toán'), ('deposits','Đặt cọc'), ('refunds','Hoàn tiền')]),
    ('HỖ TRỢ', [('chat','Trợ lý lễ tân')]),
]


class SidebarPageButton(tk.Button):
    """An outlined page action with a clear selected and keyboard focus state."""

    def __init__(self, parent, text, command, *, nested=False):
        super().__init__(parent, command=command, anchor='w', cursor='hand2',
                         font=(SEMIBOLD, 10), padx=12 if nested else 8, pady=5,
                         relief='flat', bd=0, highlightthickness=1,
                         highlightcolor=ACCENT_HOVER, takefocus=True)
        self._page_text = text
        self.set_selected(False)

    def set_selected(self, selected):
        self.configure(text=f"{'●' if selected else '›'}  {self._page_text}",
                       bg=ACCENT if selected else WHITE, fg=WHITE if selected else NAVY,
                       activebackground=ACCENT_HOVER if selected else SIDEBAR_HOVER,
                       activeforeground=WHITE if selected else NAVY,
                       highlightbackground=ACCENT if selected else '#d7bfb9')


def build_sidebar(view, app, allowed_tabs):
    """Sidebar có vùng menu cuộn, phù hợp cả màn hình laptop thấp."""
    if getattr(view, 'admin', False):
        from hotel.views.admin.admin_workspace import build_admin_sidebar
        return build_admin_sidebar(view, app, allowed_tabs)
    left = tk.Frame(view, bg=SIDEBAR, width=224, highlightbackground=EDGE, highlightthickness=1)
    left.pack(side='left', fill='y')
    left.pack_propagate(False)
    logo = brand(left, tagline='LỄ TÂN · GRANDSTAY')
    logo.pack(anchor='w', padx=20, pady=(18, 16))
    tk.Frame(left, bg=EDGE, height=1).pack(fill='x', padx=16, pady=(0, 8))
    buttons = {}

    # The brand and footer stay in place as the navigation groups scroll.
    footer = tk.Frame(left, bg=SIDEBAR)
    footer.pack(side='bottom', fill='x', pady=(5, 10))
    tk.Frame(footer, bg=EDGE, height=1).pack(fill='x', padx=16, pady=(0, 6))
    SidebarPageButton(footer, 'Trang khách hàng', lambda: view._leave_workspace(app.show_guest)).pack(fill='x', padx=10)

    viewport = tk.Frame(left, bg=SIDEBAR)
    viewport.pack(fill='both', expand=True)
    scrollbar = ttk.Scrollbar(viewport, orient='vertical')
    scrollbar.pack(side='right', fill='y')
    canvas = tk.Canvas(viewport, bg=SIDEBAR, highlightthickness=0,
                       borderwidth=0, yscrollcommand=scrollbar.set)
    canvas.pack(side='left', fill='both', expand=True)
    scrollbar.configure(command=canvas.yview)
    content = tk.Frame(canvas, bg=SIDEBAR)
    window = canvas.create_window((0, 0), window=content, anchor='nw')
    content.bind('<Configure>', lambda _event: canvas.configure(
        scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda event: canvas.itemconfigure(
        window, width=event.width))

    for heading, entries in NAV_GROUPS:
        entries = [(key, label) for key, label in entries
                   if key in allowed_tabs and key != 'users']
        if not entries:
            continue
        group_title = tk.Frame(content, bg=SIDEBAR)
        group_title.pack(fill='x', padx=12, pady=(10, 4))
        tk.Label(group_title, text=heading, fg=NAVY, bg=SIDEBAR,
                 font=(SEMIBOLD, 9, 'bold')).pack(side='left')
        tk.Frame(group_title, bg=EDGE, height=1).pack(side='left', fill='x', expand=True, padx=(8, 0))
        for key, label in entries:
            button = SidebarPageButton(content, label, lambda tab=key: view._on_nav(tab))
            button.pack(fill='x', padx=10, pady=2)
            buttons[key] = button

    def scroll_menu(event):
        if getattr(event, 'num', None) in (4, 5):
            amount = -2 if event.num == 4 else 2
        else:
            delta = getattr(event, 'delta', 0)
            amount = -2 if delta > 0 else 2
        canvas.yview_scroll(amount, 'units')

    def bind_wheel(widget):
        widget.bind('<MouseWheel>', scroll_menu)
        widget.bind('<Button-4>', scroll_menu)
        widget.bind('<Button-5>', scroll_menu)
        for child in widget.winfo_children():
            bind_wheel(child)

    from hotel.views.components.wheel import attach_wheel
    attach_wheel(canvas)
    return buttons
