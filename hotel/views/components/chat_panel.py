"""Reusable GrandStay chat UI for Customer / Receptionist / Admin.

The composer is packed at the bottom *before* the expanding transcript so the
Entry/Send controls never disappear in smaller Tkinter windows. Network calls
run on a worker thread and all Tk calls stay on the Tk event-loop thread.
"""
from __future__ import annotations

import queue
import logging
import re
import threading
from datetime import date, timedelta
import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox
from hotel.views import operations_theme as ops
from hotel.views.components.report_chart import ReportChart
from hotel.views.components.widget_helpers import center_dialog


NAVY = '#4e2221'
BACKGROUND = '#f4f7fb'
WHITE = '#ffffff'
ACCENT = '#ab2825'
MUTED = '#9a847e'


EXAMPLES = {
    'guest': ['Giá phòng Deluxe bao nhiêu?', 'Bạn có dịch vụ gì?',
              'Tìm phòng trống theo ngày'],
    'customer': ['Tìm phòng trống', 'Đặt phòng của tôi',
                 'Tìm phòng trống theo ngày'],
    'receptionist': ['Công việc hôm nay', 'Khách nhận phòng hôm nay', 'Thanh toán chờ đối soát'],
    'admin': ['Doanh thu 30 ngày gần đây', 'Tỷ lệ phòng đang có khách hôm nay',
              'Dịch vụ có giá trị phát sinh cao nhất'],
}


