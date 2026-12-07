"""Role-aware read-only conversation queries."""
import re
from sqlalchemy import select
from hotel.models.entities import Booking, Customer, BookingPaymentRequest, ServiceOrder
from hotel.services import business, booking_payment, finance
from hotel.services.admin_intents import plain
from hotel.services.admin_reports import money
from hotel.services.phone import phones_match

CODE=re.compile(r'\bBK-[A-Z0-9]{5,20}\b',re.I)
PHONE=re.compile(r'(?<!\d)(?:\+84|0)\d{9,10}(?!\d)')
STATUS={'pending':'Chờ xác nhận','confirmed':'Đã xác nhận','checked_in':'Đang lưu trú','checked_out':'Đã trả phòng','cancelled':'Đã hủy','expired':'Hết hạn','no_show':'Không đến'}
PAYMENT={'awaiting':'Chờ thanh toán','submitted':'Chờ đối soát','verified':'Đã xác nhận thanh toán trước','rejected':'Chưa xác minh được khoản thanh toán','expired':'Hết hạn','cancelled':'Đã hủy','late_received':'Đã nhận tiền đến muộn, cần xử lý','late_refunded':'Đã hoàn khoản tiền đến muộn'}

def lookup_plan(role,message,context):
    q=plain(message).strip(' ?!.');m=CODE.search(message)
    if q in ('xin chao','chao','hello','hi','chao ban'):
        return {'action':'reply','args':{},'reply':{'admin':'Xin chào! Bạn muốn xem tình hình kinh doanh hay báo cáo nào?','receptionist':'Xin chào! Bạn cần xem khách đến, phòng trống hay công việc tại quầy?','customer':'Xin chào! Bạn muốn tìm phòng, đặt phòng hay kiểm tra đơn của mình?','guest':'Xin chào! Bạn muốn tìm phòng cho chuyến đi sắp tới không?'}[role]}
    if q in ('cam on','cam on ban','thanks','thank you','ok cam on'):
        return {'action':'reply','args':{},'reply':'Rất vui được hỗ trợ bạn!'}
    if role=='guest':return None
    if re.search(r'\b(?:huy don|huy dat phong|doi ngay|doi lich|gia han|chuyen phong|them dich vu|ghi nhan|xac nhan don|duyet don)\b',q):return None
    phone=PHONE.search(message)
    if role in ('admin','receptionist') and phone and any(w in q for w in ('tim don','tim khach','tra cuu','kiem tra','don theo','khach theo')) and not any(w in q for w in ('dat phong','lap don','tao don')):
        return {'action':'assistant_phone','args':{'phone':phone[0]}}
    lookup=any(w in q for w in ('thanh toan','con thieu','con no','hoa don','trang thai','tinh trang','tra cuu','kiem tra','thong tin','khi nao','ngay nao','bao gio','dich vu','bao nhieu tien','tong tien','da dat','da nhan','da tra','may phong'))
    if m and (lookup or CODE.fullmatch(message.strip())):
        return {'action':'assistant_booking','args':{'code':m[0].upper()}}
    follow=re.fullmatch(r'(?:the |vay |con |don nay |don do |phong nay )*(?:da thanh toan chua|thanh toan chua|con thieu bao nhieu(?: tien)?|con no bao nhieu|hoa don(?: thi sao)?|bao nhieu tien|tong tien|trang thai(?: the nao)?|dich vu(?: thi sao)?|khi nao nhan phong|khi nao tra phong|may phong|bao gio tra phong)(?: nhe| vay| a)?',q)
    if follow and context.get('last_booking_code'):
        return {'action':'assistant_booking','args':{'code':context['last_booking_code']}}
    if role=='customer' and any(w in q for w in ('hoa don cua toi','hoa don cua minh','thanh toan cua toi','thanh toan cua minh')):
        return {'action':'assistant_own','args':{}}
    return None

