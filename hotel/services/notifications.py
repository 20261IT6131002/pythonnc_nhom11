"""Transactional business notices, durable delivery and bounded retry.
SMTP is performed outside transactions. Delivery is at-least-once (SMTP has no
atomic commit with the database); a crash after acceptance may duplicate mail.
"""
from datetime import timedelta, date
from uuid import uuid4
from sqlalchemy import select, update, or_, and_, event, inspect
from sqlalchemy.exc import IntegrityError
from hotel.models.common import utc_now, hotel_today
from hotel.models.entities import (Booking, Customer, ServiceOrder, BookingPaymentRequest,
    BookingDeposit, Payment, Refund, Invoice, Notification, EmailQueue, User)
from hotel.services import mailer

MAX_ATTEMPTS = 5

def _insert(conn, model, **values):
    conn.execute(model.__table__.insert().values(**values))

def _booking_info(conn, bid):
    return conn.execute(select(Booking.code, Booking.checkin_date, Booking.checkout_date,
        Customer.user_id, Customer.email, User.email.label("account_email"), User.active.label("account_active")).join(Customer, Booking.customer_id==Customer.id).outerjoin(User, Customer.user_id==User.id)
        .where(Booking.id==bid)).mappings().first()

def _emit(conn, info, key, title, body, *, staff=True, customer=True, email=True):
    if not info: return
    code=info['code']; msg=f'{code} · {body}'
    if staff:
        _insert(conn, Notification, event_key=key+':staff', audience='staff', title=title, body=msg, code=code)
    if customer and info['user_id']:
        _insert(conn, Notification, event_key=key+':customer', audience='customer', user_id=info['user_id'], title=title, body=msg, code=code)
    recipient=((info['account_email'] if info['account_active'] else '') if info['user_id'] else info['email']) or ''
    recipient=recipient.strip()
    if email and customer and recipient and '@' in recipient and '\n' not in recipient and '\r' not in recipient:
        _insert(conn, EmailQueue, event_key=key+':mail', recipient=recipient,
                subject=f'[GrandStay] {title} – {code}', body=f'Kính gửi Quý khách,\n\n{msg}\n\nTrân trọng, GrandStay.')

STATUS={'pending':('Yêu cầu đặt phòng','Đã tiếp nhận yêu cầu; cần thanh toán đủ 100% tiền phòng để xác nhận.'),
    'confirmed':('Xác nhận đặt phòng','Đơn đặt phòng đã được xác nhận.'),
    'checked_in':('Đã nhận phòng','Chúc Quý khách có kỳ nghỉ vui vẻ!'),
    'checked_out':('Đã trả phòng','Kỳ lưu trú đã kết thúc. Quý khách có thể xem hóa đơn trong tài khoản.'),
    'cancelled':('Đã hủy đặt phòng','Đơn đã hủy. Trường hợp khách chủ động hủy không hoàn tiền phòng; nếu có lỗi giao dịch, liên hệ lễ tân.'),
    'no_show':('Khách không đến','Đơn được ghi nhận không đến. Vui lòng liên hệ lễ tân nếu cần hỗ trợ.')}

