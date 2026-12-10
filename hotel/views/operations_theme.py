"""GrandStay visual styles for the admin and reception workspaces."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from hotel.views.components.theme import hotel_art
from hotel.views.customer.theme import (
    BACKGROUND, DEEP, EDGE, FONT, GOLD, GOLD_LIGHT, INK, MUTED, NAVY, WHITE,
    solid_button, text,
)


ACCENT = '#650f0d'
ACCENT_HOVER = DEEP
SIDEBAR = '#fffaf8'
SIDEBAR_HOVER = '#f5e4e0'
SIDEBAR_TEXT = '#6f5551'
PANEL_TINT = '#fcf9f7'
DANGER = '#9b3548'
DANGER_TINT = '#fbeaf0'
SUCCESS = '#216449'
SUCCESS_TINT = '#e8f5ef'
WARNING = '#805716'
WARNING_TINT = '#fff3dc'
SEMIBOLD = 'Segoe UI Semibold'
STAFF_THEME = 'grandstay-operations'


def brand(parent, *, on_dark=False, tagline='HOTEL MANAGEMENT', compact=False):
    """Render the shared GrandStay mark on the workspace's navigation surface."""
    bg = parent.cget('background')
    fg = WHITE if on_dark else NAVY
    holder = tk.Frame(parent, bg=bg)
    mark = tk.Canvas(holder, width=40, height=40, bg=bg, highlightthickness=0)
    mark.pack(side='left', padx=(0, 10))
    mark.create_rectangle(1, 1, 39, 39, fill=ACCENT, outline='')
    mark.create_text(20, 19, text='G', fill=WHITE, font=('Georgia', 23, 'bold'))
    caption = tk.Frame(holder, bg=bg)
    caption.pack(side='left')
    tk.Label(caption,text='GrandStay Hotel',font=('Georgia',13 if compact else 16),fg=fg,bg=bg).pack(anchor='w')
    text(caption, tagline, 9, GOLD_LIGHT if on_dark else GOLD, bg, 'bold').pack(anchor='w')
    return holder


def install_staff_theme(widget):
    """Activate the workspace styles and return the preceding Tk theme name."""
    style = ttk.Style(widget)
    previous = style.theme_use()
    if STAFF_THEME not in style.theme_names():
        parent = 'clam' if 'clam' in style.theme_names() else previous
        style.theme_create(STAFF_THEME, parent=parent, settings=_settings())
    if previous != STAFF_THEME:
        style.theme_use(STAFF_THEME)
    return previous


def restore_staff_theme(widget, previous_name):
    if previous_name == STAFF_THEME:
        return
    try:
        style = ttk.Style(widget)
        if style.theme_use() == STAFF_THEME:
            style.theme_use(previous_name)
    except tk.TclError:
        # The root interpreter may be closing along with the view.
        pass


def is_staff_theme(widget):
    return ttk.Style(widget).theme_use() == STAFF_THEME