class ChatPanel(tk.Frame):
    def __init__(self, parent, controller, role='guest', login_callback=None, lookup_callback=None, **kwargs):
        self._staff = role in ('admin', 'receptionist')
        self._background = ops.BACKGROUND if self._staff else BACKGROUND
        self._navy = ops.NAVY if self._staff else NAVY
        self._accent = ops.ACCENT if self._staff else ACCENT
        self._muted = ops.MUTED if self._staff else MUTED
        self._success = ops.SUCCESS if self._staff else '#147b55'
        self._confirm_color = ops.ACCENT if self._staff else self._success
        super().__init__(parent, bg=self._background, **kwargs)
        self.controller, self.role = controller, role
        self.login_callback = login_callback
        self.lookup_callback = lookup_callback
        self.booking_code = None
        self.payment_pending = False
        self.payment_window = None
        self.session_id = None
        self.pending = None
        self._busy = False
        self._results = queue.Queue()
        self._build()
        self.after(120, self._poll)
        if self.role == 'customer' and getattr(self.controller, '_chat_booking_handoff', None):
            self.after(250, self._resume_after_login)

    def _build(self):
        background, navy, muted = self._background, self._navy, self._muted
        heading_bg = ops.PANEL_TINT if self._staff else navy
        heading_fg = navy if self._staff else WHITE
        soft_button = {'bg': '#f8ebe8', 'fg': navy, 'activebackground': ops.SIDEBAR_HOVER,
                       'relief': 'flat', 'bd': 0, 'padx': 8, 'pady': 4} if self._staff else (
                       {'bg': WHITE, 'fg': navy, 'relief': 'groove', 'bd': 1})
        captions = {
            'guest': 'Trợ lý tư vấn phòng và dịch vụ GrandStay',
            'customer': 'Tư vấn, tìm phòng, đặt phòng, tra cứu đơn của bạn',
            'receptionist': 'Trợ lý lễ tân • Hỗ trợ công việc hằng ngày',
            'admin': 'Trợ lý quản trị khách sạn',
        }
        header = tk.Frame(self, bg=heading_bg, padx=16, pady=12,
                          highlightbackground=ops.EDGE, highlightthickness=1 if self._staff else 0)
        header.pack(side='top', fill='x')
        tk.Label(header, text='✦ GrandStay Assistant', bg=heading_bg, fg=heading_fg,
                 font=(ops.SEMIBOLD, 15) if self._staff else ('Segoe UI', 15, 'bold')).pack(anchor='w')
        tk.Label(header, text=captions.get(self.role, captions['guest']), bg=heading_bg,
                 fg=muted if self._staff else '#e8dcd9', font=('Segoe UI', 10)).pack(anchor='w', pady=(3, 0))

        # Pack bottom controls BEFORE the expanding transcript to prevent them
        # being cropped by Tk's geometry manager in small container windows.
        bottom = tk.Frame(self, bg=WHITE, padx=12, pady=10)
        bottom.pack(side='bottom', fill='x')
        self.confirm_frame = tk.Frame(bottom, bg=WHITE)
        self.confirm_frame.pack(fill='x')
        prompt_bar = tk.Frame(bottom, bg=WHITE)
        prompt_bar.pack(fill='x')
        if self._staff:
            self.entry = ttk.Entry(prompt_bar, font=(ops.FONT, 11))
        else:
            self.entry = tk.Entry(prompt_bar, font=('Segoe UI', 11), bg=background,
                                  fg=navy, relief='solid', bd=1)
        self.entry.pack(side='left', fill='x', expand=True, ipady=8, padx=(0, 8))
        self.entry.bind('<Return>', self._return_key)
        self.send_button = tk.Button(prompt_bar, text='Gửi', command=self.send,
                                     bg=self._accent, fg=WHITE,
                                     activebackground=ops.ACCENT_HOVER if self._staff else '#9f2522',
                                     activeforeground=WHITE, bd=0, padx=22, pady=9,
                                     font=('Segoe UI', 10, 'bold'), cursor='hand2')
        self.send_button.pack(side='right')
        self.status_text = tk.StringVar(value='Sẵn sàng • Enter để gửi tin nhắn')
        tk.Label(bottom, textvariable=self.status_text,
                 bg=WHITE, fg=muted, font=('Segoe UI', 8),
                 anchor='w').pack(fill='x', pady=(8, 0))
        quick = tk.Frame(self, bg=background, padx=10, pady=7)
        quick.pack(side='top', fill='x')
        if self.role == 'admin':
            tk.Button(quick, text='Xuất báo cáo PDF', command=self.export_report,
                      cursor='hand2', **soft_button).pack(side='right', padx=(5, 0))
        tk.Button(quick, text='Lịch sử', command=self.show_history,
                  cursor='hand2', **soft_button).pack(side='right', padx=(5, 0))
        tk.Button(quick, text='Chat mới', command=self.new_chat,
                  cursor='hand2', **soft_button).pack(side='right')
        if self.role in ('admin','receptionist'):
            suggestions = tk.Frame(self, bg=background, padx=10, pady=3)
            suggestions.pack(side='top', fill='x')
        else:
            suggestions = quick
        tk.Label(suggestions, text='Gợi ý:', bg=background, fg=muted,
                 font=('Segoe UI', 9)).pack(side='left', padx=(0, 5))
        for text in EXAMPLES.get(self.role, [])[:(3 if self.role in ('admin','receptionist') else 2)]:
            shown = text if len(text) < 34 else text[:31] + '…'
            tk.Button(suggestions, text=shown, command=lambda value=text: self._preset(value),
                      cursor='hand2', font=('Segoe UI', 9), **soft_button).pack(side='left', padx=3)
        transcript = tk.Frame(self, bg=background)
        transcript.pack(side='top', fill='both', expand=True, padx=10, pady=7)
        scroll = ttk.Scrollbar(transcript, orient='vertical')
        scroll.pack(side='right', fill='y')
        self.output = tk.Text(transcript, wrap='word', bg=WHITE if self._staff else '#f8fafc', fg=navy,
                              font=('Segoe UI', 11), padx=15, pady=14,
                              relief='flat', bd=0, state='disabled', yscrollcommand=scroll.set)
        if self._staff:
            self.output.configure(highlightbackground=ops.EDGE, highlightthickness=1)
        self.output.pack(side='left', fill='both', expand=True)
        scroll.configure(command=self.output.yview)
        self.output.tag_configure('person', foreground=self._accent if self._staff else '#a82a27', spacing1=12,
                                  justify='right', rmargin=10, font=('Segoe UI', 10, 'bold'))
        self.output.tag_configure('bot', foreground=navy, spacing1=10, lmargin1=6,
                                  font=('Segoe UI', 10, 'bold'))
        self.output.tag_configure('body', foreground=ops.INK if self._staff else '#53302f', spacing1=3, spacing3=5,
                                  lmargin1=6, lmargin2=6, rmargin=32)
        self.output.tag_configure('person_body', foreground=navy, background=ops.GOLD_LIGHT if self._staff else '#faf2ef',
                                  justify='right', spacing1=5, spacing3=5,
                                  lmargin1=48, lmargin2=48, rmargin=10)
        self.output.tag_configure('strong', font=('Segoe UI', 11, 'bold'))
        self.output.tag_configure('booking_code', foreground=self._success, font=('Segoe UI', 12, 'bold'))
        greeting = ('Xin chào! Bạn muốn xem tình hình phòng, doanh thu hay hoạt động khách sạn hôm nay? Tôi có thể giúp bạn tổng hợp số liệu và vẽ biểu đồ.' if self.role == 'admin' else 'Xin chào! Mình là trợ lý GrandStay. Bạn có thể nói tự nhiên, ví dụ: tìm phòng cho 3 người, ngày mai ở 2 đêm. Mình sẽ kiểm tra phòng và giá thực tế của khách sạn.')
        if self.role == 'receptionist':
            greeting = 'Xin chào! Tôi có thể giúp bạn xem khách đến và đi, tìm phòng, lập đơn tại quầy hoặc kiểm tra yêu cầu đang chờ xử lý. Bạn cần hỗ trợ gì?'
        self._append('bot', greeting)

    def _preset(self, value):
        if self._busy:
            return
        self.entry.delete(0, 'end')
        self.entry.insert(0, value)
        self.entry.focus_set()

    def _append(self, sender, message, chart=None):
        if not self.winfo_exists():
            return
        self.output.configure(state='normal')
        self.output.insert('end', ('Bạn' if sender == 'person' else 'GrandStay') + '\n', sender)
        raw = str(message).strip()
        if sender == 'bot':
            if self.role in ('guest','customer','admin','receptionist'):
                raw = re.sub(r'(?i)\b(?:MySQL|SQLAlchemy|SQL|Gemini|API)\b', 'hệ thống', raw)
            raw = re.sub(r'(?m)^\s*\*\s+', '• ', raw)
            raw = re.sub(r'(?m)^#{1,6}\s+', '', raw)
            for i, part in enumerate(re.split(r'\*\*(.*?)\*\*', raw)):
                for chunk in re.split(r'(BK-[A-Z0-9]{5,20})', part):
                    if chunk:
                        tags = ('body','booking_code') if re.fullmatch(r'BK-[A-Z0-9]{5,20}', chunk) else (('body','strong') if i % 2 else ('body',))
                        self.output.insert('end', chunk, tags)
            self.output.insert('end', '\n', 'body')
            if chart and self.role in ('admin','receptionist'):
                width=max(370,min(650,self.output.winfo_width()-44))
                widget=ReportChart(self.output,chart,width=width)
                self.output.window_create('end',window=widget,padx=8,pady=7)
                self.output.insert('end','\n','body')
            self.output.insert('end', '\n', 'body')
        else:
            self.output.insert('end', raw + '\n', 'person_body')
            self.output.insert('end', '\n')
        self.output.configure(state='disabled')
        self.output.see('end')

    def _return_key(self, _event):
        self.send()
        return 'break'

    def _set_busy(self, busy):
        self._busy = busy
        self.send_button.configure(state='disabled' if busy else 'normal',
                                   text='Đang xử lý...' if busy else 'Gửi')
        self.entry.configure(state='disabled' if busy else 'normal')
        self.status_text.set('GrandStay đang xử lý yêu cầu…' if busy else 'Sẵn sàng • Enter để gửi tin nhắn')
        for child in self.confirm_frame.winfo_children():
            if isinstance(child, tk.Button):
                child.configure(state='disabled' if busy else 'normal')

    def _run(self, method, *args):
        def worker():
            try:
                result = method(*args)
                self._results.put((True, result))
            except (ValueError, PermissionError) as exc:
                self._results.put((False, str(exc)))
            except Exception:
                logging.getLogger(__name__).exception('GrandStay chat worker failed')
                self._results.put((False, 'Hệ thống chưa thể xử lý yêu cầu. Hãy kiểm tra kết nối hoặc thử lại.'))
        threading.Thread(target=worker, daemon=True).start()

    def send(self):
        if self._busy:
            return
        msg = self.entry.get().strip()
        if not msg:
            return
        self.entry.delete(0, 'end')
        self._append('person', msg)
        self._set_busy(True)
        self._run(self.controller.chat_send, msg, self.session_id)

    def _poll(self):
        if not self.winfo_exists():
            return
        try:
            while True:
                ok, result = self._results.get_nowait()
                self._set_busy(False)
                if ok:
                    if result is None:
                        continue
                    self.session_id = result.get('session_id', self.session_id)
                    self._append('bot', result.get('reply', ''), result.get('chart'))
                    self.pending = result.get('confirmation')
                    if 'booking_code' in result and result.get('booking_code'):
                        self.booking_code = result['booking_code']
                        self.payment_pending = bool(result.get('open_payment'))
                    if result.get('login_required') and self.role == 'guest':
                        self.pending = {'login_required': True, 'label': 'Đăng nhập / Đăng ký'}
                    self._show_confirmation()
                    if result.get('open_payment') and self.booking_code:
                        self._open_payment()
                else:
                    self._append('bot', result)
                self.entry.focus_set()
        except queue.Empty:
            pass
        self.after(120, self._poll)

    def _show_confirmation(self):
        for child in self.confirm_frame.winfo_children():
            child.destroy()
        if not self.pending:
            if self.booking_code:
                tk.Label(self.confirm_frame, text=('Mã yêu cầu: ' if self.payment_pending else 'Mã đặt phòng: ') + self.booking_code, bg=WHITE, fg=self._navy if self.payment_pending else self._success,
                         font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(2,5))
                tk.Button(self.confirm_frame, text='Sao chép mã', command=self._copy_booking_code,
                          bg=self._background, fg=self._navy, bd=0, padx=12, pady=6, cursor='hand2').pack(side='left', padx=(0,7))
                if self.payment_pending:
                    tk.Button(self.confirm_frame,text='Thanh toán →',command=self._open_payment,bg=self._confirm_color,fg=WHITE,bd=0,padx=10,pady=6).pack(side='left',padx=(0,7))
                if self.lookup_callback:
                    tk.Button(self.confirm_frame, text='Tra cứu đặt phòng →', command=self._lookup_booking,
                              bg=self._navy, fg=WHITE, bd=0, padx=12, pady=6, cursor='hand2').pack(side='left')
            return
        if self.pending.get('login_required'):
            tk.Label(self.confirm_frame, text='Cần đăng nhập/đăng ký trước khi đặt phòng:',
                     bg=WHITE, fg=self._navy, font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(3, 5))
            tk.Button(self.confirm_frame, text='Đăng nhập / Đăng ký',
                      command=self._go_login, bg=self._confirm_color, fg=WHITE, bd=0,
                      padx=12, pady=6, cursor='hand2').pack(side='left')
            return
        tk.Label(self.confirm_frame, text=('Phòng đã chọn • Kiểm tra thông tin trước khi lưu' if self.pending.get('booking') else 'Hệ thống chỉ thực hiện sau khi bạn xác nhận:'),
                 bg=WHITE, fg=self._navy, font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(3, 5))
        tk.Button(self.confirm_frame, text='✓ ' + self.pending.get('label','Xác nhận thao tác'),
                  command=self.confirm, bg=self._confirm_color, fg=WHITE, bd=0, padx=12, pady=6,
                  cursor='hand2').pack(side='left', padx=(0, 8))
        tk.Button(self.confirm_frame, text='Hủy yêu cầu', command=self.cancel,
                  bg=self._background if self._staff else '#f4f6f8', fg=self._navy, bd=0 if self._staff else 1, padx=12, pady=6,
                  cursor='hand2').pack(side='left')

    def _go_login(self):
        if self._busy or not self.login_callback:
            self._append('bot', 'Vui lòng chuyển đến trang Đăng nhập / Đăng ký.')
            return
        self.winfo_toplevel().destroy()
        self.login_callback()

    def _resume_after_login(self):
        if self._busy or not self.winfo_exists():
            return
        if getattr(self.controller, '_chat_booking_handoff', None):
            self._append('bot', 'Đã đăng nhập. Mình đang kiểm tra lại phòng bạn chọn…')
            self._set_busy(True)
            self._run(self.controller.chat_resume_booking)

    def _open_payment(self):
        from hotel.views.components.booking_payment import show_booking_payment
        if self.payment_window and self.payment_window.winfo_exists():
            self.payment_window.lift()
            return
        code, sid = self.booking_code, self.session_id
        def verified(item):
            if not self.winfo_exists() or self.session_id != sid or self.booking_code != code:
                return
            self.payment_pending = False
            try:
                reply = self.controller.chat_payment_verified(sid,code)
            except Exception:
                reply = f'Đặt phòng thành công! Thanh toán đã được xác minh.\nMã đặt phòng: {code}'
            self._append('bot',reply)
            self._show_confirmation()
        try:
            self.payment_window = show_booking_payment(self,self.controller,code,on_verified=verified)
        except Exception as exc:
            self._append('bot','Không mở được cửa sổ thanh toán. Dùng mã yêu cầu để tra cứu: '+str(exc))

    def _copy_booking_code(self):
        if self.booking_code:
            self.clipboard_clear()
            self.clipboard_append(self.booking_code)
            self.status_text.set('Đã sao chép mã đặt phòng')

    def _lookup_booking(self):
        if self.booking_code and self.lookup_callback:
            self.lookup_callback(self.booking_code)

    def _booking_form(self):
        """Modal preview: account identity and selected quote are read-only.

        Changes to dates/room are made in chat, which rechecks availability and
        pricing. Staff can enter guest contact details, customer can add notes
        and a promotion. No write occurs until the final Save action.
        """
        quote = self.pending['booking']
        account = self.controller.get_current_user()
        if self.role == 'customer' and not account.get('phone'):
            raise ValueError('Bạn cần cập nhật số điện thoại tại trang Tài khoản trước khi đặt phòng.')
        dlg = tk.Toplevel(self)
        dlg.title('GrandStay · Xác nhận đặt phòng')
        dlg.transient(self.winfo_toplevel())
        dlg.configure(bg=WHITE)
        dlg.resizable(False, False)
        head_bg = ops.BACKGROUND if self._staff else NAVY
        head_fg = self._navy if self._staff else WHITE
        head = tk.Frame(dlg, bg=head_bg, padx=20, pady=13)
        head.pack(fill='x')
        tk.Label(head, text='Xác nhận đặt phòng', font=('Segoe UI', 15, 'bold'),
                 fg=head_fg, bg=head_bg).pack(anchor='w')
        tk.Label(head, text='Kiểm tra thông tin trước khi gửi yêu cầu', font=('Segoe UI', 10),
                 fg=self._muted if self._staff else '#e8dcd9', bg=head_bg).pack(anchor='w', pady=(3, 0))
        panel = tk.Frame(dlg, bg=WHITE, padx=20, pady=14)
        panel.pack(fill='both', expand=True)
        panel.columnconfigure(1, weight=1)
        fields = {}
        customer = self.role == 'customer'
        rows = [('name','Họ và tên',account.get('name') if customer else quote.get('name'),customer),
                ('phone','Số điện thoại',account.get('phone') if customer else quote.get('phone'),customer),
                ('email','Email',account.get('email') if customer else quote.get('email'),customer),
                ('room','Phòng',f"{quote.get('room_number') or ''} · {quote.get('room_type') or ''}",True),
                ('guests','Số khách',quote.get('guests'),True),
                ('checkin','Ngày nhận',quote.get('checkin'),True),
                ('checkout','Ngày trả',quote.get('checkout'),True),
                ('promotion_code','Mã khuyến mãi','',False),
                ('notes','Ghi chú',quote.get('notes'),False)]
        for i,(key,label,value,readonly) in enumerate(rows):
            tk.Label(panel, text=label, bg=WHITE, fg=self._navy, font=('Segoe UI',10)).grid(row=i,column=0,sticky='w',padx=(0,18),pady=5)
            var = tk.StringVar(value=str(value or ''))
            fields[key] = var
            entry = ttk.Entry(panel,textvariable=var,width=34,state='readonly' if readonly else 'normal')
            entry.grid(row=i,column=1,sticky='ew',ipady=3,pady=5)
        try:
            total = f"{float(quote['total']):,.0f}".replace(',', '.') + ' đ'
        except (ValueError, TypeError, KeyError):
            total = 'Kiểm tra khi lưu'
        tk.Label(panel,text='Tiền phòng dự kiến',bg=WHITE,fg=self._muted,font=('Segoe UI',10)).grid(row=9,column=0,sticky='w',pady=(10,2))
        tk.Label(panel,text=total,bg=WHITE,fg=self._navy,font=('Segoe UI',14,'bold')).grid(row=9,column=1,sticky='e',pady=(10,2))
        tk.Label(panel,text='Chưa trừ mã ưu đãi hoặc chi phí phát sinh. Đổi ngày/phòng bằng chat để nhận báo giá mới.',
                 wraplength=370,justify='left',bg=WHITE,fg=self._muted,font=('Segoe UI',9)).grid(row=10,column=0,columnspan=2,sticky='w',pady=(5,12))
        bar = tk.Frame(panel,bg=WHITE)
        bar.grid(row=11,column=0,columnspan=2,sticky='e')
        result = None
        def submit():
            nonlocal result
            values = {key: var.get().strip() for key,var in fields.items()}
            if not customer and (len(values['name']) < 2 or not re.fullmatch(r'\+?\d[\d .-]{6,18}\d',values['phone'])):
                messagebox.showwarning('GrandStay','Nhập họ tên và số điện thoại hợp lệ.',parent=dlg)
                return
            result = values
            dlg.destroy()
        tk.Button(bar,text='Quay lại',command=dlg.destroy,bg=self._background,fg=self._navy,bd=0,padx=16,pady=9,cursor='hand2').pack(side='left',padx=8)
        tk.Button(bar,text='Xác nhận và đặt phòng',command=submit,bg=self._confirm_color,fg=WHITE,bd=0,padx=16,pady=9,cursor='hand2',font=('Segoe UI',10,'bold')).pack(side='left')
        dlg.bind('<Escape>',lambda _:dlg.destroy())
        dlg.update_idletasks()
        root = self.winfo_toplevel()
        x = max(0,min(root.winfo_rootx()+max(0,(root.winfo_width()-dlg.winfo_width())//2),dlg.winfo_screenwidth()-dlg.winfo_width()))
        y = max(0,min(root.winfo_rooty()+max(0,(root.winfo_height()-dlg.winfo_height())//2),dlg.winfo_screenheight()-dlg.winfo_height()-50))
        dlg.geometry(f'+{x}+{y}')
        dlg.grab_set()
        dlg.wait_window()
        return result

    def confirm(self):
        if self._busy or not self.pending:
            return
        if self.pending.get('login_required'):
            self._go_login()
            return
        token = self.pending['token']
        form = None
        if self.pending.get('booking'):
            try:
                form = self._booking_form()
            except Exception as exc:
                self._append('bot', str(exc))
                return
            if form is None:
                return
        self._set_busy(True)
        self._run(self.controller.chat_confirm, self.session_id, token, None, form)

    def cancel(self):
        if self._busy or not self.pending:
            return
        if self.pending.get('login_required'):
            self.pending = None
            self.controller._chat_booking_handoff = None
            self._show_confirmation()
            self._append('bot', 'Đã hủy yêu cầu. Chưa tạo đặt phòng.')
            return
        token = self.pending['token']
        self._set_busy(True)
        self.pending = None
        self._show_confirmation()
        self._run(self.controller.chat_cancel, self.session_id, token)

    def export_report(self):
        if self.role != 'admin' or self._busy:
            return
        from datetime import date, timedelta
        end = date.today()
        start = end - timedelta(days=29)
        from hotel.views.components.widget_helpers import form_dialog
        values = form_dialog(self, 'Chọn khoảng ngày báo cáo', [
            ('date_from', 'Ngày bắt đầu', start.isoformat()),
            ('date_to', 'Ngày kết thúc', end.isoformat()),
        ])
        if not values:
            return
        begin, until = values['date_from'], values['date_to']
        target = filedialog.asksaveasfilename(parent=self, title='Lưu báo cáo GrandStay',
                                             defaultextension='.pdf',
                                             filetypes=[('PDF','*.pdf')],
                                             initialfile='GrandStay_DoanhThu.pdf')
        if not target:
            return
        self._set_busy(True)
        self._run(self.controller.chat_export_revenue_pdf, begin, until, target)

    def show_history(self):
        if self._busy:
            return
        if self.role == 'guest':
            self._append('bot', 'Hãy đăng nhập để xem các cuộc trò chuyện trước đây.')
            return
        try:
            sessions = self.controller.chat_sessions()
        except Exception as exc:
            self._append('bot', 'Không tải được lịch sử: ' + str(exc))
            return
        if not sessions:
            self._append('bot', 'Chưa có lịch sử trò chuyện nào.')
            return
        popup = tk.Toplevel(self)
        popup.title('Lịch sử Chat – GrandStay')
        popup.geometry('370x390')
        popup.transient(self.winfo_toplevel())
        if self._staff:
            popup.configure(bg=ops.BACKGROUND)
            center_dialog(popup, 390, 390)
            ops.text(popup, 'Chọn một cuộc trò chuyện để mở lại', 11, ops.NAVY,
                     ops.BACKGROUND, 'bold').pack(pady=(13, 8))
            listbox = tk.Listbox(popup, font=(ops.FONT, 10), bg=WHITE, fg=self._navy,
                                 selectbackground=ops.SIDEBAR_HOVER, selectforeground=self._navy,
                                 relief='flat', highlightbackground=ops.EDGE, highlightthickness=1)
        else:
            tk.Label(popup, text='Chọn một cuộc trò chuyện để mở lại',
                     font=('Segoe UI', 11, 'bold')).pack(pady=(13, 8))
            listbox = tk.Listbox(popup, font=('Segoe UI', 10))
        listbox.pack(fill='both', expand=True, padx=12, pady=7)
        for item in sessions:
            listbox.insert('end', item['when'])

        def choose():
            sel = listbox.curselection()
            if not sel:
                return
            selected = sessions[sel[0]]['session_id']
            try:
                messages = self.controller.chat_history(selected)
            except Exception as exc:
                self._append('bot', 'Không mở được lịch sử: ' + str(exc))
                return
            self.session_id = selected
            self.booking_code = None
            self.pending = None
            self._show_confirmation()
            self.output.configure(state='normal')
            self.output.delete('1.0', 'end')
            self.output.configure(state='disabled')
            for msg in messages:
                self._append('person' if msg['sender'] == 'user' else 'bot', msg['content'], msg.get('chart'))
            popup.destroy()

        tk.Button(popup, text='Mở cuộc trò chuyện', command=choose,
                  bg=self._accent, fg=WHITE, padx=13, pady=7).pack(pady=(0, 10))

    def new_chat(self):
        if self._busy:
            return
        if hasattr(self.controller, '_chat_booking_handoff'):
            self.controller._chat_booking_handoff = None
        self.session_id = None
        self.pending = None
        self.booking_code = None
        self.payment_pending = False
        self._show_confirmation()
        self.output.configure(state='normal')
        self.output.delete('1.0', 'end')
        self.output.configure(state='disabled')
        self._append('bot', 'Đã mở cuộc trò chuyện mới. Bạn cần hỗ trợ gì?')
        self.entry.focus_set()
