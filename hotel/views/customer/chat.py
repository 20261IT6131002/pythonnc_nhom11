"""Customer-only presentation of the existing GrandStay ChatPanel.
No AI, booking, authorization or payment controller is replaced.
"""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal, InvalidOperation
from hotel.views.components.chat_panel import ChatPanel
from hotel.views.customer.theme import (BACKGROUND, SURFACE, DEEP, EDGE, FONT, GOLD,
    GOLD_LIGHT, INK, NAVY, MUTED, WHITE, TITLE_FONT, solid_button)


def label(parent, value, size=10, fg=INK, bg=WHITE, **kw):
    return tk.Label(parent, text=value, bg=bg, fg=fg, font=(FONT,size), **kw)


def button(parent, value, action, light=False):
    b = solid_button(parent,value,action,light=light)
    b.configure(padx=10,pady=6)
    return b


class AssistantPanel(ChatPanel):
    def __init__(self, parent, controller, role, view, window):
        self.view, self.window = view, window
        self._jobs = {}
        super().__init__(parent, controller, role=role,
                         login_callback=view.app.show_login,
                         lookup_callback=self._open_lookup)
        self._background, self._navy, self._accent = BACKGROUND, NAVY, GOLD
        self._confirm_color = DEEP

    def after(self, ms, func=None, *args):
        # Cancel inherited poll/resume callbacks when the account view is destroyed.
        if func is None:
            return super().after(ms)
        name = getattr(func,'__name__','')
        if name not in ('_poll','_resume_after_login'):
            return super().after(ms,func,*args)
        def run():
            self._jobs.pop(name,None)
            func(*args)
        job = super().after(ms,run)
        self._jobs[name] = job
        return job

    def destroy(self):
        for job in list(self._jobs.values()):
            try: self.after_cancel(job)
            except tk.TclError: pass
        self._jobs.clear()
        super().destroy()

    def _build(self):
        self.configure(bg=BACKGROUND)
        head = tk.Frame(self,bg=DEEP,padx=12,pady=11)
        head.pack(fill='x',side='top')
        label(head,'G',18,DEEP,WHITE,padx=9,pady=2).pack(side='left',padx=(0,9))
        titles=tk.Frame(head,bg=DEEP);titles.pack(side='left',fill='x',expand=True)
        label(titles,'GrandStay AI Assistant',12,WHITE,DEEP,anchor='w').pack(fill='x')
        self.head_status=tk.StringVar(value='Sẵn sàng hỗ trợ')
        tk.Label(titles,textvariable=self.head_status,bg=DEEP,fg=GOLD_LIGHT,font=(FONT,9),anchor='w').pack(fill='x')
        for caption,fn in [('−',self.view._hide_assistant),('↗',self.view._toggle_assistant_size),('+',self.new_chat)]:
            tk.Button(head,text=caption,command=fn,bg=DEEP,fg=WHITE,activebackground=NAVY,activeforeground=WHITE,bd=0,font=(FONT,13),padx=8,cursor='hand2').pack(side='right')
        bottom=tk.Frame(self,bg=WHITE,padx=10,pady=8);bottom.pack(side='bottom',fill='x')
        self.confirm_frame=tk.Frame(bottom,bg=WHITE);self.confirm_frame.pack(fill='x')
        prompt=tk.Frame(bottom,bg=WHITE);prompt.pack(fill='x',pady=(5,0))
        self.entry=tk.Entry(prompt,bg=SURFACE,fg=INK,insertbackground=DEEP,relief='flat',highlightbackground=EDGE,highlightcolor=GOLD,highlightthickness=1,font=(FONT,11))
        self.entry.pack(side='left',fill='x',expand=True,ipady=9,padx=(0,7));self.entry.bind('<Return>',self._return_key)
        self.send_button=button(prompt,'Gửi  →',self.send);self.send_button.pack(side='right')
        self.status_text=tk.StringVar(value='Nhập yêu cầu bằng tiếng Việt • Enter để gửi')
        tk.Label(bottom,textvariable=self.status_text,bg=WHITE,fg=MUTED,font=(FONT,9),anchor='w',wraplength=370,justify='left').pack(fill='x',pady=(6,0))
        quick=tk.Frame(self,bg=BACKGROUND,padx=8,pady=7);quick.pack(fill='x',side='top')
        examples=[('Tìm phòng','Tìm phòng cho 2 người tối mai, ở 3 đêm'),('Dịch vụ','Khách sạn có những dịch vụ nào?'),('Chính sách','Chính sách nhận và trả phòng như thế nào?')]
        if self.role=='customer': examples += [('Đơn của tôi','Kiểm tra đặt phòng của tôi'),('Hóa đơn','Xem hóa đơn của tôi')]
        for i,(caption,preset) in enumerate(examples):
            button(quick,caption,lambda p=preset:self._preset(p),True).grid(row=i//3,column=i%3,sticky='ew',padx=2,pady=2)
            quick.columnconfigure(i%3,weight=1)
        transcript=tk.Frame(self,bg=BACKGROUND);transcript.pack(fill='both',expand=True,padx=8,pady=(0,8))
        scroll=ttk.Scrollbar(transcript,orient='vertical');scroll.pack(side='right',fill='y')
        self.output=tk.Text(transcript,wrap='word',bg=SURFACE,fg=INK,font=(FONT,11),padx=12,pady=10,relief='flat',bd=0,state='disabled',yscrollcommand=scroll.set,width=1,height=1)
        self.output.pack(fill='both',expand=True);scroll.configure(command=self.output.yview)
        self.output.tag_configure('person',foreground=DEEP,spacing1=13,justify='right',rmargin=10,font=(FONT,10,'bold'))
        self.output.tag_configure('bot',foreground=DEEP,spacing1=10,lmargin1=6,font=(FONT,10,'bold'))
        self.output.tag_configure('body',foreground=INK,background=WHITE,spacing1=4,spacing3=6,lmargin1=8,lmargin2=8,rmargin=26)
        self.output.tag_configure('person_body',foreground=WHITE,background=DEEP,justify='right',spacing1=5,spacing3=5,lmargin1=42,lmargin2=42,rmargin=10)
        self.output.tag_configure('strong',font=(FONT,11,'bold'))
        self.output.tag_configure('booking_code',foreground='#147653',font=(FONT,12,'bold'))
        name=(self.controller.user or {}).get('name') if self.role=='customer' else None
        self._append('bot',f"Xin chào {name or 'quý khách'}! Tôi là GrandStay AI Assistant. Hãy nhập yêu cầu tìm phòng, dịch vụ hoặc tra cứu. Tôi sẽ sử dụng chức năng hiện có của khách sạn.")

    def _set_busy(self,busy):
        super()._set_busy(busy)
        self.head_status.set('Đang xử lý yêu cầu…' if busy else 'Sẵn sàng hỗ trợ')
        self.send_button.configure(text='Đang xử lý' if busy else 'Gửi  →')

    def _open_lookup(self,code):
        phone=(self.controller.get_current_user().get('phone') or '') if self.role=='customer' else ''
        self.view._hide_assistant()
        self.view.show_lookup(code,phone)

    def _can_switch(self):
        if self._busy:
            self.status_text.set('AI đang xử lý, chưa thể đổi hội thoại.')
            return False
        if self.pending or (self.payment_window and self.payment_window.winfo_exists()):
            self.status_text.set('Hoàn tất hoặc hủy xác nhận / đóng thanh toán trước khi đổi hội thoại.')
            return False
        return True

    def new_chat(self):
        if not self._can_switch(): return
        super().new_chat()
        self.view._refresh_chat_history()

    def show_history(self):
        self.view.ask(expanded=True)

    def load_session(self, sid):
        if not self._can_switch(): return
        try: messages=self.controller.chat_history(sid)
        except Exception as exc:
            self.status_text.set('Không mở được lịch sử: '+str(exc));return
        self.session_id=sid;self.pending=None;self.booking_code=None;self.payment_pending=False
        self._show_confirmation()
        self.output.configure(state='normal');self.output.delete('1.0','end');self.output.configure(state='disabled')
        for msg in messages:
            self._append('person' if msg['sender']=='user' else 'bot',msg['content'],msg.get('chart'))
        self.entry.focus_set()

    def _booking_form(self):
        # Same contract as ChatPanel.confirm: return form values, no write here.
        quote=self.pending['booking'];account=self.controller.get_current_user()
        if self.role!='customer': return super()._booking_form()
        if not account.get('phone'):
            raise ValueError('Bạn cần cập nhật số điện thoại tại trang Tài khoản trước khi đặt phòng.')
        dlg=tk.Toplevel(self);dlg.title('GrandStay · Xác nhận đặt phòng qua AI');dlg.transient(self.window);dlg.configure(bg=BACKGROUND)
        w=min(850,dlg.winfo_screenwidth()-48);h=min(530,dlg.winfo_screenheight()-90)
        dlg.geometry(f'{w}x{h}');dlg.minsize(min(650,w),min(400,h))
        top=tk.Frame(dlg,bg=DEEP,padx=18,pady=13);top.pack(fill='x')
        tk.Label(top,text='Đặt phòng qua AI',bg=DEEP,fg=WHITE,font=(TITLE_FONT,21)).pack(anchor='w')
        label(top,'Kiểm tra báo giá và thông tin tài khoản trước khi xác nhận.',10,GOLD_LIGHT,DEEP).pack(anchor='w')
        bar=tk.Frame(dlg,bg=WHITE,padx=15,pady=10);bar.pack(side='bottom',fill='x')
        body=tk.Frame(dlg,bg=BACKGROUND,padx=12,pady=12);body.pack(fill='both',expand=True)
        body.columnconfigure(0,weight=1,uniform='cols');body.columnconfigure(1,weight=1,uniform='cols')
        left=tk.Frame(body,bg=WHITE,padx=15,pady=12,highlightbackground=EDGE,highlightthickness=1);left.grid(row=0,column=0,sticky='nsew',padx=(0,6))
        right=tk.Frame(body,bg=WHITE,padx=15,pady=12,highlightbackground=EDGE,highlightthickness=1);right.grid(row=0,column=1,sticky='nsew',padx=(6,0))
        tk.Label(left,text='Tóm tắt phòng đã chọn',bg=WHITE,fg=NAVY,font=(TITLE_FONT,17)).pack(anchor='w')
        values={'room':f"{quote.get('room_number') or ''} · {quote.get('room_type') or ''}",'guests':quote.get('guests'),'checkin':quote.get('checkin'),'checkout':quote.get('checkout')}
        for key,caption in [('room','Phòng'),('guests','Số khách'),('checkin','Ngày nhận phòng'),('checkout','Ngày trả phòng')]:
            label(left,caption,9,MUTED).pack(anchor='w',pady=(9,1));label(left,str(values[key] or '—'),11,NAVY,wraplength=250,justify='left').pack(anchor='w')
        try: total=f"{Decimal(str(quote['total'])):,.0f}".replace(',','.')+' VND'
        except (InvalidOperation,KeyError,TypeError): total='Kiểm tra khi lưu'
        tk.Frame(left,bg=EDGE,height=1).pack(fill='x',pady=10)
        label(left,'Tiền phòng dự kiến',10,MUTED).pack(anchor='w');tk.Label(left,text=total,bg=WHITE,fg=DEEP,font=(TITLE_FONT,17)).pack(anchor='w')
        label(left,'Đổi ngày hoặc phòng qua hội thoại để kiểm tra lại giá. Chưa trừ ưu đãi.',9,MUTED,wraplength=250,justify='left').pack(anchor='w',pady=7)
        tk.Label(right,text='Thông tin khách hàng',bg=WHITE,fg=NAVY,font=(TITLE_FONT,17)).pack(anchor='w')
        fields={}
        for key,caption,val,readonly in [('name','Họ và tên',account.get('name'),True),('phone','Số điện thoại',account.get('phone'),True),('email','Email',account.get('email'),True),('promotion_code','Mã khuyến mãi','',False),('notes','Ghi chú',quote.get('notes'),False)]:
            label(right,caption,9,MUTED).pack(anchor='w',pady=(5,1));var=tk.StringVar(value=str(val or ''));fields[key]=var
            ttk.Entry(right,textvariable=var,width=1,state='readonly' if readonly else 'normal').pack(fill='x',ipady=3)
        result=None
        def submit():
            nonlocal result
            if not messagebox.askyesno('Điều kiện đặt phòng', 'Thanh toán đủ 100% tiền phòng qua ngân hàng VNPay. Khách chủ động hủy hoặc không đến không được hoàn tiền phòng. Bạn đồng ý?', parent=dlg): return
            result={**{k:str(v or '') for k,v in values.items()},**{k:v.get().strip() for k,v in fields.items()}};dlg.destroy()
        button(bar,'Quay lại hội thoại',dlg.destroy,True).pack(side='left');button(bar,'Xác nhận và đặt phòng',submit).pack(side='right')
        dlg.bind('<Escape>',lambda _:dlg.destroy());dlg.grab_set();dlg.wait_window();return result


class CustomerChatMixin:
    def ask(self, expanded=False):
        existing=getattr(self,'_assistant_window',None)
        if existing is not None and existing.winfo_exists():
            if expanded: self._set_assistant_size(True)
            existing.deiconify();existing.lift();self._assistant_panel.entry.focus_set();return
        chat=tk.Toplevel(self);self._assistant_window=chat;chat.title('GrandStay AI Assistant');chat.configure(bg=BACKGROUND);chat.transient(self.winfo_toplevel())
        chat.protocol('WM_DELETE_WINDOW',self._hide_assistant);chat.bind('<Escape>',lambda _:self._hide_assistant())
        wrap=tk.Frame(chat,bg=BACKGROUND,padx=8,pady=8);wrap.pack(fill='both',expand=True)
        self._assistant_sidebar=tk.Frame(wrap,bg=WHITE,width=245,padx=10,pady=10,highlightbackground=EDGE,highlightthickness=1)
        self._assistant_sidebar.pack_propagate(False)
        tk.Label(self._assistant_sidebar,text='Lịch sử trò chuyện',font=(TITLE_FONT,17),bg=WHITE,fg=NAVY).pack(anchor='w')
        button(self._assistant_sidebar,'+ Cuộc trò chuyện mới',lambda:self._assistant_panel.new_chat()).pack(fill='x',pady=8)
        self._chat_search=tk.StringVar(master=chat)
        ttk.Entry(self._assistant_sidebar,textvariable=self._chat_search).pack(fill='x',ipady=4)
        label(self._assistant_sidebar,'Tìm theo ngày / mã hội thoại',9,MUTED).pack(anchor='w',pady=3)
        listing=tk.Frame(self._assistant_sidebar,bg=WHITE);listing.pack(fill='both',expand=True,pady=5)
        self._chat_list=tk.Listbox(listing,bg=SURFACE,fg=INK,selectbackground=GOLD_LIGHT,selectforeground=DEEP,highlightthickness=1,highlightbackground=EDGE,relief='flat',font=(FONT,10),width=1,exportselection=False)
        sb=ttk.Scrollbar(listing,orient='vertical',command=self._chat_list.yview);sb.pack(side='right',fill='y');self._chat_list.configure(yscrollcommand=sb.set);self._chat_list.pack(fill='both',expand=True)
        self._chat_list.bind('<Double-Button-1>',lambda _:self._open_chat_history());button(self._assistant_sidebar,'Mở hội thoại',self._open_chat_history,True).pack(fill='x')
        button(self._assistant_sidebar,'Làm mới lịch sử',self._refresh_chat_history,True).pack(fill='x',pady=(5,0))
        self._chat_info=label(self._assistant_sidebar,'',9,MUTED,wraplength=200,justify='left');self._chat_info.pack(fill='x',pady=5)
        links=tk.Frame(self._assistant_sidebar,bg=WHITE);links.pack(fill='x',pady=(4,0))
        label(links,'Đặt phòng, dịch vụ & tra cứu',10,NAVY).pack(anchor='w',pady=(0,3))
        def navigate(action):
            self._hide_assistant();action()
        button(links,'Khám phá phòng',lambda:navigate(self.show_catalog),True).pack(fill='x',pady=2)
        button(links,'Khám phá dịch vụ',lambda:navigate(self.show_services),True).pack(fill='x',pady=2)
        if self.c.user and self.c.user.get('role')=='customer':
            button(links,'Hóa đơn của tôi',lambda:navigate(lambda:self.show_account('invoices')),True).pack(fill='x',pady=2)
        self._chat_search.trace_add('write',lambda *_:self._filter_chat_history())
        self._chat_rows=[];self._chat_filtered=[]
        role='customer' if self.c.user and self.c.user.get('role')=='customer' else 'guest'
        self._assistant_panel=AssistantPanel(wrap,self.c,role,self,chat)
        self._assistant_panel.pack(side='right',fill='both',expand=True)
        self._set_assistant_size(expanded)
        chat.lift();self._assistant_panel.entry.focus_set()

    def _set_assistant_size(self,expanded):
        chat=self._assistant_window;self._assistant_expanded=expanded
        sw,sh=chat.winfo_screenwidth(),chat.winfo_screenheight()
        root=self.winfo_toplevel();root.update_idletasks()
        if expanded:
            self._assistant_sidebar.pack(side='left',fill='y',padx=(0,8),before=self._assistant_panel)
            w,h=min(1050,sw-40),min(750,sh-90);self._refresh_chat_history()
        else:
            self._assistant_sidebar.pack_forget();w,h=min(510,sw-40),min(620,sh-90)
        chat.minsize(min(w,480 if not expanded else 780),min(h,440))
        x=max(0,min(root.winfo_rootx()+root.winfo_width()-w-14,sw-w-10));y=max(0,min(root.winfo_rooty()+root.winfo_height()-h-30,sh-h-50))
        chat.geometry(f'{w}x{h}+{x}+{y}')

    def _toggle_assistant_size(self):
        self._set_assistant_size(not self._assistant_expanded)

    def _hide_assistant(self):
        chat=getattr(self,'_assistant_window',None)
        if chat is not None and chat.winfo_exists(): chat.withdraw()

    def _destroy_assistant(self):
        chat=getattr(self,'_assistant_window',None)
        if chat is not None and chat.winfo_exists(): chat.destroy()
        self._assistant_window=None

    def _refresh_chat_history(self):
        panel=getattr(self,'_assistant_panel',None)
        if not panel or not panel.winfo_exists():return
        if panel.role=='guest':
            self._chat_rows=[];self._chat_info.configure(text='Đăng nhập để xem lịch sử đã lưu.');self._filter_chat_history();return
        try:
            self._chat_rows=list(self.c.chat_sessions());self._chat_info.configure(text=f'{len(self._chat_rows)} hội thoại gần nhất. Lịch sử được tải từ tài khoản hiện tại.')
        except Exception as exc:
            self._chat_rows=[];self._chat_info.configure(text='Không tải được lịch sử: '+str(exc))
        self._filter_chat_history()

    def _filter_chat_history(self):
        q=self._chat_search.get().strip().casefold();self._chat_filtered=[r for r in self._chat_rows if q in (str(r.get('when',''))+' '+str(r.get('session_id',''))).casefold()]
        self._chat_list.delete(0,'end')
        for row in self._chat_filtered:
            self._chat_list.insert('end',str(row.get('when') or row['session_id']))

    def _open_chat_history(self):
        selection=self._chat_list.curselection()
        if selection:self._assistant_panel.load_session(self._chat_filtered[selection[0]]['session_id'])
