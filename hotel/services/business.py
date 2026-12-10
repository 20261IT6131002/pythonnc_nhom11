from __future__ import annotations
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from sqlalchemy import and_, or_, select, func
from sqlalchemy.orm import Session, joinedload
from hotel.models.entities import (Booking, BookingRoom, BookingNight, Room, RoomType, Customer, HotelService, ServiceUsage,
                                   Invoice, Payment, AuditLog, SystemSetting, utc_now)
from hotel.models.common import hotel_today
from hotel.models.rooms import RoomRate
from hotel.models.rooms import Amenity

ACTIVE_STATUSES = ('pending', 'confirmed', 'checked_in')
BOOKING_HOLD_MINUTES = 15

def money(value):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError('Số tiền không hợp lệ.')
    if not d.is_finite() or d < 0:
        raise ValueError('Số tiền không hợp lệ.')
    return d.quantize(Decimal('0.01'))

def dates_in_order(checkin, checkout):
    if not isinstance(checkin, date) or not isinstance(checkout, date) or checkin >= checkout:
        raise ValueError('Ngày trả phòng phải sau ngày nhận phòng.')
    if checkin < hotel_today():
        raise ValueError('Ngày nhận phòng không được trong quá khứ.')
    if (checkout-checkin).days>366:
        raise ValueError('Chỉ đặt phòng tối đa 366 đêm mỗi đơn.')

def booking_hold_expired(booking, now=None):
    if booking.status != 'pending':
        return False
    now = now or utc_now()
    return booking.created_at <= now - timedelta(minutes=BOOKING_HOLD_MINUTES)

def effective_booking_status(booking, now=None):
    return 'expired' if booking_hold_expired(booking, now) else booking.status

def active_booking_clause(now=None):
    now = now or utc_now()
    hold_cutoff = now - timedelta(minutes=BOOKING_HOLD_MINUTES)
    return or_(
        Booking.status.in_(('confirmed', 'checked_in')),
        and_(Booking.status == 'pending', Booking.created_at > hold_cutoff),
    )

def conflicting_query(room_id, checkin, checkout):
    return select(Booking.id).where(or_(Booking.room_id == room_id,
                                    Booking.room_assignments.any(BookingRoom.room_id == room_id)),
                                    active_booking_clause(),
                                    Booking.checkin_date < checkout, Booking.checkout_date > checkin)

def assigned_room_ids(booking):
    return sorted({a.room_id for a in booking.room_assignments} or {booking.room_id})


def assigned_room_numbers(booking):
    return ', '.join(a.room.number for a in booking.room_assignments) if booking.room_assignments else booking.room.number


def occupied_room_ids(db, exclude_booking_id=None):
    q = select(Booking).where(Booking.status == 'checked_in')
    if exclude_booking_id is not None:
        q = q.where(Booking.id != exclude_booking_id)
    return {rid for booking in db.scalars(q).all() for rid in assigned_room_ids(booking)}


def local_now():
    from hotel.models.common import HOTEL_TZ
    return datetime.now(HOTEL_TZ).replace(tzinfo=None)

def _configured_time(db, key, default):
    setting = db.get(SystemSetting, key)
    value = setting.value if setting else default
    try:
        return time.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'Cấu hình {key} không hợp lệ; cần dùng dạng HH:MM.') from exc

def validate_stay_schedule(db, booking, new_status, now=None, *, allow_early=False):
    now = now or local_now()
    if new_status == 'checked_in':
        if now.date() < booking.checkin_date:
            if not allow_early:
                raise ValueError('Chỉ được nhận phòng từ ngày đặt trở đi.')
            return True
        checkin_time = _configured_time(db, 'checkin_time', '14:00')
        if now.date() == booking.checkin_date and now.time() < checkin_time:
            if not allow_early:
                raise ValueError(f'Chỉ được nhận phòng từ {checkin_time.strftime("%H:%M")}.')
            return True
    elif new_status == 'checked_out':
        if now.date() < booking.checkout_date:
            if allow_early: return True
            raise ValueError('Chỉ được trả phòng từ ngày trả đã đặt trở đi.')
        checkout_time = _configured_time(db, 'checkout_time', '12:00')
        return (now.date() > booking.checkout_date or
                (now.date() == booking.checkout_date and now.time() > checkout_time))
    return False

