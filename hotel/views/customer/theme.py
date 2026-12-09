"""Customer-facing booking colors; staff screens keep their own theme."""
from hotel.views.components.theme import (
    FONT, WHITE, SIDEBAR, SIDEBAR_HOVER, brand, hotel_art, text as base_text,
    solid_button as base_button,
)

BACKGROUND = '#fbf7f4'
DEEP = '#631727'
NAVY = '#501621'
INK = '#35282a'
MUTED = '#705e62'
EDGE = '#e5d8d1'
GOLD = '#8b2a3d'
GOLD_LIGHT = '#f3dfc6'


def text(parent, value, size=11, fg=INK, bg=WHITE, weight='normal', **kwargs):
    label = base_text(parent, value, size, fg, bg, weight, **kwargs)
    if weight == 'bold':
        label.configure(font=('Segoe UI Semibold', size))
    else:
        label.configure(font=(FONT, max(size, 10)))
    return label


def solid_button(parent, title, command, *, light=False, width=None):
    button = base_button(parent, title, command, light=light, width=width)
    button.configure(bg='#f8ebe4' if light else '#842237',
                     fg=DEEP if light else WHITE,
                     activebackground='#cceaff' if light else DEEP,
                     font=('Segoe UI Semibold', 10), padx=16, pady=8)
    return button

def rounded_field(parent, variable, *, command=None, choices=None, visible_rows=None):
    """Keep a native keyboard-accessible control inside a rounded outline."""
    import tkinter as tk
    from tkinter import ttk
    shell = tk.Canvas(parent, width=135, height=38, bg=parent.cget('bg'),
                      highlightthickness=0, bd=0)
    fill = '#f4f9fc'
    outline = shell.create_polygon(0, 0, 1, 0, 1, 1, smooth=True,
                                   fill=fill, outline=EDGE)
    options = dict(textvariable=variable, bg=fill, fg=INK, bd=0, relief='flat',
                   highlightthickness=0, font=(FONT, 10), takefocus=True)
    if visible_rows is not None:
        control = ttk.Combobox(shell, textvariable=variable, values=tuple(choices),
                               height=visible_rows, state='readonly', font=(FONT, 10))
    elif choices is not None:
        control = tk.Menubutton(shell, **options, anchor='w', cursor='hand2')
        menu = tk.Menu(control, tearoff=False)
        for value in choices:
            menu.add_radiobutton(label=value, variable=variable, value=value)
        control.configure(menu=menu)
    elif command:
        control = tk.Button(shell, **options, command=command, anchor='w', cursor='hand2')
    else:
        control = tk.Entry(shell, **options)
    item = shell.create_window(12, 19, anchor='w', window=control)
    custom_arrow = visible_rows is None and (choices is not None or command)
    if custom_arrow:
        arrow = shell.create_text(0, 19, text='▾', fill=DEEP)
        def activate(_):
            if command:
                command()
            else:
                menu.tk_popup(control.winfo_rootx(), control.winfo_rooty()+control.winfo_height())
        shell.bind('<Button-1>', activate)
        shell.configure(cursor='hand2')
    def resize(event):
        w, h, r = event.width-1, event.height-1, 12
        shell.coords(outline, r,1,w-r,1,w,1,w,r,w,h-r,w,h,w-r,h,r,h,1,h,1,h-r,1,r,1,1)
        shell.itemconfigure(item, width=max(1, w-(24 if visible_rows else 40)))
        if custom_arrow:
            shell.coords(arrow, w-14, h/2)
    shell.bind('<Configure>', resize)
    control.bind('<FocusIn>', lambda _: shell.itemconfigure(outline, outline=GOLD, width=2))
    control.bind('<FocusOut>', lambda _: shell.itemconfigure(outline, outline=EDGE, width=1))
    return shell
