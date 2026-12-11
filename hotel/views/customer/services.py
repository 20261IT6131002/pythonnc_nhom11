from __future__ import annotations
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta
import tkinter as tk
from hotel.views.components.presentation import display_datetime
from tkinter import ttk
from uuid import uuid4
from hotel.models.common import hotel_today, hotel_local_time, utc_now
from hotel.views.customer.theme import BACKGROUND, DEEP, EDGE, FONT, INK, MUTED, NAVY, WHITE, GOLD_LIGHT, text
from hotel.views.components.widget_helpers import error, date_entry
from hotel.views.components.service_media import service_picture, album
from hotel.views.customer.account_ui import frame, card, heading, line, action, call, workspace, finish, invoice

def note(p, value):
    label=text(p,str(value),10,MUTED,p.cget('bg'),wraplength=240,justify='left')
    label.pack(fill='x',anchor='w',pady=4)
    label.bind('<Configure>',lambda e:label.configure(wraplength=max(80,e.width-4)) if int(label.cget('wraplength'))!=max(80,e.width-4) else None)
    return label


def pair(p,key,value):
    if value is None:return
    row=frame(p,p.cget('bg'));row.pack(fill='x',pady=3)
    text(row,key,10,MUTED,row.cget('bg'),wraplength=105,justify='left').pack(side='left',anchor='nw')
    text(row,str(value),10,NAVY,row.cget('bg'),'bold',wraplength=135,justify='right').pack(side='right',anchor='ne')


STATUS = {'pending':'Chờ xác nhận','confirmed':'Chờ thanh toán','paid':'Đã thanh toán','in_progress':'Đang phục vụ','completed':'Đã hoàn thành','cancelled':'Đã hủy'}


def amount(service, quantity):
    return f"{Decimal(str(service['price'])) * quantity:,.0f} ₫"


def badge(p, state):
    bg, fg = {'pending':('#fff5dc','#805516'),'confirmed':(GOLD_LIGHT,DEEP),'completed':('#e2f4e9','#176542'),'cancelled':('#f3e9e9','#8d4242')}.get(state,(BACKGROUND,MUTED))
    return tk.Label(p,text=STATUS.get(state,state or 'Chưa rõ'),bg=bg,fg=fg,font=(FONT,9,'bold'),padx=8,pady=4)


def missing_photo(parent, height=155):
    # The original service schema has no image or album field. Never borrow room photos.
    f=frame(parent,'#f6efee',height=height);f.pack(fill='x');f.pack_propagate(False)
    text(f,'Chưa có ảnh dịch vụ',10,MUTED,'#f6efee').pack(expand=True)


def title(p, value, desc=''):
    heading(p,value,24).pack(fill='x');note(p,desc)


def layout(view):
    p=frame(view.content,BACKGROUND,padx=32,pady=22);p.pack(fill='x');return p


def two_columns(p):
    row=frame(p,BACKGROUND);row.pack(fill='x',pady=10);row.columnconfigure(0,weight=3,uniform='servicebody');row.columnconfigure(1,weight=2,uniform='servicebody')
    left=frame(row,BACKGROUND);left.grid(row=0,column=0,sticky='new',padx=(0,10));right=card(row);right.grid(row=0,column=1,sticky='new');return left,right


