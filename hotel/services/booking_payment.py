"""N4/N5 shared online prepayment. No fake gateway or automatic receipt."""
from datetime import timedelta
from decimal import Decimal
from sqlalchemy import select
from hotel.models.entities import (Booking, Room, BookingPaymentRequest, BookingDeposit,
                                  SystemSetting, User)
from hotel.models.common import utc_now
from hotel.services import business, vnpay


def create_request(db, booking):
    total = business.room_charge(booking)
    settings = {k: db.get(SystemSetting, k) for k in ('bank_name','bank_account','bank_holder')}
    values = {k: s.value if s else '' for k, s in settings.items()}
    row = BookingPaymentRequest(booking_id=booking.id, room_amount=total,
                                discount=Decimal('0'), amount=total, method='vnpay', **values)
    if row.amount == 0:
        row.status = 'verified'
        row.verified_at = utc_now()
        booking.status = 'confirmed'
    db.add(row)
    return row


def unresolved(row):
    return bool(row and (row.status=='submitted' or (row.method=='vnpay' and row.reference
                and row.status in ('awaiting','rejected')
                and not (row.status=='rejected' and row.review_note.startswith('VNPay xác nhận giao dịch lỗi.')))))


def state(booking, row):
    if row.status in ('late_received','late_refunded'):
        return row.status
    if unresolved(row):
        return 'submitted'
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
            'submitted': row.status == 'submitted',
            'vnpay_configured': vnpay.is_configured()}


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
    raise ValueError('Đặt phòng online chỉ hỗ trợ thanh toán trực tuyến qua VNPay; không hỗ trợ thanh toán trực tiếp tại quầy hoặc chuyển khoản thủ công.')


def _resolve_recorder_id(db, booking, actor):
    if actor:
        return int(actor)
    if booking.customer and booking.customer.user_id:
        return int(booking.customer.user_id)
    staff = db.scalar(
        select(User.id).where(User.role.in_(('admin', 'receptionist')), User.active.is_(True))
        .order_by(User.id).limit(1)
    )
    if not staff:
        raise ValueError('Không tìm thấy tài khoản quản trị để ghi nhận giao dịch VNPay.')
    return int(staff)


def prepare_vnpay(db, b, row, return_url, actor=None):
    if (state(b, row) not in ('awaiting', 'rejected') or b.status != 'pending'
        or (row.status=='rejected' and row.reference and not row.review_note.startswith('VNPay xác nhận giao dịch lỗi.'))):
        raise ValueError('Đơn không còn chờ thanh toán hoặc đã hết hạn.')
    expire_at = b.created_at + timedelta(minutes=business.BOOKING_HOLD_MINUTES)
    url, txn_ref = vnpay.build_payment_url(b.code, row.amount, return_url, expire_at_utc=expire_at)
    row.method = 'vnpay'
    row.status = 'submitted'
    row.reference = txn_ref
    row.submitted_at = utc_now()
    row.review_note = ''
    business.log_event(db, actor, 'booking.payment.vnpay_init', f'{b.code}: {txn_ref}')
    db.commit()
    return {'url': url, 'txn_ref': txn_ref, 'snapshot': snapshot(b, row)}


def confirm_vnpay(db, b, row, params, actor=None):
    verified = vnpay.verify_return_params(params)
    return _apply_verified(db,b,row,verified,actor)


