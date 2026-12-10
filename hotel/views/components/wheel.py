"""Pixel scrolling on Windows precision touchpads and standard wheels."""
import math
import tkinter as tk
from tkinter import ttk


def attach_wheel(canvas):
    root = canvas.winfo_toplevel()
    canvas.configure(yscrollincrement=1)
    remainder = 0.0
    def wheel(event):
        nonlocal remainder
        try: widget = root.winfo_containing(*root.winfo_pointerxy())
        except (tk.TclError, KeyError): widget = event.widget
        while widget is not None and widget is not canvas:
            if isinstance(widget, (tk.Text, tk.Listbox, ttk.Treeview, ttk.Combobox)): return
            if isinstance(widget, tk.Canvas): return
            widget = getattr(widget,'master',None)
        if widget is not canvas: return
        delta = -60 if getattr(event,'num',None)==4 else 60 if getattr(event,'num',None)==5 else -float(event.delta)/2
        if remainder*delta < 0: remainder=0.0
        total = remainder + delta
        steps = math.trunc(total); remainder=total-steps
        if steps: canvas.yview_scroll(steps,'units')
        return 'break'
    bindings = {s:root.bind(s,wheel,add='+') for s in ('<MouseWheel>','<Button-4>','<Button-5>')}
    def cleanup(event):
        if event.widget is canvas:
            for seq,key in bindings.items():
                try: root.unbind(seq,key)
                except tk.TclError: pass
    canvas.bind('<Destroy>',cleanup,add='+')