def find_rooms(db: Session, checkin=None, checkout=None, room_type_id=None, guests=1,
               amenity_id=None):
    q = select(Room).join(RoomType).options(joinedload(Room.room_type)).where(Room.active.is_(True), RoomType.capacity >= guests).order_by(Room.number)
    if room_type_id:
        q = q.where(Room.room_type_id == room_type_id)
    if amenity_id:
        q = q.where(RoomType.amenities.any(Amenity.id == int(amenity_id)))
    rooms = db.scalars(q).all()
    if checkin and checkout:
        dates_in_order(checkin, checkout)
        rooms = [r for r in rooms if db.scalar(conflicting_query(r.id, checkin, checkout)) is None]
    return rooms


def nightly_rate(db: Session, room_type: RoomType, day: date) -> Decimal:
    """Resolve a dated seasonal override, then weekend override, then base price."""
    rates = db.scalars(select(RoomRate).where(RoomRate.room_type_id == room_type.id,
        RoomRate.start_date <= day, RoomRate.end_date >= day)).all()
    holiday = next((r for r in rates if r.rate_kind == 'holiday'), None)
    seasonal = next((r for r in rates if r.rate_kind == 'season'), None)
    weekend = next((r for r in rates if r.rate_kind == 'weekend'), None)
    weekday = next((r for r in rates if r.rate_kind == 'weekday'), None)
    chosen = holiday or seasonal or (weekend if day.weekday() >= 5 else weekday)
    return chosen.nightly_price if chosen else room_type.nightly_price


def booking_total_price(db: Session, room_type: RoomType, checkin: date, checkout: date) -> Decimal:
    total = Decimal('0.00')
    day = checkin
    while day < checkout:
        total += nightly_rate(db, room_type, day)
        day += timedelta(days=1)
    return total.quantize(Decimal('0.01'))

def room_charge(booking):
    """Legacy bookings fall back to their existing stored average; new ones use exact daily totals."""
    rows = booking.nightly_charges
    if rows:
        return sum((row.amount for row in rows), Decimal('0'))
    return booking.nightly_price * (booking.checkout_date - booking.checkin_date).days


def save_nightly_charges(db, booking, rooms, start, end, preserve=None):
    day = start
    values = []
    while day < end:
        amount = preserve[day] if preserve and day in preserve else sum((nightly_rate(db, room.room_type, day) for room in rooms), Decimal('0'))
        values.append(BookingNight(day=day, amount=amount))
        day += timedelta(days=1)
    booking.nightly_charges.clear()
    db.flush()
    booking.nightly_charges.extend(values)
    db.flush()
    booking.nightly_price = (sum((row.amount for row in values), Decimal('0')) / len(values)).quantize(Decimal('0.01'))


def log_event(db, actor_id, action, details=''):
    db.add(AuditLog(actor_id=actor_id, action=action, details=str(details)[:300]))

