"""GrandStay wheel routing, including small Windows Precision Touchpad deltas."""
import tkinter as tk
from tkinter import ttk
import weakref
import math

_TAG = 'GrandStayWheelV33'
_EVENTS = ('<MouseWheel>', '<Button-4>', '<Button-5>')


def fit_customer_page(view):
    """Let the window grow with its content, including asynchronously loaded cards."""
    canvas = view.canvas
    root = canvas._root()

    def sync():
        width = canvas.winfo_width()
        if width <= 1:
            return
        if (int(float(canvas.itemcget(view.window, 'width'))) != width or
                float(canvas.itemcget(view.window, 'height')) != 0):
            canvas.itemconfigure(view.window, width=width, height=0)
        # Requested height can change even when the frame is outside the visible
        # viewport, so Configure alone is not enough after switching pages.
        region = (0, 0, width, max(canvas.winfo_height(), view.content.winfo_reqheight()))
        if tuple(map(float, canvas.cget('scrollregion').split())) != region:
            canvas.configure(scrollregion=region)

    sync()
    if getattr(view, '_gs_fit_job', None) is not None:
        return

    def tick():
        view._gs_fit_job = None
        try:
            if not canvas.winfo_exists():
                return
            if canvas.winfo_ismapped():
                sync()
            view._gs_fit_job = root.after(100, tick)
        except tk.TclError:
            pass

    def cleanup(event):
        if event.widget is canvas:
            job = getattr(view, '_gs_fit_job', None)
            if job is not None:
                try:
                    root.after_cancel(job)
                except tk.TclError:
                    pass
                view._gs_fit_job = None

    canvas.bind('<Destroy>', cleanup, add='+')
    view._gs_fit_job = root.after(100, tick)


def _amount(event, system):
    if getattr(event, 'num', None) == 4:
        return -60.0
    if getattr(event, 'num', None) == 5:
        return 60.0
    try:
        delta = float(getattr(event, 'delta', 0))
    except (TypeError, ValueError):
        return 0.0
    return -delta * (1.0 if system == 'aqua' else 0.5)


def _target(root, widget, direction):
    """Find innermost scrollable page; allow outer page at inner scroll boundary."""
    targets = root._gs_scroll_targets
    while widget is not None:
        if isinstance(widget, (tk.Text, tk.Listbox, ttk.Treeview)):
            return None  # Keep native selection/scrolling behavior.
        # A scrollbar is a sibling of the canvas, rather than its child.
        candidate = widget
        if isinstance(widget, (ttk.Scrollbar, tk.Scrollbar)):
            parent = widget.master
            siblings = [c for c in parent.winfo_children() if c in targets]
            if len(siblings) == 1:
                candidate = siblings[0]
        if candidate in targets:
            try:
                first, last = candidate.yview()
                if (direction < 0 and first > 0.000001) or (direction > 0 and last < 0.999999):
                    return candidate
            except tk.TclError:
                pass
        widget = getattr(widget, 'master', None)
    return None


def _pointer_widget(root, event, system):
    # Windows may deliver the wheel event to the focused widget (e.g. header or
    # a date input) instead of the content currently beneath the touchpad pointer.
    widget = getattr(event, 'widget', None)
    if system == 'win32':
        try:
            x, y = root.winfo_pointerxy()
            hovered = root.winfo_containing(x, y)
            if hovered is not None:
                return hovered
        except (KeyError, tk.TclError):
            pass
    return widget if isinstance(widget, tk.Misc) else None


def _dispatch(root, event):
    system = root.tk.call('tk', 'windowingsystem')
    pixels = _amount(event, system)
    if not pixels:
        return None
    widget = _pointer_widget(root, event, system)
    target = _target(root, widget, pixels)
    if target is None:
        return None
    # One pixel increments + accumulate fractional high-resolution wheel deltas.
    rest = root._gs_scroll_targets[target]
    if rest * pixels < 0:
        rest = 0.0
    total = rest + pixels
    steps = math.trunc(total)
    root._gs_scroll_targets[target] = total - steps
    if steps:
        target.yview_scroll(steps, 'units')
    return 'break'


def _tag_widget(widget):
    if not isinstance(widget, tk.Misc):
        return
    try:
        tags = widget.bindtags()
        if _TAG not in tags:
            widget.bindtags((_TAG,) + tags)
    except tk.TclError:
        pass


def _tag_tree(widget):
    _tag_widget(widget)
    for child in widget.winfo_children():
        _tag_tree(child)


def attach(canvas):
    root = canvas._root()
    if not hasattr(root, '_gs_scroll_targets'):
        root._gs_scroll_targets = weakref.WeakKeyDictionary()
        # Run before ttk class bindings (which may consume wheel on Combobox).
        for sequence in _EVENTS:
            root.bind_class(_TAG, sequence, lambda event: _dispatch(root, event), add='+')
        # Map fires for widgets built later after switching screens / loading results.
        root.bind_all('<Map>', lambda event: _tag_widget(event.widget), add='+')
    _tag_tree(root)
    if canvas not in root._gs_scroll_targets:
        root._gs_scroll_targets[canvas] = 0.0
        def cleanup(event):
            if event.widget is canvas:
                root._gs_scroll_targets.pop(canvas, None)
        canvas.bind('<Destroy>', cleanup, add='+')
    canvas.configure(yscrollincrement=1)
    return canvas


def scroll_panel(parent, bg='#f4f7fb'):
    holder = tk.Frame(parent, bg=bg)
    holder.pack(fill='both', expand=True)
    canvas = tk.Canvas(holder, bg=bg, highlightthickness=0, bd=0, width=1, height=1)
    bar = ttk.Scrollbar(holder, orient='vertical', command=canvas.yview)
    bar.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    canvas.configure(yscrollcommand=bar.set)
    body = tk.Frame(canvas, bg=bg)
    win = canvas.create_window(0, 0, anchor='nw', window=body)
    body.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox(win)))
    canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win, width=e.width, height=0))
    attach(canvas)
    return body
