"""Customer invoices and recorded transactions. No payment or invoice creation here."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import tkinter as tk
from tkinter import ttk, messagebox
from hotel.models.common import hotel_today
from hotel.views.components.presentation import display_datetime, page_slice, matches
from hotel.views.customer import account_ui as a
from hotel.views.customer.theme import BACKGROUND, DEEP, EDGE, FONT, INK, MUTED, NAVY, WHITE, GOLD_LIGHT, text

GREEN = '#147653'
AMBER = '#946200'
TYPES = {'service':'Thanh toán dịch vụ','deposit':'Thu tiền phòng trước','payment':'Thanh toán hóa đơn','refund':'Hoàn tiền','request':'Yêu cầu thanh toán đặt phòng'}
METHODS = {'cash':'Tiền mặt','bank_transfer':'Chuyển khoản','card_manual':'Thẻ','vnpay':'VNPay'}
STATES = {'paid':'Đã thu','applied':'Đã khấu trừ','refunded':'Đã hoàn','forfeited':'Đã xử lý theo chính sách','recorded':'Đã ghi nhận','completed':'Đã hoàn thành','pending':'Chờ xử lý','awaiting':'Chờ thanh toán','submitted':'Chờ xác minh','verified':'Đã xác minh','rejected':'Chưa xác minh','expired':'Hết hạn','cancelled':'Đã hủy','late_received':'Nhận tiền quá hạn','late_refunded':'Đã hoàn giao dịch quá hạn'}
FEES = {'early_checkin_fee':'Phụ phí nhận phòng sớm','late_checkout_fee':'Phụ phí trả phòng muộn'}


def money(v):
    try:return Decimal(str(v).replace('₫','').replace('VND','').replace(',','').strip())
    except (InvalidOperation,ValueError):return None


def amount(v):return f'{v:,.0f} ₫' if v is not None else '—'
def sum_field(rows,k):
    vals=[money(r.get(k)) for r in rows]
    return amount(sum(vals,Decimal('0'))) if all(v is not None for v in vals) else '—'


def inv_state(r):
    if r.get('is_paid') is True or money(r.get('due'))==0:return 'Đã thanh toán'
    p=money(r.get('paid'))
    return 'Thanh toán một phần' if p is not None and p>0 else 'Chưa thanh toán' if p==0 else 'Chưa rõ trạng thái'


def pill(p,s,good=False):
    return tk.Label(p,text=s,font=(FONT,9,'bold'),bg='#e1f2e9' if good else GOLD_LIGHT,fg=GREEN if good else DEEP,padx=7,pady=3)


def metrics(p,values):
    row=a.frame(p,BACKGROUND);row.pack(fill='x',pady=8)
    for i,(k,v,color) in enumerate(values):
        row.columnconfigure(i,weight=1,uniform='invoice_metric');c=a.card(row);c.grid(row=0,column=i,sticky='nsew',padx=3)
        text(c,k,9,MUTED,WHITE,wraplength=140,justify='left').pack(anchor='w')
        text(c,v,15,color,WHITE,'bold',wraplength=155).pack(anchor='w',pady=(6,0))


def controls(p,specs):
    box=a.card(p);box.pack(fill='x',pady=7);values={}
    for i,(key,label,opts,initial) in enumerate(specs):
        box.columnconfigure(i,weight=2 if opts is None else 1)
        cell=a.frame(box);cell.grid(row=0,column=i,sticky='ew',padx=4)
        text(cell,label,9,MUTED,WHITE).pack(anchor='w',pady=(0,4));var=tk.StringVar(master=p,value=initial);values[key]=var
        if opts is None:w=ttk.Entry(cell,textvariable=var,width=15)
        else:w=ttk.Combobox(cell,textvariable=var,values=opts,state='readonly',width=13)
        w.pack(fill='x',ipady=4)
    return values


def in_period(r,choice,key='created_at'):
    if choice=='Tất cả thời gian':return True
    try: day=date.fromisoformat(str(r.get(key,''))[:10])
    except ValueError:return False
    today=hotel_today();return today-timedelta(days=30 if choice=='30 ngày gần đây' else 90)<=day<=today

PERIODS=('Tất cả thời gian','30 ngày gần đây','90 ngày gần đây')

def invoice_list(view,p):
    rows=a.call(view,view.c.own_invoices)
    if rows is None:return
    top=a.frame(p,BACKGROUND);top.pack(fill='x');a.action(top,'Lịch sử giao dịch →',lambda:transactions(view)).pack(side='right')
    metrics(p,[('Tổng giá trị hóa đơn',sum_field(rows,'total'),DEEP),('Đã thanh toán vào hóa đơn',sum_field(rows,'paid'),GREEN),('Số tiền còn phải trả',sum_field(rows,'due'),DEEP)])
    saved=getattr(view,'_invoice_filters',{})
    f=controls(p,[('q','Tìm mã hóa đơn / mã đặt phòng',None,saved.get('q','')),('period','Thời gian phát hành',PERIODS,saved.get('period',PERIODS[0]))])
    tabs=a.frame(p,BACKGROUND);tabs.pack(fill='x',pady=4);state=tk.StringVar(master=p,value=saved.get('state','Tất cả'));buttons={}
    holder=a.frame(p,BACKGROUND);holder.pack(fill='x')
    page=[0]
    def draw(*_):
        view._invoice_filters={'q':f['q'].get(),'period':f['period'].get(),'state':state.get()}
        for child in holder.winfo_children():child.destroy()
        for k,b in buttons.items():b.configure(bg=DEEP if k==state.get() else GOLD_LIGHT,fg=WHITE if k==state.get() else DEEP)
        q=f['q'].get().strip().casefold()
        found=[r for r in rows if (state.get()=='Tất cả' or inv_state(r)==state.get()) and in_period(r,f['period'].get()) and (not q or q in ('HD-'+str(r['id'])+' '+str(r['code'])+' '+str(r['room'])).casefold())]
        visible,page[0],pages=page_slice(found,page[0],8)
        a.note(holder,f'{len(found)} / {len(rows)} hóa đơn · Trang {page[0]+1}/{pages}')
        if not found:a.note(holder,'Chưa có hóa đơn phù hợp.')
        for r in visible:
            c=a.card(holder);c.pack(fill='x',pady=5);h=a.frame(c);h.pack(fill='x')
            a.heading(h,'HD-'+str(r['id']),16).pack(side='left');pill(h,inv_state(r),inv_state(r)=='Đã thanh toán').pack(side='left',padx=9)
            if r.get('created_at'):text(h,display_datetime(r['created_at']),9,MUTED,WHITE).pack(side='right')
            a.note(c,f"Phòng {r['room']}  ·  Mã đặt phòng {r['code']}");a.line(c)
            vals=a.frame(c);vals.pack(fill='x')
            for i,(k,l,col) in enumerate([('total','Tổng giá trị',NAVY),('paid','Đã thanh toán',GREEN),('due','Còn phải trả',DEEP)]):
                vals.columnconfigure(i,weight=1,uniform='invoice_values');cell=a.frame(vals);cell.grid(row=0,column=i,sticky='ew');text(cell,l,9,MUTED,WHITE).pack(anchor='w');text(cell,r.get(k,'—'),12,col,WHITE,'bold').pack(anchor='w',pady=3)
            a.line(c);bar=a.frame(c);bar.pack(fill='x');a.action(bar,'Xem chi tiết',lambda i=r['id']:detail(view,i)).pack(side='right')
            if not r.get('is_paid') and money(r.get('due')) not in (None,0):a.action(bar,'Khoản còn phải trả',lambda i=r['id']:due_page(view,i),False).pack(side='right',padx=5)
        nav=a.frame(holder,BACKGROUND);nav.pack(fill='x',pady=5)
        def move(delta):page[0]+=delta;draw()
        prev=a.action(nav,'‹ Trước',lambda:move(-1));prev.pack(side='left');prev.configure(state='normal' if page[0]>0 else 'disabled')
        nxt=a.action(nav,'Sau ›',lambda:move(1));nxt.pack(side='right');nxt.configure(state='normal' if page[0]+1<pages else 'disabled')
        view._fit_page()
    for name in ('Tất cả','Đã thanh toán','Thanh toán một phần','Chưa thanh toán'):
        buttons[name]=a.action(tabs,name,lambda n=name:state.set(n));buttons[name].pack(side='left',padx=3)
    def reset(*_):page[0]=0;draw()
    for var in [*f.values(),state]:var.trace_add('write',reset)
    draw()


def open_invoice(view,id,sub):
    d=a.call(view,lambda:view.c.own_invoice_detail(id))
    if not d:return None,None
    title='Chi tiết hóa đơn' if sub=='invoice_detail' else 'Thanh toán chi phí phát sinh'
    p=a.workspace(view,'invoices',title,'Hóa đơn lưu trú và dịch vụ · GrandStay Hotel',subpage=sub)
    if p is not None:view._invoice_current_id=id
    return p,d


def table(p,rows):
    grid=a.frame(p);grid.pack(fill='x',pady=5)
    for i,w in enumerate((4,1,2,2)):grid.columnconfigure(i,weight=w)
    for i,name in enumerate(('Khoản mục','SL','Đơn giá','Thành tiền')):
        text(grid,name,9,MUTED,BACKGROUND,'bold',anchor='w' if i==0 else 'e',padx=5,pady=8).grid(row=0,column=i,sticky='ew')
    for j,row in enumerate(rows,1):
        bg=WHITE if j%2 else '#fcf9f7'
        for i,val in enumerate(row):
            text(grid,str(val),10,NAVY if i==3 else INK,bg,'bold' if i==3 else 'normal',anchor='w' if i==0 else 'e',wraplength=230 if i==0 else 110,justify='left' if i==0 else 'right',padx=5,pady=7).grid(row=j,column=i,sticky='nsew')


def charge_rows(d):
    rows=[('Tiền phòng',str(d.get('nights','—'))+' đêm','—',d.get('base_room',d.get('room_amount','—')))]
    rows.extend((s['name'],s['quantity'],s['unit_price'],s['amount']) for s in d.get('services',[]))
    rows.extend((FEES.get(f['kind'],f['kind']),'—','—',f['amount']) for f in d.get('fees',[]))
    return rows


def detail(view,id):
    p,d=open_invoice(view,id,'invoice_detail')
    if p is None:return
    bar=a.frame(p,BACKGROUND);bar.pack(fill='x',pady=4);a.action(bar,'‹ Danh sách hóa đơn',lambda:view.show_account('invoices')).pack(side='left')
    a.action(bar,'Tải PDF / In',lambda:a.invoice(view,d['code'],id)).pack(side='right')
    a.action(bar,'Lịch sử giao dịch',lambda:transactions(view,id)).pack(side='right',padx=4)
    c=a.card(p);c.pack(fill='x',pady=8);h=a.frame(c);h.pack(fill='x');a.heading(h,'GrandStay Hotel',21).pack(side='left');pill(h,inv_state(d),d.get('is_paid',False)).pack(side='right')
    a.heading(c,'Hóa đơn HD-'+str(id),17).pack(anchor='w',pady=(5,0));a.note(c,'Ngày phát hành: '+display_datetime(d.get('created_at')));a.line(c)
    info=a.frame(c,BACKGROUND);info.pack(fill='x',pady=6)
    for i,(title,pairs) in enumerate([('Thông tin khách hàng',[('Họ tên',d.get('customer')),('Email',d.get('email')),('Điện thoại',d.get('phone'))]),('Thông tin lưu trú',[('Mã đặt phòng',d['code']),('Phòng',d['room']),('Ngày nhận',d['checkin']),('Ngày trả',d['checkout'])])]):
        info.columnconfigure(i,weight=1,uniform='invoice_info');col=a.frame(info,BACKGROUND,padx=9,pady=8);col.grid(row=0,column=i,sticky='nsew');a.heading(col,title,13).pack(anchor='w')
        for k,v in pairs:a.pair(col,k,v or '—')
    a.heading(c,'Các khoản mục',15).pack(anchor='w',pady=(10,0));table(c,charge_rows(d))
    a.line(c)
    for k,label in [('room_amount','Tiền phòng và phụ phí'),('services_amount','Tiền dịch vụ'),('discount','Điều chỉnh giá lịch sử'),('total','Tổng giá trị hóa đơn'),('deposit_total','Tiền thu trước'),('payment_total','Tiền dịch vụ và các khoản thanh toán thêm'),('refund_total','Đã hoàn tiền'),('net_paid','Thực thu ròng'),('paid','Đã thanh toán vào hóa đơn')]:
        if k not in ('discount','refund_total') or money(d.get(k)) not in (0,None): a.pair(c,label,d.get(k))
    hi=a.frame(c,GOLD_LIGHT,padx=10,pady=7);hi.pack(fill='x',pady=8);a.pair(hi,'Số tiền còn phải trả',d['due'])
    a.note(c,'Chứng từ do hệ thống tạo; không phải hóa đơn điện tử thuế. Để in, tải PDF và chọn In trong trình đọc PDF.')
    if not d['is_paid']:a.action(c,'Xem khoản còn phải trả',lambda:due_page(view,id),False).pack(anchor='e',pady=4)
    a.finish(view)


def due_page(view,id):
    p,d=open_invoice(view,id,'invoice_due')
    if p is None:return
    a.action(p,'‹ Quay lại chi tiết hóa đơn',lambda:detail(view,id)).pack(anchor='w',pady=5)
    if d['is_paid']:
        c=a.card(p);c.pack(fill='x');a.heading(c,'Hóa đơn đã thanh toán đủ',17).pack(anchor='w');a.note(c,'Không còn khoản cần thu.');a.finish(view);return
    grid=a.frame(p,BACKGROUND);grid.pack(fill='x',pady=7);grid.columnconfigure(0,weight=3);grid.columnconfigure(1,weight=2)
    left=a.card(grid);left.grid(row=0,column=0,sticky='nsew',padx=(0,5));a.heading(left,'Hóa đơn HD-'+str(id),16).pack(anchor='w');a.note(left,'Mã đặt phòng: '+d['code']);pill(left,inv_state(d)).pack(anchor='w');a.line(left)
    a.heading(left,'Phương thức thanh toán',16).pack(anchor='w');text(left,'Thanh toán tại quầy lễ tân. Hệ thống hiện chưa hỗ trợ khách tự thanh toán hóa đơn phát sinh trực tuyến.',10,MUTED,WHITE,wraplength=280,justify='left').pack(anchor='w',pady=5);text(left,'Không chuyển khoản theo thông tin chưa được lễ tân xác nhận.',10,MUTED,WHITE,wraplength=280,justify='left').pack(anchor='w',pady=5);
    def copy():
        latest=a.call(view,lambda:view.c.own_invoice_detail(id))
        if not latest:return
        if latest['is_paid']:return due_page(view,id)
        view.clipboard_clear();view.clipboard_append(f"Hóa đơn HD-{id}\nMã đặt phòng: {latest['code']}\nSố tiền còn phải trả: {latest['due']}\nVui lòng kiểm tra và hướng dẫn thanh toán tại quầy.")
        messagebox.showinfo('GrandStay','Đã sao chép thông tin để liên hệ lễ tân. Chưa thực hiện thanh toán.',parent=view)
    a.action(left,'Sao chép thông tin cho lễ tân',copy,False).pack(anchor='w',pady=7);a.action(left,'Cập nhật trạng thái',lambda:due_page(view,id)).pack(anchor='w')
    right=a.card(grid);right.grid(row=0,column=1,sticky='nsew',padx=(5,0));a.heading(right,'Chi tiết khoản cần thanh toán',15).pack(anchor='w');a.line(right)
    for k,label in [('room_amount','Tiền phòng và phụ phí'),('services_amount','Tiền dịch vụ'),('discount','Điều chỉnh giá lịch sử'),('total','Tổng hóa đơn'),('paid','Đã thanh toán')]:
        if k not in ('discount','refund_total') or money(d.get(k)) not in (0,None): a.pair(right,label,d.get(k))
    a.line(right);a.pair(right,'Còn phải trả',d['due']);a.action(right,'Quay lại hóa đơn',lambda:detail(view,id)).pack(fill='x',pady=7);a.finish(view)


def transactions(view,invoice_id=None):
    rows=a.call(view,view.c.own_transactions)
    if rows is None:return
    p=a.workspace(view,'invoices','Lịch sử giao dịch','Các khoản thu, hoàn tiền và yêu cầu thanh toán đã được ghi nhận trong hệ thống.',subpage='transactions')
    if p is None:return
    view._transaction_invoice_id=invoice_id
    a.action(p,'‹ Quay lại hóa đơn' if invoice_id is not None else '‹ Danh sách hóa đơn',lambda:detail(view,invoice_id) if invoice_id is not None else view.show_account('invoices')).pack(anchor='w',pady=4)
    if invoice_id is not None:rows=[r for r in rows if r.get('invoice_id')==invoice_id]
    saved=getattr(view,'_transaction_filters',{})
    f=controls(p,[('period','Thời gian',PERIODS,saved.get('period',PERIODS[0])),('kind','Loại giao dịch',('Tất cả',*TYPES.values()),saved.get('kind','Tất cả')),('state','Trạng thái',('Tất cả',*sorted({STATES.get(r['status'],r['status']) for r in rows})),saved.get('state','Tất cả'))])
    holder=a.frame(p,BACKGROUND);holder.pack(fill='x')
    page=[0]
    def draw(*_):
        view._transaction_filters={k:v.get() for k,v in f.items()}
        for child in holder.winfo_children():child.destroy()
        found=[r for r in rows if in_period(r,f['period'].get(),'date') and f['kind'].get() in ('Tất cả',TYPES.get(r['kind'])) and f['state'].get() in ('Tất cả',STATES.get(r['status'],r['status']))]
        visible,page[0],pages=page_slice(found,page[0],8)
        a.note(holder,f'{len(found)} bản ghi giao dịch · Trang {page[0]+1}/{pages}')
        if not found:a.note(holder,'Chưa có giao dịch phù hợp.')
        for r in visible:
            c=a.card(holder);c.pack(fill='x',pady=5);h=a.frame(c);h.pack(fill='x');text(h,r.get('reference') or ('Bản ghi #'+str(r['id'])),10,DEEP,WHITE,'bold',wraplength=240).pack(side='left');pill(h,STATES.get(r['status'],r['status']),r['status'] in ('paid','applied','recorded','completed','verified')).pack(side='left',padx=6);text(h,r['amount'],13,DEEP,WHITE,'bold').pack(side='right')
            a.heading(c,TYPES.get(r['kind'],r['kind']),15).pack(anchor='w',pady=4);a.note(c,f"Mã đặt phòng {r['code']} · Phòng {r['room']}");a.line(c);a.note(c,f"{METHODS.get(r['method'],r['method']) or '—'} · {display_datetime(r.get('date')) or '—'}")
            a.action(c,'Xem chi tiết',lambda r=r:transaction_detail(view,r,invoice_id)).pack(anchor='e')
        nav=a.frame(holder,BACKGROUND);nav.pack(fill='x',pady=5)
        def move(delta):page[0]+=delta;draw()
        prev=a.action(nav,'‹ Trước',lambda:move(-1));prev.pack(side='left');prev.configure(state='normal' if page[0]>0 else 'disabled')
        nxt=a.action(nav,'Sau ›',lambda:move(1));nxt.pack(side='right');nxt.configure(state='normal' if page[0]+1<pages else 'disabled')
        view._fit_page()
    def reset(*_):page[0]=0;draw()
    for var in f.values():var.trace_add('write',reset)
    draw();a.finish(view)


def transaction_detail(view,row,invoice_id=None):
    # Re-read before opening; never use a stale or foreign transaction.
    rows=a.call(view,view.c.own_transactions)
    if rows is None:return
    r=next((x for x in rows if (x['kind'],x['id'])==(row['kind'],row['id'])),None)
    if r is None:return transactions(view,invoice_id)
    p=a.workspace(view,'invoices','Chi tiết giao dịch',TYPES.get(r['kind'],r['kind']),subpage='transaction_detail')
    if p is None:return
    view._transaction_invoice_id=invoice_id;a.action(p,'‹ Lịch sử giao dịch',lambda:transactions(view,invoice_id)).pack(anchor='w',pady=5)
    c=a.card(p);c.pack(fill='x',pady=8);pill(c,STATES.get(r['status'],r['status'])).pack(anchor='w');a.heading(c,r['amount'],24).pack(anchor='w',pady=8);a.line(c)
    for k,v in [('Mã bản ghi',r['id']),('Mã tham chiếu',r.get('reference') or 'Chưa có'),('Mã đặt phòng',r['code']),('Phòng',r['room']),('Phương thức',METHODS.get(r['method'],r['method']) or '—'),('Thời gian ghi nhận / yêu cầu',r.get('date') or '—')]:a.pair(c,k,v)
    if r.get('invoice_id') is not None:a.action(c,'Xem hóa đơn',lambda:detail(view,r['invoice_id'])).pack(anchor='e')
    a.action(c,'Xem đặt phòng',lambda:view.show_lookup(r['code'])).pack(anchor='e',pady=5);a.finish(view)


def back(view):
    sub=getattr(view,'_account_subpage','')
    if sub=='invoice_due':return detail(view,view._invoice_current_id)
    if sub=='transaction_detail':return transactions(view,getattr(view,'_transaction_invoice_id',None))
    if sub=='transactions' and getattr(view,'_transaction_invoice_id',None) is not None:return detail(view,view._transaction_invoice_id)
    return view.show_account('invoices')