def create_booking(db: Session, *, name, phone, email, room_id, checkin, checkout, guests, notes='', status='pending', actor_id=None, customer_id=None, promotion_code='', expected_nightly_price=None, online_payment=False, expected_total=None):
    if str(promotion_code or '').strip():
        raise ValueError('GrandStay không áp dụng mã khuyến mãi.')
    dates_in_order(checkin, checkout)
    name, phone = str(name).strip(), str(phone).strip()
    if len(name) < 2 or not 8 <= len(phone) <= 20:
        raise ValueError('Tên hoặc số điện thoại chưa hợp lệ.')
    if guests < 1 or guests > 30:
        raise ValueError('Số khách không hợp lệ.')
    if status not in ('pending','confirmed'):
        raise ValueError('Trạng thái không hợp lệ.')
    # Trên MySQL, khóa dòng phòng để tuần tự hóa các đặt phòng cùng phòng.
    # Cần tất cả các nơi tạo đặt phòng đều sử dụng nghiệp vụ này.
    room = db.scalar(select(Room).where(Room.id == room_id).with_for_update())
    if room is None or not room.active:
        raise ValueError('Phòng không tồn tại hoặc đã ngừng hoạt động.')
    if expected_nightly_price is not None and money(expected_nightly_price) != money(booking_total_price(db, room.room_type, checkin, checkout) / (checkout - checkin).days):
        raise ValueError('Giá phòng đã thay đổi. Vui lòng nhận báo giá mới.')
    if guests > room.room_type.capacity:
        raise ValueError('Số khách vượt quá sức chứa của phòng.')
    if db.scalar(conflicting_query(room.id, checkin, checkout)) is not None:
        raise ValueError('Phòng đã có đơn đặt trùng khoảng thời gian này.')
    # Do not attach an anonymous booking to an existing profile just because
    # someone knows the other person's name and phone number.
    customer = db.get(Customer, int(customer_id)) if customer_id else None
    if customer_id and customer is None:
        raise ValueError('Hồ sơ khách được chọn không tồn tại.')
    if customer is None:
        customer = Customer(full_name=name, phone=phone, email=email.strip())
        db.add(customer)
        db.flush()
    nights = (checkout - checkin).days
    total_room_price = booking_total_price(db, room.room_type, checkin, checkout)
    if expected_total is not None and money(expected_total)!=total_room_price:
        raise ValueError('Giá phòng đã thay đổi. Vui lòng nhận báo giá mới.')
    average_nightly = (total_room_price / nights).quantize(Decimal('0.01'))
    booking = Booking(code='BK-'+uuid4().hex[:10].upper(), customer_id=customer.id, room_id=room.id,
        checkin_date=checkin, checkout_date=checkout, guests=guests, nightly_price=average_nightly,
        notes=notes.strip()[:1000], status='pending')
    db.add(booking)
    db.flush()
    db.add(BookingRoom(booking_id=booking.id, room_id=room.id,
                       guests=guests, nightly_price=average_nightly))
    save_nightly_charges(db, booking, [room], checkin, checkout)
    if online_payment:
        from hotel.services.booking_payment import create_request
        db.flush()
        create_request(db, booking)
    elif room_charge(booking) == 0:
        booking.status = 'confirmed'
    log_event(db, actor_id, 'booking.create', booking.code)
    db.commit()
    db.refresh(booking)
    return booking


