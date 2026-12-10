"""Customer-facing booking colors; staff screens keep their own theme."""
from hotel.views.components.theme import (
    FONT, WHITE, SIDEBAR, SIDEBAR_HOVER, brand as base_brand, hotel_art, text as base_text,
    solid_button as base_button,
)

BACKGROUND = '#faf6f3'
SURFACE = '#fcf9f7'
TITLE_FONT = 'Georgia'
DEEP = '#650f0d'
NAVY = '#482421'
INK = '#28201d'
MUTED = '#756460'
EDGE = '#e2d2ce'
GOLD = '#87302f'
GOLD_LIGHT = '#f7e7e3'


def text(parent, value, size=11, fg=INK, bg=WHITE, weight='normal', **kwargs):
    label = base_text(parent, value, size, fg, bg, weight, **kwargs)
    if weight == 'bold':
        label.configure(font=(FONT, size, 'bold'))
    else:
        label.configure(font=(FONT, max(size, 10)))
    return label


def solid_button(parent, title, command, *, light=False, width=None):
    normal = '#f8ebe8' if light else DEEP
    hover = '#f7e7e3' if light else '#87302f'
    button = base_button(parent, title, command, light=light, width=width)
    button.configure(bg=normal, fg=DEEP if light else WHITE,
                     activebackground=hover, activeforeground=DEEP if light else WHITE,
                     disabledforeground='#ae9c97', font=(FONT, 10, 'bold'),
                     padx=15, pady=9, highlightthickness=0)
    button.bind('<Enter>', lambda _: button.configure(bg=hover) if str(button.cget('state')) != 'disabled' else None, add='+')
    button.bind('<Leave>', lambda _: button.configure(bg=normal), add='+')
    return button

def rounded_field(parent, variable, *, command=None, choices=None, visible_rows=None):
    """Keep a native keyboard-accessible control inside a rounded outline."""
    import tkinter as tk
    from tkinter import ttk
    shell = tk.Canvas(parent, width=135, height=42, bg=parent.cget('bg'),
                      highlightthickness=0, bd=0)
    fill = '#fcf9f7'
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
    item = shell.create_window(12, 21, anchor='w', window=control)
    custom_arrow = visible_rows is None and (choices is not None or command)
    if custom_arrow:
        arrow = shell.create_text(0, 21, text='▾', fill=DEEP)
        def activate(_):
            if command:
                command()
            else:
                menu.tk_popup(control.winfo_rootx(), control.winfo_rooty()+control.winfo_height())
        shell.bind('<Button-1>', activate)
        shell.configure(cursor='hand2')
    def resize(event):
        w, h = max(2, event.width-1), max(2, event.height-1)
        r = min(10, w/2, h/2)
        shell.coords(outline, r,1,w-r,1,w,1,w,r,w,h-r,w,h,w-r,h,r,h,1,h,1,h-r,1,r,1,1)
        shell.coords(item, 12, event.height/2)
        shell.itemconfigure(item, width=max(1, w-(40 if custom_arrow else 24)))
        if custom_arrow:
            shell.coords(arrow, w-14, h/2)
    shell.bind('<Configure>', resize)
    control.bind('<FocusIn>', lambda _: shell.itemconfigure(outline, outline=GOLD, width=2))
    control.bind('<FocusOut>', lambda _: shell.itemconfigure(outline, outline=EDGE, width=1))
    return shell


def brand(parent, *, on_dark=False, tagline='HOTEL & RESORT'):
    import tkinter as tk
    if on_dark:
        return base_brand(parent, on_dark=True, tagline=tagline)
    holder = tk.Frame(parent, bg=WHITE)
    mark = tk.Label(holder, text='G', bg=DEEP, fg=WHITE, font=(TITLE_FONT, 22, 'bold'), padx=10, pady=3)
    mark.pack(side='left', padx=(0, 9))
    caption = tk.Frame(holder, bg=WHITE)
    caption.pack(side='left')
    tk.Label(caption, text='GrandStay Hotel', font=(TITLE_FONT, 18), bg=WHITE, fg=NAVY).pack(anchor='w')
    tk.Label(caption, text=tagline, font=(FONT, 8, 'bold'), bg=WHITE, fg=GOLD).pack(anchor='w')
    return holder