def _after_flush(db, _ctx):
    conn=db.connection()
    new_deposit_bookings={obj.booking_id for obj in db.new if isinstance(obj,BookingDeposit)}
    for obj in list(db.new)+list(db.dirty):
        new=obj in db.new; state=inspect(obj)
        key=uuid4().hex
        if isinstance(obj,Booking):
            if new or state.attrs.status.history.has_changes():
                title,body=STATUS.get(obj.status,('Cập nhật đặt phòng',f'Trạng thái: {obj.status}'))
                if obj.status in ('pending','confirmed'):
                    body+=f' Ngày nhận {obj.checkin_date:%d/%m/%Y}, ngày trả {obj.checkout_date:%d/%m/%Y}.'
                send_mail=not (obj.status=='confirmed' and obj.id in new_deposit_bookings)
                _emit(conn,_booking_info(conn,obj.id),key,title,body,email=send_mail)
            elif state.attrs.checkin_date.history.has_changes() or state.attrs.checkout_date.history.has_changes():
                _emit(conn,_booking_info(conn,obj.id),key,'Thay đổi lịch lưu trú',f'Lịch mới: {obj.checkin_date:%d/%m/%Y} – {obj.checkout_date:%d/%m/%Y}.')
        elif isinstance(obj,BookingPaymentRequest) and (new or state.attrs.status.history.has_changes()):
            if obj.status=='submitted':
                _emit(conn,_booking_info(conn,obj.booking_id),key,'Thanh toán chờ kết quả ngân hàng','Đã mở giao dịch VNPay. Chờ kết quả ngân hàng; không thanh toán lại khi chưa có phản hồi.',customer=False,email=False)
            elif obj.status in ('verified','late_received','rejected'):
                msg={'verified':'Khoản thanh toán đã được xác nhận.','late_received':'Đã ghi nhận tiền đến muộn; vui lòng liên hệ lễ tân để xử lý.','rejected':'Yêu cầu thanh toán chưa được chấp nhận. Vui lòng kiểm tra lại.'}[obj.status]
                _emit(conn,_booking_info(conn,obj.booking_id),key,'Cập nhật thanh toán',msg,email=(obj.status!='verified'))
        elif isinstance(obj,ServiceOrder) and (new or state.attrs.status.history.has_changes()):
            label={'pending':'Chờ xác nhận','confirmed':'Đã xác nhận, vui lòng thanh toán 100% trước khi sử dụng','paid':'Đã thanh toán','in_progress':'Đang phục vụ','completed':'Đã hoàn thành','cancelled':'Đã hủy'}.get(obj.status,obj.status)
            if obj.status=='cancelled' and 'Hết hạn thanh toán' in (obj.notes or ''): label='Hết hạn thanh toán, đã giải phóng suất'
            _emit(conn,_booking_info(conn,obj.booking_id),key,'Cập nhật dịch vụ',f'{obj.service_name} × {obj.quantity}: {label}.')
        elif new and isinstance(obj,Invoice):
            _emit(conn,_booking_info(conn,obj.booking_id),key,'Đã lập hóa đơn',f'Tổng hóa đơn: {obj.total_amount:,.0f}đ. Vui lòng kiểm tra các khoản đã thanh toán và số tiền còn phải trả.')
        elif new and isinstance(obj,(BookingDeposit,Refund,Payment)):
            if isinstance(obj,Payment) and db.info.get('service_receipt_transfer'):continue
            bid=obj.booking_id if not isinstance(obj,Payment) else conn.scalar(select(Invoice.booking_id).where(Invoice.id==obj.invoice_id))
            title='Đã nhận tiền phòng' if isinstance(obj,BookingDeposit) else 'Đã ghi nhận hoàn tiền' if isinstance(obj,Refund) else 'Đã ghi nhận thanh toán'
            _emit(conn,_booking_info(conn,bid),key,title,f'Số tiền: {obj.amount:,.0f}đ.',email=False)

def install(factory):
    if getattr(factory, '_notices_installed', False):
        return
    event.listen(factory, 'after_flush', _after_flush)
    setattr(factory, '_notices_installed', True)

def enqueue(db, recipient, subject, body, attachment=None, filename=None):
    """For an already committed financial transaction / explicit document send."""
    if not recipient or '@' not in recipient or any(c in recipient+subject for c in '\r\n'):
        raise ValueError('Địa chỉ hoặc tiêu đề email không hợp lệ.')
    db.add(EmailQueue(event_key=uuid4().hex,recipient=recipient,subject=subject,body=body,attachment=attachment,filename=filename))
    db.commit()

def due_reminders(factory, today=None):
    today=today or hotel_today(); tomorrow=today+timedelta(days=1)
    with factory() as db:
        rows=db.execute(select(Booking.id).where(Booking.status=='confirmed',Booking.checkin_date==tomorrow)).all()
        for (bid,) in rows:
            key=f'remind:{bid}:{tomorrow.isoformat()}'
            try:
                with db.begin_nested():
                    conn=db.connection()
                    if conn.scalar(select(Notification.id).where(Notification.event_key==key+':staff')) is not None: continue
                    _emit(conn,_booking_info(conn,bid),key,'Nhắc lịch nhận phòng',f'Quý khách dự kiến nhận phòng ngày mai ({tomorrow:%d/%m/%Y}).')
            except IntegrityError:
                # Another app instance created the same reminder.
                continue
        db.commit()