def create_multi_room_booking(db: Session, *, name, phone, email, room_ids,
                              checkin, checkout, guests, notes='', status='confirmed',
                              actor_id=None, customer_id=None, promotion_code='', expected_nightly_price=None, online_payment=False, expected_total=None):
    if str(promotion_code or '').strip():
        raise ValueError('GrandStay không áp dụng mã khuyến mãi.')
    """Create one booking and reserve every selected room atomically."""
    dates_in_order(checkin, checkout)
    name, phone = str(name).strip(), str(phone).strip()
    if len(name) < 2 or not 8 <= len(phone) <= 20:
        raise ValueError('Tên hoặc số điện thoại chưa hợp lệ.')
    if status not in ('pending', 'confirmed'):
        raise ValueError('Trạng thái không hợp lệ.')
    try:
        guests = int(guests)
        ids = sorted({int(value) for value in room_ids})
    except (TypeError, ValueError) as exc:
        raise ValueError('Danh sách phòng hoặc số khách không hợp lệ.') from exc
    if not ids or len(ids) > 20 or guests < len(ids) or guests > 30:
        raise ValueError('Chọn 1–20 phòng và ít nhất 1 khách cho mỗi phòng.')
    # Lock all room rows in deterministic order, then validate and write in one transaction.
    rooms = []
    for room_id in ids:
        room = db.scalar(select(Room).where(Room.id == room_id).with_for_update())
        if room is None or not room.active:
            raise ValueError(f'Phòng ID {room_id} không tồn tại hoặc đã ngừng kinh doanh.')
        if db.scalar(conflicting_query(room.id, checkin, checkout)) is not None:
            raise ValueError(f'Phòng {room.number} đã có đơn trùng khoảng thời gian.')
        rooms.append(room)
    total_capacity = sum(room.room_type.capacity for room in rooms)
    if guests > total_capacity:
        raise ValueError(f'Tổng sức chứa các phòng đã chọn chỉ là {total_capacity} khách.')
    customer = db.get(Customer, int(customer_id)) if customer_id else None
    if customer_id and customer is None:
        raise ValueError('Hồ sơ khách được chọn không tồn tại.')
    if customer is None:
        customer = Customer(full_name=name, phone=phone, email=str(email).strip())
        db.add(customer)
        db.flush()
    nights = (checkout - checkin).days
    prices = [business_total / nights for business_total in
              (booking_total_price(db, room.room_type, checkin, checkout) for room in rooms)]
    room_guests, remaining = [], guests
    for index, room in enumerate(rooms):
        allocated = min(room.room_type.capacity, remaining - (len(rooms) - index - 1))
        if allocated < 1:
            raise ValueError('Mỗi phòng được đặt phải có ít nhất một khách.')
        room_guests.append(allocated)
        remaining -= allocated
    if remaining:
        raise ValueError('Sức chứa phòng không đủ số khách.')
    combined_nightly = sum(prices, Decimal('0')).quantize(Decimal('0.01'))
    booking = Booking(code='BK-' + uuid4().hex[:10].upper(), customer_id=customer.id,
        room_id=rooms[0].id, checkin_date=checkin, checkout_date=checkout, guests=guests,
        nightly_price=combined_nightly, notes=str(notes).strip()[:1000], status='pending')
    db.add(booking)
    db.flush()
    db.add_all([BookingRoom(booking_id=booking.id, room_id=room.id, guests=room_guest,
                            nightly_price=price.quantize(Decimal('0.01')))
                for room, room_guest, price in zip(rooms, room_guests, prices)])
    save_nightly_charges(db, booking, rooms, checkin, checkout)
    if expected_total is not None and money(expected_total)!=room_charge(booking):
        raise ValueError('Giá phòng đã thay đổi. Vui lòng nhận báo giá mới.')
    if expected_nightly_price is not None and money(expected_nightly_price) != booking.nightly_price:
        raise ValueError('Giá phòng đã thay đổi. Vui lòng nhận báo giá mới.')
    if online_payment:
        from hotel.services.booking_payment import create_request
        db.flush()
        create_request(db, booking)
    elif room_charge(booking) == 0:
        booking.status = 'confirmed'
    log_event(db, actor_id, 'booking.create_multi',
              f'{booking.code}: ' + ','.join(room.number for room in rooms))
    db.commit()
    db.refresh(booking)
    return booking