def _settings():
    disabled_text = '#8d7872'
    disabled_bg = '#edf2f6'
    flat = dict(lightcolor=EDGE, darkcolor=EDGE, bordercolor=EDGE, relief='flat')
    primary = dict(lightcolor=ACCENT, darkcolor=ACCENT, bordercolor=ACCENT, focuscolor=GOLD_LIGHT,
                   background=ACCENT, foreground=WHITE)
    return {
        '.': {'configure': {'font': (FONT, 10), 'background': WHITE, 'foreground': INK,
                            'bordercolor': EDGE, 'focuscolor': ACCENT,
                            'selectbackground': SIDEBAR_HOVER, 'selectforeground': NAVY}},
        'TFrame': {'configure': {'background': WHITE}},
        'Page.TFrame': {'configure': {'background': BACKGROUND}},
        'Card.TFrame': {'configure': {'background': WHITE}},
        'TLabel': {'configure': {'background': WHITE, 'foreground': INK}},
        'Page.TLabel': {'configure': {'background': BACKGROUND, 'foreground': INK}},
        'Headline.TLabel': {'configure': {'background': BACKGROUND, 'foreground': NAVY, 'font': ('Georgia', 25)}},
        'Title.TLabel': {'configure': {'background': BACKGROUND, 'foreground': NAVY, 'font': ('Georgia', 17)}},
        'FormTitle.TLabel': {'configure': {'foreground': NAVY, 'font': ('Georgia', 17)}},
        'DialogHeader.TFrame': {'configure': {'background': BACKGROUND}},
        'DialogLabel.TLabel': {'configure': {'background': BACKGROUND, 'foreground': MUTED}},
        'DialogTitle.TLabel': {'configure': {'background': BACKGROUND, 'foreground': NAVY,
                                              'font': ('Georgia', 17)}},
        'TButton': {
            'configure': dict(flat, font=(SEMIBOLD, 10), background='#f8ebe8', foreground=NAVY,
                              padding=(12, 7), borderwidth=1),
            'map': {'background': [('disabled', disabled_bg), ('pressed', '#efddd8'), ('active', '#ffece8')],
                    'foreground': [('disabled', disabled_text)],
                    'bordercolor': [('focus', ACCENT)]},
        },
        'Accent.TButton': {
            'configure': dict(primary, padding=(14, 7)),
            'map': {'background': [('disabled', disabled_bg), ('pressed', NAVY), ('active', ACCENT_HOVER)],
                    'foreground': [('disabled', disabled_text), ('!disabled', WHITE)],
                    'bordercolor': [('disabled', EDGE), ('focus', NAVY)]},
        },
        'Danger.TButton': {
            'configure': {'background': DANGER_TINT, 'foreground': DANGER, 'bordercolor': '#eacbd4'},
            'map': {'background': [('disabled', disabled_bg), ('active', '#f4d7e1')],
                    'foreground': [('disabled', disabled_text)]},
        },
        'TEntry': {
            'configure': {'padding': 6, 'fieldbackground': PANEL_TINT, 'foreground': INK, 'bordercolor': EDGE},
            'map': {'fieldbackground': [('disabled', disabled_bg), ('readonly', BACKGROUND), ('focus', WHITE)],
                    'foreground': [('disabled', disabled_text)], 'bordercolor': [('focus', ACCENT)]},
        },
        'TCombobox': {
            'configure': {'padding': 5, 'fieldbackground': PANEL_TINT, 'foreground': INK, 'background': BACKGROUND,
                          'arrowcolor': NAVY, 'bordercolor': EDGE},
            'map': {'fieldbackground': [('disabled', disabled_bg), ('readonly', PANEL_TINT), ('focus', WHITE)],
                    'foreground': [('disabled', disabled_text), ('readonly', INK)],
                    'background': [('active', SIDEBAR_HOVER)], 'bordercolor': [('focus', ACCENT)]},
        },
        'TCheckbutton': {'configure': {'indicatorbackground': WHITE, 'indicatorforeground': ACCENT,
                                       'indicatorcolor': WHITE, 'indicatorbordercolor': EDGE}},
        'TNotebook': {'configure': {'background': WHITE, 'bordercolor': EDGE, 'padding': 0}},
        'TNotebook.Tab': {'configure': {'font': (SEMIBOLD, 10), 'padding': (13, 8), 'background': BACKGROUND,
                                        'foreground': MUTED, 'bordercolor': EDGE},
                          'map': {'background': [('selected', SIDEBAR_HOVER), ('active', PANEL_TINT)],
                                  'foreground': [('selected', NAVY)]}},
        'TScrollbar': {'configure': {'background': '#efe1de', 'troughcolor': PANEL_TINT, 'bordercolor': PANEL_TINT,
                                      'lightcolor': '#efe1de', 'darkcolor': '#efe1de', 'arrowcolor': NAVY},
                         'map': {'background': [('active', '#e4cec8')]}},
        'TSeparator': {'configure': {'background': EDGE}},
        'TProgressbar': {'configure': {'background': ACCENT, 'troughcolor': BACKGROUND, 'bordercolor': EDGE}},
        'Treeview': {'configure': {'background': WHITE, 'fieldbackground': WHITE, 'foreground': INK,
                                    'rowheight': 34, 'borderwidth': 0, 'bordercolor': EDGE, 'font': (FONT, 10)},
                     'map': {'background': [('selected', SIDEBAR_HOVER)], 'foreground': [('selected', NAVY)]}},
        'Treeview.Heading': {'configure': dict(flat, background=BACKGROUND, foreground=NAVY,
                                                font=(SEMIBOLD, 10), padding=(10, 9)),
                             'map': {'background': [('active', SIDEBAR_HOVER)]}},
        'CalendarDay.TButton': {'configure': {'padding': (4, 4)},
                                'map': {'background': [('disabled', PANEL_TINT)],
                                        'foreground': [('disabled', disabled_text)]}},
    }