def _summary(db,b):
    status=business.effective_booking_status(b)
    text=f'Đơn {b.code} · {STATUS.get(status,status)}\nPhòng {business.assigned_room_numbers(b)} · {b.guests} khách\nNhận {b.checkin_date:%d/%m/%Y}, trả {b.checkout_date:%d/%m/%Y}.'
    request=db.get(BookingPaymentRequest,b.id)
    if request:
        ps=booking_payment.state(b,request); text+='\nThanh toán trước: '+PAYMENT.get(ps,'Cần kiểm tra')+'.'
    if b.invoice:
        due=business.invoice_due(b.invoice);text+=f'\nTổng hóa đơn: {money(b.invoice.total_amount)}. '+(f'Còn phải thanh toán {money(due)}.' if due else 'Đã thanh toán đủ hóa đơn.')
        excess=max(0,finance.booking_net_paid(b)-b.invoice.total_amount)
        if excess:text+=f' Có {money(excess)} trả thừa cần xử lý.'
    elif status not in ('cancelled','no_show','expired'):
        r=business.room_balance(db,b);text+=f'\nTiền phòng và phụ phí đã ghi nhận: {money(r["total"])}; đã thu {money(r["paid"])}.'
        if r['due']:text+=f' Còn phải thu {money(r["due"])} cho phần này.'
        if r['excess']:text+=f' Tiền thừa {money(r["excess"])} cần đối chiếu.'
        text+=' Chưa chốt hóa đơn cuối kỳ.'
    else:text+=f'\nSố tiền thực nhận sau hoàn tiền: {money(finance.booking_net_paid(b))}. Liên hệ lễ tân nếu cần kiểm tra hoàn tiền.'
    return text

def run_query(db,role,user_id,action,args):
    if not user_id or role not in ('customer','admin','receptionist'):raise PermissionError('Bạn cần đăng nhập để tra cứu.')
    q=select(Booking).join(Customer,Booking.customer_id==Customer.id)
    if role=='customer':q=q.where(Customer.user_id==user_id)
    if action=='assistant_phone':
        if role not in ('admin','receptionist'):raise PermissionError('Chỉ nhân viên được tra cứu theo số điện thoại.')
        ids=[c.id for c in db.scalars(select(Customer)).all() if phones_match(c.phone,args['phone'])]
        rows=db.scalars(q.where(Booking.customer_id.in_(ids)).order_by(Booking.id.desc()).limit(11)).all()
        return ('Không tìm thấy đơn phù hợp với số điện thoại này.' if not rows else 'Các đơn gần nhất:\n'+'\n'.join(f'• {b.code} – {b.customer.full_name}, phòng {business.assigned_room_numbers(b)} ({STATUS.get(business.effective_booking_status(b),b.status)})' for b in rows[:10])+ ('\nCòn đơn khác; vui lòng xem danh sách đặt phòng.' if len(rows)>10 else '')+'\nBạn muốn kiểm tra mã đơn nào?'),{}
    if action=='assistant_own':
        if role!='customer':raise PermissionError('Chỉ dùng để tra cứu tài khoản khách hàng.')
        rows=db.scalars(q.order_by(Booking.id.desc()).limit(5)).all()
        return ('Bạn chưa có đơn đặt phòng.' if not rows else 'Các đơn gần nhất của bạn:\n\n'+'\n\n'.join(_summary(db,b) for b in rows)),{}
    if action!='assistant_booking':raise ValueError('Yêu cầu tra cứu không hợp lệ.')
    b=db.scalar(q.where(Booking.code==str(args.get('code','')).upper()))
    if not b:raise ValueError('Không tìm thấy đơn phù hợp với quyền truy cập của bạn. Bạn kiểm tra lại mã nhé.')
    text=_summary(db,b)
    if role in ('admin','receptionist'):text+=f'\nKhách: {b.customer.full_name}.'
    services=db.scalars(select(ServiceOrder).where(ServiceOrder.booking_id==b.id).order_by(ServiceOrder.id.desc()).limit(6)).all()
    if services:
        labels={'pending':'Chờ xác nhận','confirmed':'Đã xác nhận','completed':'Đã hoàn thành','cancelled':'Đã hủy'}
        text+='\nYêu cầu dịch vụ gần nhất:\n'+'\n'.join(f'• {s.service_name} × {s.quantity}: {labels.get(s.status,s.status)}' for s in services)
    return text,{'last_booking_code':b.code}
