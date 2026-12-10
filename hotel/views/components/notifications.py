"""Role-scoped notice center and admin delivery monitor."""
import tkinter as tk
from tkinter import ttk, messagebox
from hotel.views import operations_theme
from hotel.views.components.widget_helpers import add_tree, center_dialog

LABELS={'pending':'Chờ gửi','sending':'Đang gửi','sent':'Đã gửi','failed':'Gửi thất bại','skipped':'Không còn hiệu lực'}

def open_center(parent, controller, *, mail_only=False):
    # Authorization remains in the controller, not this window.
    controller.notifications()
    if mail_only and (not controller.user or controller.user['role'] != 'admin'):
        raise PermissionError('Chỉ Admin được xem hàng đợi email.')
    dlg=tk.Toplevel(parent);dlg.title('Thông báo GrandStay');dlg.geometry('850x530');dlg.minsize(650,420);dlg.transient(parent.winfo_toplevel())
    if operations_theme.is_staff_theme(parent):
        dlg.configure(bg=operations_theme.BACKGROUND)
        center_dialog(dlg, 850, 530)
    tabs=ttk.Notebook(dlg);tabs.pack(fill='both',expand=True,padx=12,pady=12)
    notice=ttk.Frame(tabs,padding=12);tabs.add(notice,text='Thông báo')
    bar=ttk.Frame(notice);bar.pack(fill='x');unread=tk.BooleanVar(value=False)
    table=ttk.Frame(notice);table.pack(fill='both',expand=True)
    detail=tk.StringVar(value='Chọn một thông báo để xem chi tiết.')
    ttk.Label(notice,textvariable=detail,wraplength=620).pack(fill='x',pady=8)
    rows={};tree=None
    def load(auto=False):
        nonlocal tree,rows
        try:data=controller.notifications(unread.get())
        except Exception as exc:
            if not auto:messagebox.showerror('Thông báo',str(exc),parent=dlg);dlg.destroy()
            return
        if auto and list(rows.values())==data:return
        selection=tree.selection()[0] if tree is not None and tree.selection() else None
        for w in table.winfo_children():w.destroy()
        rows={str(r['id']):r for r in data}
        tree=add_tree(table,[('state','Trạng thái',100),('title','Thông báo',275),('code','Mã đơn',155),('date','Thời gian',155)], [dict(r,state='Đã đọc' if r['read'] else 'Mới') for r in data],height=10)
        def show(_=None):
            if tree.selection():detail.set(rows[tree.selection()[0]]['body'])
        tree.bind('<<TreeviewSelect>>',show)
        if selection and tree.exists(selection):tree.selection_set(selection);tree.see(selection);show()
        elif not data:detail.set('Không có thông báo phù hợp.')
        else:detail.set('Chọn một thông báo để xem chi tiết.')
    def mark():
        if tree is None or not tree.selection():return
        try:controller.mark_notification(tree.selection()[0]);load()
        except Exception as exc:messagebox.showerror('Thông báo',str(exc),parent=dlg)
    ttk.Checkbutton(bar,text='Chỉ thông báo chưa đọc',variable=unread,command=load).pack(side='left')
    ttk.Button(bar,text='Đánh dấu đã đọc',command=mark).pack(side='right',padx=5)
    ttk.Button(bar,text='Làm mới',command=load).pack(side='right')
    load()
    if controller.user and controller.user['role']=='admin':
        mail=ttk.Frame(tabs,padding=12);tabs.add(mail,text='Hàng đợi email')
        controls=ttk.Frame(mail);controls.pack(fill='x');holder=ttk.Frame(mail);holder.pack(fill='both',expand=True)
        summary=tk.StringVar();ttk.Label(mail,textvariable=summary,wraplength=650).pack(fill='x',pady=8)
        mt=None
        def refresh():
            nonlocal mt
            try:data=controller.email_queue()
            except Exception as exc:messagebox.showerror('Email',str(exc),parent=dlg);return
            for w in holder.winfo_children():w.destroy()
            mt=add_tree(holder,[('state','Trạng thái',110),('recipient','Người nhận',170),('subject','Tiêu đề',300),('attempts','Lần thử',70),('error','Lỗi',100)], [dict(r,state=LABELS.get(r['status'],r['status'])) for r in data],height=11)
            summary.set(f'{len(data)} email gần nhất · {sum(r["status"]=="failed" for r in data)} thất bại. Email lỗi được thử lại tự động tối đa 5 lần; có thể yêu cầu gửi lại sau khi sửa cấu hình.')
        def retry():
            if mt is None or not mt.selection():return
            try:controller.retry_email(mt.selection()[0]);refresh()
            except Exception as exc:messagebox.showerror('Email',str(exc),parent=dlg)
        ttk.Button(controls,text='Làm mới',command=refresh).pack(side='left')
        ttk.Button(controls,text='Gửi lại email lỗi',command=retry).pack(side='right')
        refresh()
        if mail_only:
            dlg.title('Hàng đợi email GrandStay')
            tabs.hide(notice)
            tabs.select(mail)
    # close on logout by making modal to prevent stale-account data on screen
    dlg.grab_set()
    def poll():
        if dlg.winfo_exists():
            load(auto=True)
            dlg._p1_notice_job=dlg.after(10000,poll)
    dlg._p1_notice_job=dlg.after(10000,poll)
    def cleanup(event):
        if event.widget is dlg and getattr(dlg,'_p1_notice_job',None):dlg.after_cancel(dlg._p1_notice_job)
    dlg.bind('<Destroy>',cleanup,add='+')
    return dlg
