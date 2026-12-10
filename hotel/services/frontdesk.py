"""Read-only operational queries shared by reception dashboard and assistant."""
from datetime import date, timedelta
import re
from sqlalchemy import select
from hotel.models.entities import Room, Booking, BookingPaymentRequest, ServiceOrder, Invoice
from hotel.models.common import hotel_today
from hotel.services import business, booking_payment
from hotel.services.admin_intents import plain, admin_report_plan
from hotel.services.admin_reports import execute_report, chart, money
from hotel.services.service_orders import OPEN_STATUSES

SHARED = {'room_count','occupancy','room_available','room_types_count','arrivals','departures','pending_bookings','booking_count'}
FRONT_ACTIONS = SHARED | {'desk_today','desk_staying','desk_payments','desk_services','desk_due','desk_booking'}

def snapshot(db):
    today=hotel_today()
    rooms=db.scalars(select(Room).order_by(Room.number)).all()
    active={r.id for r in rooms if r.active}
    bookings=db.scalars(select(Booking).where(Booking.status.in_(('pending','confirmed','checked_in'))).order_by(Booking.checkin_date,Booking.id)).all()
    groups={'arrivals':[], 'departures':[], 'staying':[], 'pending':[]}
    occupied=set()
    for b in bookings:
        status=business.effective_booking_status(b)
        row={'id':b.id,'code':b.code,'customer':b.customer.full_name,'room':business.assigned_room_numbers(b),'checkin':str(b.checkin_date),'checkout':str(b.checkout_date),'status':status}
        if status=='confirmed' and b.checkin_date<=today: groups['arrivals'].append(row)
        if status=='checked_in':
            occupied.update(business.assigned_room_ids(b)); groups['staying'].append(row)
            if b.checkout_date<=today: groups['departures'].append(row)
        if status=='pending':groups['pending'].append(row)
    payments=[]
    for b,p in db.execute(select(Booking,BookingPaymentRequest).join(BookingPaymentRequest,Booking.id==BookingPaymentRequest.booking_id).where(BookingPaymentRequest.status=='submitted')).all():
        state=booking_payment.state(b,p)
        if state in ('submitted','expired'):payments.append({'code':b.code,'room':business.assigned_room_numbers(b),'state':state})
    services=[]
    open_orders = (select(ServiceOrder, Booking).join(Booking, Booking.id == ServiceOrder.booking_id)
                   .where(ServiceOrder.status.in_(OPEN_STATUSES))
                   .order_by(ServiceOrder.scheduled_at, ServiceOrder.id))
    for order, booking in db.execute(open_orders):
        services.append({'code': booking.code,
                         'room': order.room_number or business.assigned_room_numbers(booking),
                         'service': order.service_name, 'quantity': order.quantity,
                         'appointment': order.scheduled_at.strftime('%d/%m/%Y %H:%M')
                         if order.scheduled_at else 'Chưa có giờ hẹn'})
    return {**groups,'payments':payments,'services':services,'rooms':len(active),'occupied':len(active & occupied)}