def service_card(view,parent,s,index):
    box=frame(parent,WHITE,highlightbackground=EDGE,highlightthickness=1);box.grid(row=index//3,column=index%3,sticky='nsew',padx=5,pady=6)
    service_picture(box,view.c,s,140).pack(fill='x');body=frame(box,WHITE,padx=12,pady=12);body.pack(fill='both',expand=True)
    text(body,s.get('category') or 'Dịch vụ',9,DEEP,WHITE,'bold',wraplength=190).pack(anchor='w')
    tk.Label(body,text=s['name'],font=('Georgia',15),fg=NAVY,bg=WHITE,wraplength=210,justify='left').pack(anchor='w',pady=5)
    desc=str(s.get('description') or 'Chưa cập nhật mô tả.');text(body,desc[:145]+('…' if len(desc)>145 else ''),10,MUTED,WHITE,wraplength=210,justify='left').pack(anchor='w')
    line(body);text(body,f"{s.get('price_label') or amount(s,1)} / {s.get('unit','')}",11,DEEP,WHITE,'bold',wraplength=210).pack(anchor='w')
    action(body,'Xem chi tiết →',lambda:view.show_service_detail(s['id'])).pack(fill='x',pady=(10,0))


def owned_orders(view):
    # service_orders() is staff-only. booking_service_details() checks ownership.
    rows=view.c.customer_history();result=[];failed=[]
    for booking in rows:
        try:
            ledger=view.c.booking_service_details(booking['id'])
            for item in ledger['rows']:
                result.append(dict(item,booking_id=booking['id'],code=booking['code'],room=ledger.get('room') or booking['room'],customer=ledger.get('customer') or booking.get('customer'),invoice_id=ledger.get('invoice_id')))
        except Exception:
            failed.append(booking['code'])
    result.sort(key=lambda r:str(r.get('created_at','')),reverse=True)
    return result,failed


def my_services(view,p):
    top=frame(p,BACKGROUND);top.pack(fill='x',pady=6);action(top,'+ Khám phá dịch vụ',view.show_services,False).pack(side='right')
    data=call(view,lambda:owned_orders(view));
    if data is None:return
    records,failed=data
    catalog = call(view,lambda:view.c.service_catalog(public=True)) or []
    media = {r['id']:r for r in catalog}
    if failed:note(p,'Không tải được một số đơn: '+', '.join(failed)+'. Danh sách có thể chưa đầy đủ.')
    filters=card(p);filters.pack(fill='x',pady=5);state=tk.StringVar(value='Tất cả');period=tk.StringVar(value='Tất cả thời gian');query=tk.StringVar()
    for i,(caption,var,options) in enumerate([('Trạng thái',state,['Tất cả',*STATUS.values()]),('Thời gian tạo',period,['Tất cả thời gian','30 ngày gần đây','90 ngày gần đây']),('Tìm dịch vụ / mã đơn',query,None)]):
        filters.columnconfigure(i,weight=1);cell=frame(filters);cell.grid(row=0,column=i,sticky='ew',padx=4);text(cell,caption,9,MUTED,WHITE).pack(anchor='w')
        widget=ttk.Combobox(cell,textvariable=var,values=options,state='readonly',width=12) if options else ttk.Entry(cell,textvariable=var,width=15);widget.pack(fill='x',pady=5)
    results=frame(p,BACKGROUND);results.pack(fill='x');page=0;size=5
    def draw(reset=True):
        nonlocal page
        if reset:page=0
        for child in results.winfo_children():child.destroy()
        visible=[]
        for r in records:
            if state.get()!='Tất cả' and STATUS.get(r['status'],r['status'])!=state.get():continue
            if query.get().strip().casefold() not in (str(r['service'])+' '+str(r['code'])+' '+str(r['room'])).casefold():continue
            if period.get()!='Tất cả thời gian':
                days=30 if period.get().startswith('30') else 90
                try:
                    if date.fromisoformat(str(r.get('created_at',''))[:10])<hotel_today()-timedelta(days=days):continue
                except ValueError:continue
            visible.append(r)
        if not visible:note(results,'Không có dịch vụ phù hợp.');return
        pages=(len(visible)+size-1)//size;page=min(page,pages-1)
        for r in visible[page*size:(page+1)*size]:
            box=card(results);box.pack(fill='x',pady=6);row=frame(box);row.pack(fill='x');img=frame(row,WHITE,width=125,height=115);img.pack(side='left',fill='y',padx=(0,12));img.pack_propagate(False);service_picture(img,view.c,media.get(r.get('service_id'),{}),115).pack(fill='x')
            info=frame(row);info.pack(side='left',fill='both',expand=True);badge(info,r['status']).pack(anchor='w');tk.Label(info,text=r['service'],font=('Georgia',15),fg=NAVY,bg=WHITE,wraplength=240,justify='left').pack(anchor='w');note(info,f"{r['source']} · {r['code']} · Phòng {r['room']}");note(info,f"{r['quantity']} · {display_datetime(r.get('scheduled_at') or r.get('created_at')) or 'Chưa có thời gian'}")
            end=frame(row);end.pack(side='right',anchor='ne');text(end,str(r['amount']),12,DEEP,WHITE,'bold').pack(anchor='e');action(end,'Xem chi tiết',lambda r=r:view.show_service_order(r['booking_id'],r['id'])).pack(anchor='e',pady=6)
        controls=frame(results,BACKGROUND);controls.pack(fill='x',pady=5)
        def move(n):
            nonlocal page
            page+=n;draw(False)
        action(controls,'Trước',lambda:move(-1)).pack(side='left');action(controls,'Sau',lambda:move(1)).pack(side='right');text(controls,f'Trang {page+1}/{pages} · {len(visible)} mục',10,MUTED,BACKGROUND).pack(expand=True)
        for w in controls.winfo_children():
            if isinstance(w,tk.Button) and ((w.cget('text')=='Trước' and page==0) or (w.cget('text')=='Sau' and page==pages-1)):w.configure(state='disabled')
        view._fit_page()
    for var in (state,period,query):var.trace_add('write',lambda *_:draw())
    draw()


class CustomerServicesMixin:
    def _service_screen(self, subpage):
        self._remember_page('services');self._clear();self._service_subpage=subpage
        return layout(self)

    def show_services(self):
        from hotel.views.customer.service_cart_ui import catalog
        return catalog(self)
        p=self._service_screen('catalog');title(p,'Dịch vụ khách sạn','Khám phá các dịch vụ đang hoạt động tại GrandStay.')
        if self.c.user and self.c.user.get('role')=='customer':action(p,'Dịch vụ của tôi',lambda:self.show_account('services')).pack(anchor='e')
        records=call(self,lambda:self.c.service_catalog(public=True))
        if records is not None:
            grid=frame(p,BACKGROUND);grid.pack(fill='x')
            for i in range(3):grid.columnconfigure(i,weight=1,uniform='services')
            for i,s in enumerate(records):service_card(self,grid,s,i)
            if not records:note(p,'Hiện chưa có dịch vụ đang hoạt động.')
        finish(self)

    def show_service_detail(self, service_id):
        records=call(self,lambda:self.c.service_catalog(public=True))
        if records is None:return
        s=next((r for r in records if r['id']==service_id),None)
        if s is None:error(self,ValueError('Dịch vụ không còn hoạt động.'));return self.show_services()
        self._service_id=service_id;p=self._service_screen('detail');action(p,'‹ Quay lại danh mục dịch vụ',self.show_services).pack(anchor='w');title(p,s['name'],s.get('category') or 'Dịch vụ khách sạn')
        left,right=two_columns(p);photo=card(left);photo.pack(fill='x');album(photo,self.c,s,height=245)
        body=card(left);body.pack(fill='x',pady=10);heading(body,'Thông tin dịch vụ',17).pack(anchor='w');note(body,s.get('description') or 'Chưa cập nhật mô tả.');line(body)
        for key,label in [('content','Nội dung dịch vụ'),('location','Địa điểm phục vụ'),('hours','Giờ phục vụ'),('conditions','Điều kiện sử dụng')]:
            if s.get(key):
                heading(body,label,14).pack(anchor='w',pady=(8,0));note(body,s[key])
        pair(body,'Đơn vị',s.get('unit'));pair(body,'Cần đặt lịch','Có' if s.get('requires_schedule') else 'Không')
        if s.get('requires_schedule'):pair(body,'Thời lượng',f"{s['duration_minutes']} phút");pair(body,'Sức chứa mỗi khung',s.get('slot_capacity'))
        note(body,'Dịch vụ chỉ được đăng ký trong kỳ lưu trú đang diễn ra. Lễ tân xác nhận khả dụng và xử lý yêu cầu.')
        heading(right,'Đơn giá niêm yết',15).pack(anchor='w');text(right,f"{s.get('price_label') or amount(s,1)} / {s.get('unit','')}",19,DEEP,WHITE,'bold',wraplength=270).pack(anchor='w',pady=8);line(right)
        qty=tk.IntVar(value=1);row=frame(right);row.pack(fill='x');text(row,'Số lượng',10,INK,WHITE).pack(side='left');tk.Spinbox(row,from_=1,to=1000,textvariable=qty,width=5,state='readonly',font=(FONT,11)).pack(side='right')
        total=tk.StringVar(value=amount(s,1));tk.Label(right,textvariable=total,font=(FONT,17,'bold'),fg=DEEP,bg=BACKGROUND,pady=10).pack(fill='x',pady=8);text(right,'Tổng chi phí dự kiến',10,MUTED,WHITE).pack(anchor='w')
        qty.trace_add('write',lambda *_:total.set(amount(s,qty.get())))
        note(right,'Lễ tân xác nhận khả dụng, sau đó bạn thanh toán đủ 100% qua VNPay trước khi sử dụng.');action(right,'+ Thêm vào giỏ',lambda:self.show_service_registration(service_id,qty.get()),False).pack(fill='x',pady=10)
        heading(p,'Dịch vụ liên quan',19).pack(anchor='w',pady=(12,4));related=frame(p,BACKGROUND);related.pack(fill='x')
        for i in range(3):related.columnconfigure(i,weight=1,uniform='related')
        for i,r in enumerate([r for r in records if r['id']!=service_id][:3]):service_card(self,related,r,i)
        finish(self)

    def show_service_registration(self, service_id, quantity=1):
        from hotel.views.customer.service_cart_ui import add_item
        return add_item(self, service_id, quantity)
        user=self.c.user or {}
        if user.get('role')!='customer':self.app.show_login();return
        records=call(self,lambda:self.c.service_catalog(public=True));history=call(self,self.c.customer_history)
        if records is None or history is None:return
        s=next((r for r in records if r['id']==service_id),None)
        if s is None:return self.show_services()
        self._service_id=service_id;self._service_qty=quantity;p=self._service_screen('registration');action(p,'‹ Quay lại chi tiết dịch vụ',lambda:self.show_service_detail(service_id)).pack(anchor='w');title(p,'Đăng ký dịch vụ lưu trú','Gửi yêu cầu trực tuyến; thanh toán sau khi lễ tân xác nhận.')
        stays=[r for r in history if r['status']=='checked_in'];left,right=two_columns(p)
        if not stays:note(left,'Bạn chưa có lượt lưu trú đang diễn ra. Chỉ có thể đăng ký sau khi nhận phòng.');action(left,'Đặt phòng của tôi',self.show_lookup).pack(anchor='w');finish(self);return
        choices={f"{r['code']} · Phòng {room.strip()}":(r,room.strip()) for r in stays for room in str(r['room']).split(',') if room.strip()}
        if not choices:note(left,'Chưa xác định được phòng đang lưu trú. Vui lòng liên hệ lễ tân.');finish(self);return
        info=card(left);info.pack(fill='x');heading(info,'Thông tin lưu trú & khách hàng',16).pack(anchor='w');line(info)
        selected=tk.StringVar(value=next(iter(choices)));ttk.Combobox(info,textvariable=selected,values=list(choices),state='readonly',width=20).pack(fill='x',pady=5)
        for k,v in [('Họ và tên',user.get('name')),('Email',user.get('email')),('Số điện thoại',user.get('phone'))]:pair(info,k,v or 'Chưa cập nhật')
        form=card(left);form.pack(fill='x',pady=10);heading(form,'Thời gian & số lượng sử dụng',16).pack(anchor='w');line(form)
        day=tk.StringVar(value=str(hotel_today()));hour=tk.StringVar(value='');qty=tk.StringVar(value=str(quantity))
        if s.get('requires_schedule'):
            text(form,'Ngày sử dụng',10,INK,WHITE).pack(anchor='w');date_entry(form,day,min_date=hotel_today).pack(fill='x',pady=5)
            text(form,'Giờ mong muốn (HH:MM)',10,INK,WHITE).pack(anchor='w');ttk.Entry(form,textvariable=hour).pack(fill='x',pady=5);note(form,'Lễ tân sẽ kiểm tra và xác nhận giờ mong muốn.')
        text(form,'Số lượng dịch vụ',10,INK,WHITE).pack(anchor='w');tk.Spinbox(form,from_=1,to=1000,textvariable=qty,width=8,state='readonly').pack(anchor='w',pady=5)
        text(form,'Yêu cầu đặc biệt / ghi chú',10,INK,WHITE).pack(anchor='w',pady=5);memo=tk.Text(form,height=4,width=1,wrap='word',font=(FONT,10),bg='#fcf9f7',relief='solid',bd=1);memo.pack(fill='x')
        note(left,'Chưa thu tiền tại bước này.')
        heading(right,'Tóm tắt đăng ký',16).pack(anchor='w');line(right);tk.Label(right,text=s['name'],font=('Georgia',15),fg=NAVY,bg=WHITE,wraplength=220,justify='left').pack(anchor='w');summary=frame(right);summary.pack(fill='x');total=tk.StringVar()
        def update(*_):
            for w in summary.winfo_children():w.destroy()
            pair(summary,'Phòng sử dụng',selected.get());pair(summary,'Đơn giá',s.get('price_label') or amount(s,1));pair(summary,'Số lượng',qty.get());pair(summary,'Ngày / giờ',day.get()+' '+hour.get() if s.get('requires_schedule') else 'Lễ tân xác nhận')
            try:total.set(amount(s,int(qty.get())))
            except (ValueError,InvalidOperation):total.set('—')
        for var in (selected,day,hour,qty):var.trace_add('write',update)
        update();line(right);tk.Label(right,textvariable=total,bg=BACKGROUND,fg=DEEP,font=(FONT,17,'bold'),pady=10).pack(fill='x');text(right,'Tổng chi phí dự kiến',10,MUTED,WHITE).pack(anchor='w')
        token=uuid4().hex
        def confirm():
            try:
                n=int(qty.get());booking,room=choices[selected.get()];notes=memo.get('1.0','end-1c').strip()
                if not 1<=n<=1000 or len(notes)>500:raise ValueError('Số lượng từ 1–1000; ghi chú tối đa 500 ký tự.')
                current=next((r for r in self.c.customer_history() if r['id']==booking['id']),None)
                if not current or current['status']!='checked_in' or room not in [x.strip() for x in str(current['room']).split(',')]:raise ValueError('Lượt lưu trú hoặc phòng đã thay đổi. Vui lòng kiểm tra lại.')
                fresh=next((r for r in self.c.service_catalog(public=True) if r['id']==service_id),None)
                if not fresh or any(fresh.get(k)!=s.get(k) for k in ('price','requires_schedule','duration_minutes','name','unit')):raise ValueError('Thông tin dịch vụ đã thay đổi. Vui lòng mở lại chi tiết.')
                when='Lễ tân xác nhận'
                if s.get('requires_schedule'):
                    dt=datetime.fromisoformat(day.get()+'T'+hour.get().strip());now=hotel_local_time(utc_now()).replace(tzinfo=None)
                    if dt<=now or dt.date()<date.fromisoformat(current['checkin']) or dt.date()>date.fromisoformat(current['checkout']):raise ValueError('Giờ hẹn phải ở tương lai và trong kỳ lưu trú.')
                    when=dt.strftime('%Y-%m-%d %H:%M')
                draft=dict(service=s['name'],booking=current['code'],room=room,quantity=n,unit=s.get('unit',''),when=when,total=amount(s,n),notes=notes)
                oid=self.c.request_service(booking['id'],service_id,n,room_number=room,
                    scheduled_at=when if s.get('requires_schedule') else '',notes=notes,
                    request_token=token,expected_price=s['price'])
                self._show_service_submitted(draft,booking['id'],oid)
            except Exception as exc:error(self,exc)
        action(right,'Gửi yêu cầu dịch vụ',confirm,False).pack(fill='x',pady=9);action(right,'Quay lại',lambda:self.show_service_detail(service_id)).pack(fill='x');finish(self)

    def _show_service_submitted(self,draft,booking_id,order_id):
        p=self._service_screen('draft');box=card(p);box.pack(fill='x',padx=65,pady=25)
        heading(box,'Đã gửi yêu cầu dịch vụ',23).pack(anchor='center');badge(box,'pending').pack(anchor='center',pady=8)
        note(box,'Lễ tân sẽ xác nhận khả dụng. Sau khi được duyệt, hãy vào Dịch vụ của tôi để thanh toán.');line(box)
        pair(box,'Mã yêu cầu',f'DV-{order_id}')
        for key,label in [('service','Tên dịch vụ'),('booking','Mã đặt phòng'),('room','Phòng sử dụng'),('quantity','Số lượng'),('when','Thời gian mong muốn'),('total','Tổng chi phí dự kiến'),('notes','Ghi chú')]:pair(box,label,draft.get(key) or '—')
        action(box,'Xem yêu cầu',lambda:self.show_service_order(booking_id,f'order-{order_id}'),False).pack(fill='x',pady=6)
        action(box,'Dịch vụ của tôi',lambda:self.show_account('services')).pack(fill='x',pady=5);finish(self)

    def show_service_order(self, booking_id, row_id):
        data=call(self,lambda:self.c.booking_service_details(booking_id));
        if data is None:return
        r=next((r for r in data['rows'] if r['id']==row_id),None)
        if r is None:error(self,ValueError('Không tìm thấy dịch vụ trong đơn của bạn.'));return self.show_account('services')
        p=workspace(self,'services',r['service'],'Chi tiết yêu cầu dịch vụ',subpage='service_order')
        if p is None:return
        action(p,'‹ Quay lại dịch vụ của tôi',lambda:self.show_account('services')).pack(anchor='w');top=card(p);top.pack(fill='x',pady=8);badge(top,r['status']).pack(side='left');text(top,str(r['amount']),17,DEEP,WHITE,'bold').pack(side='right')
        stages=card(p);stages.pack(fill='x',pady=6);heading(stages,'Tiến trình xử lý',15).pack(anchor='w')
        if str(r['id']).startswith('usage-'):
            badge(stages,r['status']).pack(anchor='w',pady=5);note(stages,'Phát sinh trực tiếp; không có lịch sử yêu cầu.')
        elif r['status']=='cancelled':badge(stages,'cancelled').pack(anchor='w',pady=5)
        else:
            steps=['pending','confirmed','paid','in_progress','completed'];at=steps.index(r['status']) if r['status'] in steps else -1;row=frame(stages);row.pack(fill='x')
            for i,key in enumerate(steps):text(row,('✓ ' if i<=at else str(i+1)+'. ')+STATUS[key],10,DEEP if i<=at else MUTED,WHITE,'bold' if i==at else 'normal').pack(side='left',expand=True,pady=8)
        left,right=two_columns(p);info=card(left);info.pack(fill='x');heading(info,'Thông tin chi tiết dịch vụ',15).pack(anchor='w');line(info)
        media=next((s for s in (call(self,lambda:self.c.service_catalog(public=True)) or []) if s['id']==r.get('service_id')),None)
        if media: service_picture(info,self.c,media,130).pack(fill='x')
        for label,value in [('Nguồn',r['source']),('Mã đặt phòng',data['code']),('Phòng thuộc đơn',data['room']),('Người đặt',data.get('customer')),('Ngày tạo',r.get('created_at')),('Giờ hẹn',r.get('scheduled_at') or 'Không có lịch hẹn'),('Ghi chú',r.get('notes') or '—')]:pair(info,label,value)
        heading(right,'Chi phí & hóa đơn',15).pack(anchor='w');line(right);pair(right,'Đơn giá',r['unit_price']);pair(right,'Số lượng',r['quantity']);pair(right,'Chi phí theo bản ghi',r['amount'])
        note(right,'Dịch vụ đã hoàn thành; xem hóa đơn tổng hợp khi được phát hành.' if r['status']=='completed' else 'Thanh toán đủ trước khi sử dụng dịch vụ.')
        if r.get('payment_deadline') and r['status']=='confirmed':note(right,'Hạn thanh toán: '+display_datetime(r['payment_deadline']))
        if r['status']=='confirmed' and str(r['id']).startswith('order-'):
            oid=int(str(r['id']).split('-')[1])
            from hotel.views.components.service_payment import show_service_payment
            action(right,'Thanh toán 100% qua VNPay',lambda:show_service_payment(self,self.c,oid,lambda:self.show_service_order(booking_id,row_id)),False).pack(fill='x',pady=6)
        action(right,'Làm mới trạng thái',lambda:self.show_service_order(booking_id,row_id)).pack(fill='x',pady=5)
        if data.get('invoice_id') is not None and r['status']=='completed':action(right,'Tải hóa đơn PDF',lambda:invoice(self,data['code'],data['invoice_id'])).pack(fill='x',pady=5)
        action(right,'Xem chi phí của đơn',lambda:self.show_lookup(data['code'])).pack(fill='x',pady=5)
        history=card(p);history.pack(fill='x',pady=8);heading(history,'Thông tin xử lý',15).pack(anchor='w');pair(history,'Ngày tạo',r.get('created_at'));pair(history,'Trạng thái hiện tại',STATUS.get(r['status'],r['status']));note(history,'Theo dõi trạng thái ở đây. Liên hệ lễ tân nếu cần thay đổi hoặc hủy dịch vụ.');finish(self)
