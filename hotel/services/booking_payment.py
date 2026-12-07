"""N4/N5 shared online prepayment. No fake gateway or automatic receipt."""
from datetime import timedelta
from decimal import Decimal
from sqlalchemy import select
from hotel.models.entities import (Booking, Room, BookingPaymentRequest, BookingDeposit,
                                  SystemSetting, User)
from hotel.models.common import utc_now
from hotel.services import business


def create_request(db, booking, discount):
    total = business.room_charge(booking)
    settings = {k: db.get(SystemSetting, k) for k in ('bank_name','bank_account','bank_holder')}
    values = {k: s.value if s else '' for k, s in settings.items()}
    row = BookingPaymentRequest(booking_id=booking.id, room_amount=total,
                                discount=discount, amount=total-discount, **values)
    if row.amount == 0:
        row.status = 'verified'
        row.verified_at = utc_now()
        booking.status = 'confirmed'
    db.add(row)
    return row


def state(booking, row):
    if row.status in ('late_received','late_refunded'):
        return row.status
    if booking.status == 'cancelled':
        return 'cancelled'
    if row.status == 'verified':
        return 'verified'
    if business.booking_hold_expired(booking):
        return 'expired'
    return row.status


def snapshot(booking, row):
    seconds = max(0, int(((booking.created_at + timedelta(minutes=business.BOOKING_HOLD_MINUTES)) - utc_now()).total_seconds()))
    from sqlalchemy.orm import object_session
    db = object_session(booking)
    balance = business.room_balance(db, booking) if db is not None else None
    return {'current_total':str(balance['total']) if balance else str(row.amount), 'net_paid':str(balance['paid']) if balance else '0',
            'balance_due':str(balance['due']) if balance else '0','excess':str(balance['excess']) if balance else '0',
            'booking_id': booking.id, 'code': booking.code, 'room': business.assigned_room_numbers(booking),
            'checkin': str(booking.checkin_date), 'checkout': str(booking.checkout_date),
            'guests': booking.guests, 'amount': str(row.amount), 'room_amount': str(row.room_amount),
            'discount': str(row.discount), 'state': state(booking, row), 'booking_status': business.effective_booking_status(booking),
            'seconds': seconds, 'method': row.method, 'reference': row.reference,
            'bank_name': row.bank_name, 'bank_account': row.bank_account, 'bank_holder': row.bank_holder,
            'review_note': row.review_note, 'deposit_id': row.deposit_id,
            'submitted': row.status == 'submitted'}