def front_plan(message, previous=None, today=None):
    q=plain(message).strip(' ?!.');today=today or hotel_today();previous=previous or {}
    def plan(action):return {'action':action,'args':{}}
    code=re.search(r'\bBK-[A-Za-z0-9]{5,20}\b',message,re.I)
    if code and any(x in q for x in ('tra cuu','kiem tra','thong tin','khi nao','ngay nao','bao gio','da nhan','da tra','da thanh toan','con thieu','con no','hoa don','tinh trang','trang thai')):
        return {'action':'desk_booking','args':{'code':code.group(0).upper()}}
    if code:return None
    if previous.get('action')=='desk_booking' and any(x in q for x in ('thanh toan chua','con thieu','con no','hoa don','da thanh toan','ngay nao','bao gio')):
        return previous
    if previous.get('action') in FRONT_ACTIONS and re.fullmatch(r'(?:ve |xem |cho toi |hien thi )?(?:bieu do|do thi)(?: nhe| di)?',q):return previous
    if re.search(r'\b(?:hay |giup (?:toi|minh) |toi muon )?(?:tao|dat|thue|chot|huy|doi|sua|ghi nhan|xac nhan)\s+(?:phong|don|thanh toan|dich vu|hoa don)\b',q):return None
    if q in ('chao','xin chao','hi','hello','chao ban'):return {'action':'reply','args':{},'reply':'Xin chào! Bạn muốn xem khách đến, khách trả phòng, phòng còn đặt được hay các yêu cầu đang chờ xử lý?'}
    if q in ('cam on','cam on ban','thanks'):return {'action':'reply','args':{},'reply':'Rất vui được hỗ trợ bạn!'}
    if any(x in q for x in ('cong viec hom nay','viec can lam','tong quan hom nay','can xu ly gi','tinh hinh hom nay')):return plan('desk_today')
    if any(x in q for x in ('cho doi soat','thanh toan cho','thanh toan online','chua doi soat')):return plan('desk_payments')
    if 'dich vu' in q and any(x in q for x in ('cho','yeu cau','can xu ly','chua hoan thanh')):return plan('desk_services')
    if any(x in q for x in ('khach dang o','khach dang luu tru','ai dang o','danh sach khach luu tru')):return plan('desk_staying')
    if any(x in q for x in ('hoa don chua thanh toan','hoa don con thieu','hoa don chua thu','cong no','hoa don con no')):return plan('desk_due')
    if any(x in q for x in ('qua han tra','den han tra','tre tra phong')):return {'action':'departures','args':{'date_from':str(today),'date_to':str(today),'due':'1'}}
    # Date/guest-specific search stays in canonical booking dialogue, not aggregate reports.
    if any(x in q for x in ('tim phong','bao gia','gia phong','cho toi phong','muon phong')) or re.search(r'\d+\s*(?:nguoi|khach|dem)\b',q):return None
    p=admin_report_plan(message,today,previous if previous.get('action') in SHARED else None)
    if p and p['action'] in SHARED | {'reply'}:return p
    if p and p['action'] in ('revenue','revenue_compare','revenue_trend','popular_rooms','top_services','top_services_quantity','cancellation_rate','payment_mix'):
        return {'action':'reply','args':{},'reply':'Báo cáo tổng hợp kinh doanh thuộc phần quản trị. Tôi có thể giúp bạn xem các hóa đơn còn phải thu, thanh toán chờ kết quả ngân hàng hoặc công việc hôm nay.'}
    return None