def _apply_verified(db,b,row,verified,actor=None):
    txn_ref=verified['txn_ref']
    if verified['amount'] != row.amount:
        raise ValueError('Số tiền VNPay trả về không khớp số tiền cần thanh toán.')
    if not row.reference or txn_ref != row.reference:
        # Historical receipts stored the bank number instead of original reference.
        # Do not record anything on legacy callbacks without the exact issued reference.
        raise ValueError('Mã tham chiếu VNPay không khớp giao dịch đã phát hành.')

    txn_no = verified['transaction_no']
    if row.status in ('verified','late_received','late_refunded'):
        if verified['success'] and txn_no and row.verified_reference == f'vnpay:{txn_no}':
            return snapshot(b, row)
        raise ValueError('Đơn đặt phòng đã được xác nhận thanh toán trước đó.')

    if row.status not in ('awaiting','submitted','rejected') or row.method!='vnpay':
        raise ValueError('Không có giao dịch VNPay đang chờ.')
    if not verified['success']:
        # Only a signed terminal callback failure unlocks a new attempt.
        if row.status=='rejected' and not unresolved(row) and not verified.get('definitive_failure'):
            return snapshot(b,row)
        row.status = 'rejected' if verified.get('definitive_failure') else 'submitted'
        row.review_note = ('VNPay xác nhận giao dịch lỗi. Có thể thử lại nếu còn giữ phòng.' if row.status=='rejected'
                           else 'Chưa có kết quả xác định từ ngân hàng. Không thanh toán lại.')
        business.log_event(db,actor,'booking.payment.vnpay_return',f'{b.code}: {verified["transaction_status"]}')
        db.commit()
        return snapshot(b,row)

    if verified['amount'] != row.amount:
        raise ValueError('Số tiền VNPay trả về không khớp số tiền cần thanh toán.')
    if not txn_no or len(txn_no) > 100:
        raise ValueError('Thiếu mã giao dịch VNPay (vnp_TransactionNo).')

    key = f'vnpay:{txn_no}'
    from hotel.models.entities import ServicePayment
    if db.scalar(select(ServicePayment.order_id).where(ServicePayment.gateway_key==key)) is not None:
        raise ValueError('Mã giao dịch đã được ghi nhận cho dịch vụ.')
    if (
        db.scalar(select(BookingPaymentRequest.booking_id).where(BookingPaymentRequest.verified_reference == key)) is not None
        or db.scalar(select(BookingDeposit.id).where(BookingDeposit.method == 'vnpay', BookingDeposit.reference == txn_no)) is not None
    ):
        raise ValueError('Mã giao dịch VNPay đã được ghi nhận.')

    vnpay.claim_transaction(db,key,txn_ref)
    recorder_id = _resolve_recorder_id(db, b, actor)
    bank_label = verified['bank_code'] or 'Sandbox'
    is_expired_or_inactive = business.booking_hold_expired(b) or b.status != 'pending'
    has_conflict = any(
        (
            (room := db.get(Room, rid)) is None
            or not room.active
            or db.scalar(
                business.conflicting_query(rid, b.checkin_date, b.checkout_date)
                .where(Booking.id != b.id).limit(1)
            ) is not None
        )
        for rid in business.assigned_room_ids(b)
    )
    if is_expired_or_inactive or has_conflict:
        dep = BookingDeposit(
            booking_id=b.id,
            amount=verified['amount'],
            method='vnpay',
            reference=txn_no,
            status='paid',
            recorded_by=recorder_id,
            notes=f'VNPay ({bank_label}) trả về sau khi hết hạn giữ chỗ; liên hệ lễ tân để xử lý',
        )
        db.add(dep)
        db.flush()
        if b.status == 'pending':
            b.status = 'cancelled'
        row.status = 'late_received'
        row.method = 'vnpay'
        row.verified_reference = key
        row.verified_at = utc_now()
        row.deposit_id = dep.id
        row.review_note = 'Thanh toán VNPay đến muộn sau khi hết hạn giữ chỗ; vui lòng liên hệ lễ tân để xử lý.'
        business.log_event(db, actor, 'booking.payment.vnpay_late', f'{b.code}: {txn_no}')
        db.commit()
        return snapshot(b, row)

    from hotel.services import finance
    deposit = finance.record_deposit(
        db,
        b,
        row.amount,
        'vnpay',
        txn_no,
        recorder_id,
        f'Thanh toán trước tiền phòng qua VNPay ({bank_label})',
        online_verification=True,
        commit=False,
    )
    row.status = 'verified'
    row.method = 'vnpay'
    row.verified_reference = key
    row.verified_at = utc_now()
    row.deposit_id = deposit.id
    row.review_note = ''
    business.log_event(db, actor, 'booking.payment.vnpay_verified', f'{b.code}: {txn_no}')
    db.commit()
    return snapshot(b, row)


def review(db, b, row, actor, approve, received_amount=None, verified_reference='', note=''):
    user = db.get(User, actor)
    if not user or user.role not in ('admin','receptionist') or not user.active:
        raise PermissionError('Chỉ nhân viên được đối soát.')
    if row.method=='vnpay':
        raise ValueError('VNPay chỉ xác nhận bằng phản hồi có chữ ký ngân hàng, không xác nhận hoặc từ chối thủ công.')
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
        dep = BookingDeposit(booking_id=b.id, amount=amount, method=row.method, reference=ref, status='paid', recorded_by=actor, notes='Khoản chuyển đến sau khi hết hạn; xử lý ngoài hệ thống')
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