def change_booking_status(db, booking, new_status, actor_id, *, allow_early=False):
    transitions={'pending':{'confirmed','cancelled'}, 'confirmed':{'checked_in','cancelled','no_show'}, 'checked_in':{'checked_out'}, 'checked_out':set(), 'cancelled':set(), 'no_show':set()}
    from hotel.models.entities import BookingPaymentRequest
    # Recheck status under lock, including requests awaiting actual payment.
    booking = db.scalar(select(Booking).where(Booking.id == booking.id).with_for_update().execution_options(populate_existing=True))
    request = db.scalar(select(BookingPaymentRequest).where(BookingPaymentRequest.booking_id == booking.id).with_for_update())
    if request and new_status in ('confirmed', 'checked_in') and request.status != 'verified':
        raise ValueError('Chờ phản hồi VNPay trước khi xác nhận đặt phòng.')
    from hotel.services.booking_payment import unresolved
    if new_status == 'cancelled' and unresolved(request):
        raise ValueError('Đơn đã gửi đối soát; cần lễ tân xử lý khoản tiền trước khi hủy.')
    current_status = effective_booking_status(booking)
    if current_status == 'expired':
        if new_status != 'cancelled':
            raise ValueError('Yêu cầu giữ phòng đã hết hạn; không thể xác nhận hoặc nhận phòng.')
        booking.status = 'cancelled'
        log_event(db, actor_id, 'booking.status', f'{booking.code}: cancelled')
        db.commit()
        return
    if new_status not in transitions.get(current_status, set()):
        raise ValueError('Không được chuyển trạng thái theo yêu cầu.')
    if new_status in ('confirmed', 'checked_in'):
        due = room_prepayment_due(db, booking)
        if due > 0:
            raise ValueError(f'Phải thanh toán đủ 100% tiền phòng trước khi xác nhận/nhận phòng. Còn thiếu {due:,.0f} VND.')
    if new_status == 'checked_in':
        now = local_now()
        if not booking.checkin_date <= now.date() < booking.checkout_date:
            raise ValueError('Chỉ nhận phòng trong khoảng ngày lưu trú đã đặt. Cần đổi lịch trước nếu ngoài khoảng này.')
        if validate_stay_schedule(db, booking, new_status, now, allow_early=allow_early):
            apply_stay_fee(db, booking, 'early_checkin_fee', actor_id)
    if new_status == 'no_show' and local_now().date() < booking.checkin_date:
        raise ValueError('Chỉ đánh dấu khách không đến từ ngày nhận phòng trở đi.')
    if new_status == 'checked_out':
        if booking.invoice is None:
            raise ValueError('Cần lập hóa đơn và ghi nhận thanh toán trước khi trả phòng.')
        if invoice_due(booking.invoice) > 0:
            raise ValueError('Cần thanh toán đủ hóa đơn trước khi trả phòng.')
        booking.checked_out_at = utc_now()
    elif new_status == 'checked_in':
        booking.checked_in_at = utc_now()
    if new_status in ('cancelled','no_show'):
        from hotel.models.entities import BookingCancellation
        from hotel.services.finance import suggest_cancellation_refund, booking_refunds_total
        if db.get(BookingCancellation,booking.id) is None:
            policy=suggest_cancellation_refund(booking)
            db.add(BookingCancellation(booking_id=booking.id,refundable=policy['suggested_amount'],refunds_before=booking_refunds_total(booking),policy=policy['policy'],days_ahead=policy['days_ahead']))
    booking.status = new_status
    if new_status == 'checked_in':
        from hotel.services.stays import check_in
        check_in(db, booking, actor_id, at=booking.checked_in_at)
    elif new_status == 'checked_out':
        from hotel.services.stays import check_out
        check_out(db, booking, actor_id, at=booking.checked_out_at)
    details = f'{booking.code}: {new_status}'
    if new_status == 'checked_out':
        checkout_time = _configured_time(db, 'checkout_time', '12:00')
        now = local_now()
        if (now.date() > booking.checkout_date or
                (now.date() == booking.checkout_date and now.time() > checkout_time)):
            details += f' (trả trễ sau {checkout_time.strftime("%H:%M")})'
    log_event(db, actor_id, 'booking.status', details)
    db.commit()


