from __future__ import annotations
import tkinter as tk
from datetime import date, timedelta
from hotel.models.common import hotel_today
from hotel.views.components.report_chart import ReportChart
from hotel.services.admin_reports import chart
from tkinter import ttk, filedialog
from hotel.views.components.widget_helpers import add_tree, date_entry, success
from hotel.views.operations_theme import (BACKGROUND, DANGER, EDGE, INK, MUTED, NAVY,
                                          PANEL_TINT, SUCCESS, WHITE, text)


class AdminReportsMixin:
    def _reports(self):
        filter_panel = tk.Frame(self.body, bg=WHITE, highlightbackground=EDGE, highlightthickness=1,
                                padx=12, pady=10)
        filter_panel.pack(fill='x')
        filters = ttk.Frame(filter_panel)
        filters.pack(fill='x')
        today = hotel_today()
        start = tk.StringVar(value=str(today.replace(day=1)))
        end = tk.StringVar(value=str(today))
        ttk.Label(filters, text='Từ ngày').pack(side='left', padx=(0, 7))
        date_entry(filters, start, 15).pack(side='left', padx=(0, 12))
        ttk.Label(filters, text='Đến ngày').pack(side='left', padx=(0, 7))
        date_entry(filters, end, 15).pack(side='left', padx=(0, 15))

        quick = ttk.Frame(filter_panel);quick.pack(fill='x',pady=(8,0))
        def set_period(days):
            end.set(today.isoformat())
            if days == 0:
                start.set(today.replace(day=1).isoformat())
            elif days == -1:
                start.set(today.replace(month=1, day=1).isoformat())
            else:
                start.set((today - timedelta(days=days-1)).isoformat())
            self._safe(load)
        for label,days in [('Hôm nay',1),('7 ngày',7),('30 ngày',30),('Tháng này',0),('Năm nay',-1),('12 tháng',365)]:
            ttk.Button(quick,text=label,command=lambda n=days:set_period(n)).pack(side='left',padx=(0,5))
        kpi_frame = tk.Frame(self.body, bg=BACKGROUND)
        kpi_frame.pack(fill='x', pady=(10, 8))
        ops_frame = tk.Frame(self.body, bg=WHITE, highlightbackground=EDGE, highlightthickness=1, padx=12, pady=8)
        ops_frame.pack(fill='x', pady=(0, 8))

        notebook = ttk.Notebook(self.body)
        notebook.pack(fill='both', expand=True, pady=(6, 0))

        tab_tx = ttk.Frame(notebook, padding=8)
        tab_rooms = ttk.Frame(notebook, padding=8)
        tab_services = ttk.Frame(notebook, padding=8)
        tab_methods = ttk.Frame(notebook, padding=8)

        tab_chart=ttk.Frame(notebook,padding=8)
        notebook.add(tab_chart,text='  Biểu đồ  ')
        notebook.add(tab_tx, text='  Tất cả giao dịch  ')
        notebook.add(tab_rooms, text='  Cơ cấu Loại phòng  ')
        notebook.add(tab_services, text='  Dịch vụ phổ biến  ')
        notebook.add(tab_methods, text='  Phương thức thanh toán  ')

        def load():
            d1,d2=date.fromisoformat(start.get()),date.fromisoformat(end.get())
            if d1>d2 or (d2-d1).days>732:raise ValueError('Chọn khoảng báo cáo hợp lệ, tối đa 733 ngày.')
            rep = self.c.comprehensive_financial_report(start.get(), end.get())
            self._draw_report_charts(tab_chart,rep,d1,d2)

            for child in kpi_frame.winfo_children():
                child.destroy()

            cards = [
                ('Thu thanh toán', rep['payments_total'], f"{rep['payments_count']} GD hóa đơn"),
                ('Tiền phòng thu trước', rep['deposits_total'], f"{rep['deposits_count']} GD thu trước"),
                ('Tiền đã hoàn lại', rep['refunds_total'], f"{rep['refunds_count']} GD hoàn"),
                ('THỰC THU THUẦN', rep['net_revenue'], 'Tổng thu trừ hoàn tiền'),
                ('Công nợ còn thiếu', rep['total_due'], f"{rep['invoices_count']} HĐ trong kỳ"),
            ]

            for idx, (label, val, note) in enumerate(cards):
                is_net = label == 'THỰC THU THUẦN'
                is_refund = label.startswith('Tiền đã hoàn')
                surface = PANEL_TINT if is_net else WHITE
                cell = tk.Frame(kpi_frame, bg=surface, highlightbackground=EDGE,
                                highlightthickness=1, padx=10, pady=9)
                cell.grid(row=0, column=idx, sticky='nsew', padx=4)
                text(cell, label, 9, MUTED, surface, 'bold', wraplength=132, justify='left').pack(anchor='w')
                color = SUCCESS if is_net else (DANGER if is_refund else NAVY)
                text(cell, str(val), 13 if is_net else 12, color, surface, 'bold', wraplength=125, justify='left').pack(anchor='w', pady=(4, 3))
                text(cell, note, 9, MUTED, surface, wraplength=132, justify='left').pack(anchor='w')
            for i in range(len(cards)):
                kpi_frame.grid_columnconfigure(i, weight=1, uniform='report_kpi')

            for child in ops_frame.winfo_children():
                child.destroy()
            ops = rep.get('operations', {})
            ops_items = [
                f"Đơn tạo mới: {ops.get('total_bookings', 0)}",
                f"Đơn hủy: {ops.get('cancelled_bookings', 0)} ({ops.get('cancellation_rate', 0.0)}%)",
                f"Check-in / Check-out: {ops.get('checkins_count', 0)} / {ops.get('checkouts_count', 0)}",
                f"Khách mới / Quay lại: {ops.get('new_customers', 0)} / {ops.get('returning_customers', 0)}",
            ]
            for idx, item_text in enumerate(ops_items):
                text(ops_frame, item_text, 9, NAVY, WHITE, 'bold', wraplength=170, justify='left').grid(
                    row=0, column=idx, sticky='w', padx=6)
                ops_frame.grid_columnconfigure(idx, weight=1)

            # Tab 1: Giao dịch
            for c in tab_tx.winfo_children():
                c.destroy()
            tx_cols = [('id', 'Mã GD', 80), ('type', 'Loại', 85), ('code', 'Mã đơn', 130),
                       ('customer', 'Khách hàng', 150), ('amount', 'Số tiền', 130),
                       ('method', 'Hình thức', 110), ('date', 'Thời gian', 135),
                       ('reference', 'Chi tiết / Ghi chú', 190)]
            add_tree(tab_tx, tx_cols, rep['transactions'])

            # Tab 2: Loại phòng
            for c in tab_rooms.winfo_children():
                c.destroy()
            room_cols = [('name', 'Loại phòng', 160), ('count', 'Số lượt thuê', 90),
                         ('room_amount', 'Doanh thu phòng', 150),
                         ('services_amount', 'Doanh thu dịch vụ', 150),
                         ('total', 'Tổng cộng', 160)]
            add_tree(tab_rooms, room_cols, rep['room_types'])

            # Tab 3: Dịch vụ phổ biến
            for c in tab_services.winfo_children():
                c.destroy()
            svc_cols = [('name', 'Tên dịch vụ', 240), ('quantity', 'Số lượng sử dụng', 140),
                        ('amount', 'Doanh thu dịch vụ', 180)]
            add_tree(tab_services, svc_cols, rep.get('top_services', []))

            # Tab 4: Phương thức
            for c in tab_methods.winfo_children():
                c.destroy()
            method_cols = [('name', 'Phương thức thanh toán', 180),
                           ('payment', 'Thu thanh toán', 140),
                           ('deposit', 'Thu tiền phòng', 140),
                           ('refund', 'Chi hoàn tiền', 140),
                           ('net', 'Thực thu thuần', 150)]
            add_tree(tab_methods, method_cols, rep['methods'])

        def export_comprehensive():
            path = filedialog.asksaveasfilename(
                parent=self, defaultextension='.pdf',
                initialfile=f"bao_cao_tai_chinh_{start.get()}_{end.get()}.pdf",
                filetypes=[('PDF', '*.pdf')])
            if path:
                self.c.export_comprehensive_financial_report(start.get(), end.get(), path)
                success(self, 'Đã xuất Báo cáo tài chính toàn diện PDF:\n' + path)

        def export_excel():
            path = filedialog.asksaveasfilename(parent=self, defaultextension='.xlsx',
                initialfile=f'bao_cao_{start.get()}_{end.get()}.xlsx', filetypes=[('Excel','*.xlsx')])
            if path:
                self.c.export_financial_excel(start.get(), end.get(), path)
                success(self, 'Đã xuất báo cáo Excel.')

        def export_basic():
            path = filedialog.asksaveasfilename(
                parent=self, defaultextension='.pdf',
                initialfile=f"bao_cao_doanh_thu_{start.get()}_{end.get()}.pdf",
                filetypes=[('PDF', '*.pdf')])
            if path:
                self.c.export_report(start.get(), end.get(), path)
                success(self, 'Đã xuất báo cáo doanh thu cơ bản:\n' + path)

        self._button(filters, 'Xem báo cáo', load, True)
        export=ttk.Menubutton(quick,text='Xuất báo cáo ▾');export.pack(side='right')
        menu=tk.Menu(export, tearoff=False, bg=WHITE, fg=INK,
                     activebackground=PANEL_TINT, activeforeground=NAVY)
        for label,callback in [('PDF tổng hợp',export_comprehensive),('PDF giao dịch',export_basic),('Excel',export_excel)]:
            menu.add_command(label=label,command=lambda cb=callback:self._safe(cb))
        export.configure(menu=menu)
        load()

    def _draw_report_charts(self,parent,rep,start,end):
        for child in parent.winfo_children():child.destroy()
        data=rep['chart_data'];period=f'{start:%d/%m/%Y} – {end:%d/%m/%Y}'
        options=['Dòng tiền trong kỳ','Xu hướng thực thu','Theo phương thức thanh toán']
        selected=tk.StringVar(value=options[0]);bar=ttk.Frame(parent);bar.pack(fill='x')
        ttk.Combobox(bar,textvariable=selected,values=options,state='readonly',width=32).pack(side='left')
        ttk.Label(bar,text=period).pack(side='right')
        holder=ttk.Frame(parent);holder.pack(fill='both',expand=True,pady=6)
        def draw(*_):
            for child in holder.winfo_children():child.destroy()
            if selected.get()==options[0]:
                d=chart('Dòng tiền trong kỳ',['Thanh toán','Thu trước','Hoàn ngoại lệ/lịch sử','Thực thu thuần'],[data['payments'],data['deposits'],-data['refunds'] if data['refunds'] else 0,data['net']],'đ',subtitle='Thu trừ hoàn tiền; không phải doanh thu kế toán')
            elif selected.get()==options[1]:
                labels,values=period_series(data['daily_net'],start,end)
                d=chart('Thực thu theo thời gian',labels,values,'đ','line',subtitle=period)
            else:
                d=chart('Thực thu theo phương thức',[v[0] for v in data['methods']],[v[1] for v in data['methods']],'đ',subtitle=period)
            ReportChart(holder,d).pack(fill='x')
            if not any(d['values']):ttk.Label(holder,text='Chưa có giá trị phát sinh trong kỳ đã chọn.').pack(anchor='w',pady=6)
        selected.trace_add('write',draw);draw()


def period_series(daily,start,end):
    """Day buckets for short ranges, seven-day buckets for longer ranges, month for >90 days."""
    count=(end-start).days+1; labels=[];values=[];day=start
    while day<=end:
        if count>90:
            next_month=(day.replace(day=28)+timedelta(days=4)).replace(day=1)
            last=min(end,next_month-timedelta(days=1))
        else:last=min(end,day+timedelta(days=6 if count>31 else 0))
        labels.append(day.strftime('%d/%m') if last==day else f'{day:%d/%m}–{last:%d/%m}')
        values.append(sum(daily.get((day+timedelta(days=i)).isoformat(),0) for i in range((last-day).days+1)))
        day=last+timedelta(days=1)
    return labels,values