def checkout_reminders(factory):
    from hotel.models.entities import SystemSetting
    from hotel.models.common import hotel_local_time
    from datetime import time
    now=hotel_local_time(utc_now())
    with factory() as db:
        setting=db.get(SystemSetting,'checkout_time')
        try: cutoff=time.fromisoformat(setting.value if setting else '12:00')
        except ValueError: cutoff=time(12)
        if now.hour*60+now.minute < max(0,cutoff.hour*60+cutoff.minute-120):return
        for bid in db.scalars(select(Booking.id).where(Booking.status=='checked_in',Booking.checkout_date==now.date())).all():
            key=f'checkout-remind:{bid}:{now.date().isoformat()}'
            try:
                with db.begin_nested():
                    conn=db.connection()
                    if conn.scalar(select(Notification.id).where(Notification.event_key==key+':staff')) is not None:continue
                    _emit(conn,_booking_info(conn,bid),key,'Nhắc trả phòng',f'Đến lịch trả phòng hôm nay trước {cutoff:%H:%M}. Vui lòng kiểm tra dịch vụ và hóa đơn.',email=False)
            except IntegrityError:continue
        db.commit()


def deliver_one(factory, now=None, transport=None):
    now=now or utc_now(); transport=transport or mailer.send_email_with_attachment
    eligible=or_(and_(EmailQueue.status=='pending',EmailQueue.next_attempt<=now),and_(EmailQueue.status=='sending',EmailQueue.lease_until<=now))
    token=str(uuid4())
    with factory() as db:
        db.execute(update(EmailQueue).where(eligible,EmailQueue.attempts>=MAX_ATTEMPTS).values(status='failed',lease_token=None,lease_until=None,last_error='RetryLimit'))
        db.commit()
        mid=db.scalar(select(EmailQueue.id).where(eligible,EmailQueue.attempts<MAX_ATTEMPTS).order_by(EmailQueue.id).limit(1))
        if mid is None:return False
        changed=db.execute(update(EmailQueue).where(EmailQueue.id==mid,eligible,EmailQueue.attempts<MAX_ATTEMPTS).values(status='sending',lease_token=token,lease_until=now+timedelta(minutes=5),attempts=EmailQueue.attempts+1)).rowcount
        db.commit()
        if not changed:return False
        row=db.get(EmailQueue,mid)
        payload=(row.recipient,row.subject,row.body,row.attachment,row.filename); attempts=row.attempts
        if row.event_key.startswith('remind:'):
            _,bid,day,_=row.event_key.split(':')
            b=db.get(Booking,int(bid))
            if not b or b.status!='confirmed' or b.checkin_date!=date.fromisoformat(day) or b.checkin_date<=hotel_today():
                db.execute(update(EmailQueue).where(EmailQueue.id==mid,EmailQueue.lease_token==token).values(status='skipped',lease_token=None,lease_until=None,last_error='ScheduleChanged'));db.commit();return True
    try:
        transport(*payload)
        values={'status':'sent','sent_at':utc_now(),'last_error':'','attachment':None}
    except Exception as exc:
        # Do not persist SMTP exception details that may expose credentials.
        values={'status':'failed' if attempts>=MAX_ATTEMPTS else 'pending','last_error':type(exc).__name__, 'next_attempt':now+timedelta(minutes=min(60,2**attempts))}
    with factory() as db:
        db.execute(update(EmailQueue).where(EmailQueue.id==mid,EmailQueue.lease_token==token).values(**values,lease_token=None,lease_until=None));db.commit()
    return True

def run_worker(factory, stop):
    import logging
    log=logging.getLogger(__name__)
    while not stop.is_set():
        try:
            from hotel.services.operations_p1 import sweep
            sweep(factory)
            due_reminders(factory)
            checkout_reminders(factory)
            for _ in range(10):
                if stop.is_set() or not deliver_one(factory):break
        except Exception:
            log.warning('Không thể xử lý hàng đợi thông báo; sẽ thử lại.')
        stop.wait(30)