def reschedule_booking(db: Session, booking: Booking, checkin: date, checkout: date,
                       actor_id: int | None = None):
    """Change dates under the same room-row lock used for booking creation."""
    booking = db.scalar(select(Booking).where(Booking.id == booking.id).with_for_update())
    if booking.status not in ('pending', 'confirmed', 'checked_in'):
        raise ValueError('Chỉ có thể đổi ngày đơn đang hiệu lực.')
    if effective_booking_status(booking) == 'expired':
        raise ValueError('Đơn giữ phòng đã hết hạn; không thể đổi ngày hoặc gia hạn.')
    if booking.status == 'checked_in':
        if checkin != booking.checkin_date:
            raise ValueError('Không thể đổi ngày nhận sau khi khách đã check-in.')
        if checkout <= checkin:
            raise ValueError('Ngày trả phòng phải sau ngày nhận phòng.')
        if checkout < booking.checkout_date:
            raise ValueError('Không thể rút ngắn ngày trả phòng sau khi đã nhận phòng (chỉ hỗ trợ gia hạn).')
        if checkout < hotel_today():
            raise ValueError('Ngày trả phòng không được trong quá khứ.')
    else:
        dates_in_order(checkin, checkout)
    if booking.invoice is not None:
        raise ValueError('Đơn đã chốt hóa đơn, không thể đổi ngày.')
    from hotel.models.entities import BookingPaymentRequest
    request = db.get(BookingPaymentRequest, booking.id)
    from hotel.services.booking_payment import unresolved
    if unresolved(request):
        raise ValueError('Chờ kết quả ngân hàng trước khi đổi ngày.')
    room_ids = assigned_room_ids(booking)
    rooms = []
    for room_id in room_ids:
        room = db.scalar(select(Room).where(Room.id == room_id).with_for_update())
        if room is None or not room.active:
            raise ValueError('Phòng của đơn không còn hoạt động.')
        rooms.append(room)
    if sum(row.room_type.capacity for row in rooms) < booking.guests:
        raise ValueError('Sức chứa các phòng hiện tại không còn phù hợp với số khách.')
    for room in rooms:
        conflict_start=max(checkin,hotel_today()) if booking.status=='checked_in' else checkin
        if conflict_start<checkout and db.scalar(conflicting_query(room.id, conflict_start, checkout).where(Booking.id != booking.id)):
            raise ValueError(f'Khoảng ngày mới bị trùng lịch phòng {room.number}.')
    nightly = sum((booking_total_price(db, room.room_type, checkin, checkout) /
                   (checkout - checkin).days for room in rooms), Decimal('0'))
    preserve = {row.day: row.amount for row in booking.nightly_charges}
    if not preserve:
        old_day = booking.checkin_date
        while old_day < booking.checkout_date:
            preserve[old_day] = booking.nightly_price
            old_day += timedelta(days=1)
    new_total = sum((preserve.get(checkin + timedelta(days=i),
        sum((nightly_rate(db, room.room_type, checkin + timedelta(days=i)) for room in rooms), Decimal('0')))
        for i in range((checkout-checkin).days)), Decimal('0'))
    from hotel.models.entities import BookingPromotion
    from hotel.services.finance import booking_net_paid
    promo = db.get(BookingPromotion, booking.id)
    new_net = new_total - (min(new_total, promo.discount_amount) if promo else Decimal('0'))
    if new_net < booking_net_paid(booking) and new_total < room_charge(booking):
        raise ValueError('Không giảm giá trị tiền phòng đã thanh toán. Khách có thể trả phòng sớm nhưng không được hoàn tiền.')
    booking.checkin_date, booking.checkout_date = checkin, checkout
    save_nightly_charges(db, booking, rooms, checkin, checkout, preserve)
    if booking.room_assignments:
        for assignment, room in zip(sorted(booking.room_assignments, key=lambda row: row.room_id), rooms):
            assignment.nightly_price = (booking_total_price(db, room.room_type, checkin, checkout) /
                                        (checkout - checkin).days).quantize(Decimal('0.01'))
    if request and request.status in ('awaiting', 'rejected'):
        from hotel.models.entities import BookingPromotion
        promotion = db.get(BookingPromotion, booking.id)
        request.room_amount = room_charge(booking)
        request.discount = min(request.room_amount, promotion.discount_amount) if promotion else Decimal('0')
        request.amount = request.room_amount - request.discount
        request.status = 'awaiting'
        request.reference = ''
    log_event(db, actor_id, 'booking.reschedule', f'{booking.code}: {checkin}–{checkout}')
    db.commit()
    return booking