def lock(db, booking_id):
    # Serialize with room reservation; read fresh rows after acquiring locks.
    room_id = db.scalar(select(Booking.room_id).where(Booking.id == booking_id))
    if room_id is None:
        raise ValueError('Không tìm thấy đơn đặt phòng.')
    from hotel.models.entities import BookingRoom
    ids = set(db.scalars(select(BookingRoom.room_id).where(BookingRoom.booking_id == booking_id)).all()) or {room_id}
    for rid in sorted(ids):
        db.scalar(select(Room).where(Room.id == rid).with_for_update())
    b = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update().execution_options(populate_existing=True))
    row = db.scalar(select(BookingPaymentRequest).where(BookingPaymentRequest.booking_id == booking_id).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise ValueError('Đơn này không thuộc luồng thanh toán online.')
    return b, row


def submit(db, b, row, method, reference, actor):
    late_report = state(b,row)=='expired' and row.status in ('awaiting','rejected') and method=='bank_transfer'
    if (state(b, row) not in ('awaiting','rejected') and not late_report) or b.status != 'pending':
        raise ValueError('Đơn không còn chờ thanh toán hoặc đã gửi yêu cầu đối soát.')
    if method not in ('bank_transfer','cash'):
        raise ValueError('Phương thức không hợp lệ.')
    reference = str(reference).strip().upper()
    if method == 'bank_transfer':
        if not all((row.bank_name, row.bank_account, row.bank_holder)):
            raise ValueError('Khách sạn chưa cấu hình tài khoản chuyển khoản. Vui lòng liên hệ lễ tân.')
        if not 3 <= len(reference) <= 100:
            raise ValueError('Nhập mã giao dịch thực tế (3–100 ký tự).')
    else:
        reference = ''
    row.method, row.reference, row.status = method, reference, 'submitted'
    row.submitted_at, row.review_note = utc_now(), ''
    business.log_event(db, actor, 'booking.payment.submit', b.code)
    db.commit()
    return snapshot(b,row)


def review(db, b, row, actor, approve, received_amount=None, verified_reference='', note=''):
    user = db.get(User, actor)
    if not user or user.role not in ('admin','receptionist') or not user.active:
        raise PermissionError('Chỉ nhân viên được đối soát.')
    if state(b,row) == 'verified' and approve:
        return snapshot(b,row)
    if not approve and state(b,row) == 'expired' and row.status == 'submitted':
        if not str(note).strip():
            raise ValueError('Ghi chú kết quả đối soát/ xử lý khoản tiền đến muộn.')
        row.status, row.review_note, row.verified_by = 'rejected', str(note).strip()[:500], actor
        business.log_event(db,actor,'booking.payment.expired_review',b.code + ': ' + row.review_note)
        db.commit()
        return snapshot(b,row)
    if approve and state(b,row) == 'expired' and row.status == 'submitted' and row.method == 'bank_transfer':
        amount = business.money(received_amount)
        ref = str(verified_reference).strip().upper()
        if amount <= 0 or ref != row.reference or not 3 <= len(ref) <= 100 or not str(note).strip():
            raise ValueError('Đơn hết hạn: nhập số tiền thực nhận, mã giao dịch khớp và ghi chú xử lý.')
        key = row.method + ':' + ref
        if db.scalar(select(BookingPaymentRequest.booking_id).where(BookingPaymentRequest.verified_reference == key)) is not None or db.scalar(select(BookingDeposit.id).where(BookingDeposit.method == row.method, BookingDeposit.reference == ref)) is not None:
            raise ValueError('Mã giao dịch đã được ghi nhận.')
        dep = BookingDeposit(booking_id=b.id, amount=amount, method=row.method, reference=ref, status='paid', recorded_by=actor, notes='Khoản chuyển đến sau khi hết hạn; cần hoàn tiền')
        db.add(dep); db.flush()
        b.status = 'cancelled'
        row.status, row.verified_reference, row.verified_by = 'late_received', key, actor
        row.verified_at, row.deposit_id, row.review_note = utc_now(), dep.id, str(note).strip()[:500]
        business.log_event(db,actor,'booking.payment.late_received',b.code)
        db.commit()
        return snapshot(b,row)
    if state(b,row) != 'submitted' or b.status != 'pending':
        raise ValueError('Đơn đã hết hạn hoặc không còn chờ đối soát. Nếu đã nhận tiền, cần xử lý riêng với khách; không tự xác nhận đơn.')
    if not approve:
        if not str(note).strip():
            raise ValueError('Cần ghi rõ lý do từ chối.')
        row.status, row.review_note = 'rejected', str(note).strip()[:500]
        row.verified_by = actor
        business.log_event(db, actor, 'booking.payment.reject', b.code)
        db.commit()
        return snapshot(b,row)
    if business.money(received_amount) != row.amount:
        raise ValueError('Số tiền thực nhận phải đúng số tiền cần thanh toán.')
    ref = str(verified_reference).strip().upper()
    if not 3 <= len(ref) <= 100:
        raise ValueError('Cần mã giao dịch/phiếu thu thực tế.')
    if row.method == 'bank_transfer' and ref != row.reference:
        raise ValueError('Mã giao dịch đối soát không khớp mã khách đã gửi.')
    key = row.method + ':' + ref
    if db.scalar(select(BookingPaymentRequest.booking_id).where(BookingPaymentRequest.verified_reference == key)) is not None or db.scalar(select(BookingDeposit.id).where(BookingDeposit.method == row.method, BookingDeposit.reference == ref)) is not None:
        raise ValueError('Mã giao dịch đã được ghi nhận.')
    for rid in business.assigned_room_ids(b):
        room = db.get(Room, rid)
        if not room or not room.active or db.scalar(business.conflicting_query(rid,b.checkin_date,b.checkout_date).where(Booking.id != b.id).limit(1)) is not None:
            raise ValueError('Có phòng không còn khả dụng. Không xác nhận thanh toán vào đơn này.')
    from hotel.services import finance
    deposit = finance.record_deposit(db,b,row.amount,row.method,ref,actor,
                                     'Thanh toán trước tiền phòng online', online_verification=True, commit=False)
    row.status, row.verified_reference, row.verified_by = 'verified', key, actor
    row.verified_at, row.deposit_id, row.review_note = utc_now(), deposit.id, ''
    business.log_event(db, actor, 'booking.payment.verify', b.code)
    db.commit()
    return snapshot(b,row)