def execute_front(db,action,args):
    if action not in FRONT_ACTIONS:raise PermissionError('Yêu cầu này không thuộc nghiệp vụ lễ tân.')
    if action in SHARED and action not in {'arrivals','departures','pending_bookings'}:return execute_report(db,action,args)
    if action=='desk_booking':
        b=db.scalar(select(Booking).where(Booking.code==args.get('code','')))
        if not b:return 'Không tìm thấy đơn đặt phòng này. Bạn kiểm tra lại mã nhé.',None
        statuses={'pending':'Chờ xác nhận','confirmed':'Đã xác nhận','checked_in':'Đang lưu trú','checked_out':'Đã trả phòng','cancelled':'Đã hủy','late_received':'Đã nhận tiền đến muộn · liên hệ lễ tân xử lý','late_refunded':'Đã xử lý tiền đến muộn','expired':'Hết hạn','no_show':'Không đến'}
        state=business.effective_booking_status(b)
        reply=f'Đơn {b.code} – phòng {business.assigned_room_numbers(b)}.\nKhách: {b.customer.full_name} ({b.guests} người).\nNhận phòng: {b.checkin_date:%d/%m/%Y}; trả phòng: {b.checkout_date:%d/%m/%Y}.\nTrạng thái: {statuses.get(state,state)}.'
        request=db.get(BookingPaymentRequest,b.id)
        if request:
            ps=booking_payment.state(b,request); labels={'awaiting':'Chờ thanh toán','submitted':'Chờ kết quả ngân hàng','verified':'Đã xác minh','rejected':'Chưa xác minh','expired':'Hết hạn','no_show':'Không đến','cancelled':'Đã hủy'}
            reply+=f'\nThanh toán tiền phòng online: {labels.get(ps,ps)}.'
        if b.invoice:
            due=business.invoice_due(b.invoice);reply+=f'\nTổng hóa đơn: {money(b.invoice.total_amount)}. '+(f'Còn phải thu {money(due)}.' if due>0 else 'Đã thanh toán đủ hóa đơn.')
        else:
            balance=business.room_balance(db,b)
            reply+=f"\nTiền phòng và phụ phí đã ghi nhận: {money(balance['total'])}; đã thu ròng {money(balance['paid'])}."
            if balance['due']:reply+=f" Còn phải thu {money(balance['due'])}."
            if balance['excess']:reply+=f" Tiền thừa {money(balance['excess'])}, cần đối chiếu chi phí."
            reply+='\nChưa chốt hóa đơn cuối cùng.'
        return reply,None
    s=snapshot(db); today=hotel_today()
    def listing(rows,label,fields):
        if not rows:return f'{label}: không có đơn nào.',None
        lines=[' • '.join((date.fromisoformat(r[k]).strftime('%d/%m/%Y') if k in ('checkin','checkout') else str(r[k])) for k in fields) for r in rows[:12]]
        return f'{label}: {len(rows)} đơn.\n'+'\n'.join('• '+line for line in lines)+(f'\nCòn {len(rows)-12} đơn khác trong danh sách.' if len(rows)>12 else ''),None
    if action=='desk_today':
        labels=['Chờ nhận phòng','Đến hạn trả','Đơn chờ xác nhận','Chờ kết quả ngân hàng','Dịch vụ chưa hoàn thành'];values=[len(s[k]) for k in ('arrivals','departures','pending','payments','services')]
        return f'Công việc cần theo dõi hôm nay ({today:%d/%m/%Y}):\n'+'\n'.join(f'• {k}: {v}' for k,v in zip(labels,values))+f'\nHiện có {len(s["staying"])} đơn đang lưu trú.',chart('Công việc lễ tân',labels,values,'việc')
    if action=='desk_staying':return listing(s['staying'],'Khách đang lưu trú',('code','customer','room','checkout'))
    if action=='desk_payments':return listing([dict(r,state='Cần kiểm tra tiền đến muộn' if r['state']=='expired' else 'Chờ kết quả ngân hàng') for r in s['payments']],'Thanh toán chờ kết quả',('code','room','state'))
    if action=='desk_services':return listing(s['services'],'Dịch vụ chưa hoàn thành',('code','room','service','quantity','appointment'))
    if action=='desk_due':
        rows=[]
        for inv in db.scalars(select(Invoice)).all():
            due=business.invoice_due(inv)
            if due>0:rows.append({'code':inv.booking.code,'room':business.assigned_room_numbers(inv.booking),'due':money(due),'amount':due})
        reply,_=listing(rows,'Hóa đơn còn phải thu',('code','room','due'))
        return reply+(f'\nTổng còn phải thu: {money(sum(r["amount"] for r in rows))}.' if rows else ''),None
    if action=='pending_bookings':return listing(s['pending'],'Đơn đang chờ xác nhận',('code','customer','room','checkin'))
    start=date.fromisoformat(args.get('date_from',str(today)));end=date.fromisoformat(args.get('date_to',str(today)))
    if start>end:raise ValueError('Khoảng ngày chưa hợp lệ.')
    if start==end==today:
        if action=='departures':return listing(s['departures'],'Đơn đến hạn hoặc quá hạn trả phòng',('code','customer','room','checkout'))
        return listing(s['arrivals'],'Đơn chờ nhận phòng hôm nay (gồm đơn chưa đến từ ngày trước)',('code','customer','room','checkin'))
    return execute_report(db,action,args)