def add_service_usage(db, booking, service, quantity, actor_id):
    from hotel.models.customer_services import ServiceDetails
    from hotel.services.service_orders import authorize_booking, locked_booking

    booking = locked_booking(db, booking.id)
    if authorize_booking(db, booking, actor_id).role != 'receptionist':
        raise PermissionError('Chỉ lễ tân được ghi nhận dịch vụ phát sinh.')
    service = db.scalar(select(HotelService).where(HotelService.id == service.id)
                        .with_for_update().execution_options(populate_existing=True))
    if service is None or not service.active or quantity < 1 or quantity > 1000:
        raise ValueError('Dịch vụ hoặc số lượng không hợp lệ.')
    details = db.scalar(select(ServiceDetails).where(ServiceDetails.service_id == service.id).with_for_update())
    if details and details.requires_schedule:
        raise ValueError('Dịch vụ có lịch hẹn cần tạo yêu cầu và xác nhận trước khi hoàn thành.')
    if booking.status != 'checked_in':
        raise ValueError('Chỉ thêm dịch vụ cho khách đã nhận phòng.')
    if booking.invoice is not None:
        raise ValueError('Hóa đơn đã chốt, không thể thêm dịch vụ.')
    db.add(ServiceUsage(booking_id=booking.id, service_id=service.id, quantity=quantity, unit_price=service.price))
    log_event(db, actor_id, 'service.usage', booking.code)
    db.commit()

def stay_fees(db,booking):
    from hotel.models.entities import BookingFee
    return db.scalars(select(BookingFee).where(BookingFee.booking_id==booking.id)).all()

def fee_amount(db,key):
    row=db.get(SystemSetting,key)
    return money(row.value or '0') if row else Decimal('0')

def apply_stay_fee(db,booking,kind,actor_id=None):
    from hotel.models.entities import BookingFee
    amount=fee_amount(db,kind)
    if not amount: return
    old=db.scalar(select(BookingFee).where(BookingFee.booking_id==booking.id,BookingFee.kind==kind).with_for_update())
    if old is None:
        db.add(BookingFee(booking_id=booking.id,kind=kind,amount=amount))
        db.flush()
        log_event(db,actor_id,'stay.fee',f'{booking.code}: {kind} {amount}')

def room_prepayment_due(db, booking):
    """Room price after promotion, excluding charges incurred during stay."""
    from hotel.models.entities import BookingPromotion
    from hotel.services.finance import booking_net_paid
    room = room_charge(booking)
    promo = db.get(BookingPromotion, booking.id)
    discount = min(room, promo.discount_amount) if promo else Decimal('0')
    return max(Decimal('0'), room - discount - booking_net_paid(booking))


def room_balance(db, booking):
    from hotel.models.entities import BookingPromotion
    from hotel.services.finance import booking_net_paid
    room = room_charge(booking)
    promo = db.get(BookingPromotion, booking.id)
    discount = min(room, promo.discount_amount) if promo else Decimal('0')
    paid = booking_net_paid(booking)
    fees=sum((fee.amount for fee in stay_fees(db,booking)),Decimal('0'))
    total = room - discount + fees
    return {'room_amount':room, 'discount':discount, 'fees':fees, 'total':total, 'paid':paid,
            'due':max(Decimal('0'),total-paid), 'excess':max(Decimal('0'),paid-total)}

def invoice_due(invoice):
    paid = sum((p.amount for p in invoice.payments), Decimal('0'))
    if invoice.booking and getattr(invoice.booking, 'deposits', None):
        paid += sum((d.amount for d in invoice.booking.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0'))
    if invoice.booking and getattr(invoice.booking, 'refunds', None):
        refunded = sum((r.amount for r in invoice.booking.refunds if r.status == 'completed'), Decimal('0'))
        paid = max(Decimal('0'), paid - refunded)
    return max(Decimal('0'), invoice.total_amount - paid)

def ensure_invoice(db,booking,actor_id=None):
    from hotel.models.customer_services import BookingPromotion, ServiceOrder
    from hotel.services.customers import snapshot_invoice_customer
    from hotel.services.service_orders import locked_booking

    booking = locked_booking(db, booking.id)
    if booking.status not in ('checked_in', 'checked_out'):
        raise ValueError('Chỉ lập hóa đơn cho khách đã nhận phòng.')
    existing = db.scalar(select(Invoice).where(Invoice.booking_id == booking.id).with_for_update())
    if existing is not None:
        return existing
    outstanding = db.scalar(select(ServiceOrder.id).where(ServiceOrder.booking_id == booking.id,
        ServiceOrder.status.in_(('pending', 'confirmed', 'paid', 'in_progress'))).limit(1).with_for_update())
    if outstanding:
        raise ValueError('Còn yêu cầu dịch vụ chưa hoàn thành hoặc hủy; cần xử lý trước khi chốt hóa đơn.')
    nights=(booking.checkout_date-booking.checkin_date).days
    base_room_amount=room_charge(booking)
    now=local_now()
    if booking.status=='checked_in' and (now.date()>booking.checkout_date or (now.date()==booking.checkout_date and now.time()>_configured_time(db,'checkout_time','12:00'))):
        apply_stay_fee(db,booking,'late_checkout_fee',actor_id)
    room_amount=base_room_amount + sum((fee.amount for fee in stay_fees(db,booking)),Decimal('0'))
    usages = db.scalars(select(ServiceUsage).where(ServiceUsage.booking_id == booking.id).with_for_update()).all()
    services_amount=sum((u.unit_price*u.quantity for u in usages), Decimal('0'))
    promotion = db.scalar(select(BookingPromotion).where(BookingPromotion.booking_id == booking.id).with_for_update())
    discount = min(base_room_amount, promotion.discount_amount) if promotion else Decimal('0')
    invoice=Invoice(booking_id=booking.id,room_amount=room_amount,services_amount=services_amount,total_amount=room_amount+services_amount-discount, discount_amount=discount)
    db.add(invoice)
    db.flush()
    customer = db.scalar(select(Customer).where(Customer.id == booking.customer_id).with_for_update())
    snapshot_invoice_customer(db, invoice, customer)
    # Transfer actual service receipts into invoice payments exactly once,
    # preserving the original collection timestamp for cash-flow reports.
    from hotel.services.service_payment import unposted
    for receipt, order in db.execute(unposted(db, booking.id).with_for_update()).all():
        if order.status != 'completed' or order.usage_id is None:
            raise ValueError('Cần hoàn thành dịch vụ đã thu tiền trước khi chốt hóa đơn.')
        payment=Payment(invoice_id=invoice.id, amount=receipt.amount, method=receipt.method,
                        reference=receipt.reference or f'DV-{order.id}', recorded_by=receipt.recorded_by,
                        created_at=receipt.paid_at)
        db.add(payment)
        db.info["service_receipt_transfer"]=True
        try: db.flush()
        finally: db.info.pop("service_receipt_transfer",None)
        receipt.invoice_payment_id=payment.id
    log_event(db, actor_id, 'invoice.create', booking.code)
    db.commit()
    db.refresh(invoice)
    return invoice

def record_payment(db, invoice, amount, method, reference, actor_id):
    # Khóa hóa đơn để tránh hai thao tác ghi nhận đồng thời vượt số tiền cần thu (MySQL/InnoDB).
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice.id).with_for_update())
    amount=money(amount)
    if amount <= 0 or amount > invoice_due(invoice):
        raise ValueError('Số tiền phải lớn hơn 0 và không vượt số tiền còn thiếu.')
    if method not in {'cash','bank_transfer','card_manual'}:
        raise ValueError('Phương thức thanh toán không hợp lệ.')
    payment = Payment(invoice_id=invoice.id, amount=amount, method=method, reference=str(reference)[:100], recorded_by=actor_id)
    db.add(payment)
    log_event(db,actor_id,'payment.record',f'{invoice.id} - {amount}')
    db.commit()
    return payment

def revenue_summary(db,date_from,date_to):
    if date_from>date_to:
        raise ValueError('Ngày bắt đầu phải trước ngày kết thúc.')
    payments=db.scalars(select(Payment).where(func.date(Payment.created_at)>=date_from.isoformat(),func.date(Payment.created_at)<=date_to.isoformat()).order_by(Payment.created_at.desc())).all()
    return payments,sum((p.amount for p in payments),Decimal('0'))
