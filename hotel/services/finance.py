"""Nghiệp vụ tài chính nâng cao: Đặt cọc, Hoàn tiền, Báo cáo tài chính toàn diện."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hotel.models.entities import (AuditLog, Booking, BookingDeposit, Customer,
                                   HotelService, Invoice, Payment, Refund, Room,
                                   RoomType, ServiceUsage, User)
from hotel.models.common import utc_now, hotel_date_bounds, hotel_local_time
from hotel.services.business import log_event, money, room_charge


def booking_deposits_total(booking: Booking) -> Decimal:
    """Tổng tiền đã thu ban đầu, kể cả khoản sau đó đã hoàn; trừ hoàn tiền riêng."""
    if not booking or not booking.deposits:
        return Decimal('0')
    return sum((d.amount for d in booking.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0'))


def booking_payments_total(booking: Booking) -> Decimal:
    """Tổng tiền đã thanh toán cho hóa đơn của đơn đặt phòng."""
    if not booking or not booking.invoice or not booking.invoice.payments:
        return Decimal('0')
    return sum((p.amount for p in booking.invoice.payments), Decimal('0'))


def booking_refunds_total(booking: Booking) -> Decimal:
    """Tổng tiền đã hoàn lại cho khách hàng của đơn đặt phòng."""
    if not booking or not booking.refunds:
        return Decimal('0')
    return sum((r.amount for r in booking.refunds if r.status == 'completed'), Decimal('0'))


def booking_total_collected(booking: Booking) -> Decimal:
    """Tổng số tiền thực tế khách đã đóng (cọc + thanh toán)."""
    return booking_deposits_total(booking) + booking_payments_total(booking)


def booking_net_paid(booking: Booking) -> Decimal:
    """Tổng tiền khách đã thanh toán trừ đi số tiền đã hoàn lại."""
    return max(Decimal('0'), booking_total_collected(booking) - booking_refunds_total(booking))


def calculate_suggested_deposit(booking: Booking, percentage: int = 100) -> Decimal:
    """Compatibility name: return the full remaining room prepayment."""
    from sqlalchemy.orm import object_session
    from hotel.services.business import room_prepayment_due
    db = object_session(booking)
    if db is None:
        return max(Decimal('0'), room_charge(booking) - booking_net_paid(booking))
    return room_prepayment_due(db, booking)


def record_deposit(db: Session, booking: Booking, amount: Decimal | str | float,
                   method: str, reference: str = '', actor_id: int | None = None,
                   notes: str = '', *, online_verification=False, commit=True) -> BookingDeposit:
    """Ghi nhận tiền đặt cọc cho đơn đặt phòng."""
    # Same room lock as create_booking prevents reviving a conflicting hold.
    room_id = booking.room_id
    from hotel.services.business import assigned_room_ids
    for rid in assigned_room_ids(booking):
        db.scalar(select(Room).where(Room.id == rid).with_for_update())
    booking = db.scalar(select(Booking).where(Booking.id == booking.id).with_for_update().execution_options(populate_existing=True))
    if not booking:
        raise ValueError('Không tìm thấy đơn đặt phòng.')
    if booking.status in ('checked_out', 'cancelled', 'no_show'):
        raise ValueError('Không thể nhận cọc cho đơn đã trả phòng hoặc đã hủy.')

    from hotel.services.business import booking_hold_expired, conflicting_query
    from hotel.models.entities import BookingPaymentRequest
    if booking_hold_expired(booking):
        raise ValueError('Đơn giữ phòng đã hết hạn. Không thể thu cọc.')
    request = db.get(BookingPaymentRequest, booking.id)
    if request and not online_verification:
        if request.status != 'verified':
            raise ValueError('Đơn online cần thanh toán qua VNPay; không thu tại quầy thay thế.')
        if method != 'bank_transfer':
            raise ValueError('Khoản tiền phòng bổ sung của đơn online phải thu qua ngân hàng.')
    if not online_verification and method == 'vnpay':
        raise ValueError('Chỉ cổng VNPay được ghi nhận giao dịch VNPay.')
    if booking.status == 'pending' and any(db.scalar(conflicting_query(rid, booking.checkin_date, booking.checkout_date).where(Booking.id != booking.id).limit(1)) is not None for rid in assigned_room_ids(booking)):
        raise ValueError('Phòng đã có đơn đặt trùng.')
    amount = money(amount)
    if amount <= 0:
        raise ValueError('Số tiền thanh toán phải lớn hơn 0.')

    from hotel.services.business import room_prepayment_due
    due = room_prepayment_due(db, booking)
    if due <= 0:
        raise ValueError('Đơn đã thanh toán đủ tiền phòng.')
    if amount != due:
        raise ValueError(f'Phải thu đúng toàn bộ tiền phòng còn thiếu: {due:,.0f} VND.')
    if method not in {'cash', 'bank_transfer', 'card_manual', 'vnpay'}:
        raise ValueError('Phương thức thanh toán không hợp lệ.')
    reference = str(reference or '').strip()
    if method in {'bank_transfer', 'card_manual'}:
        reference = reference.upper()
        if not 3 <= len(reference) <= 100:
            raise ValueError('Cần mã giao dịch ngân hàng/thẻ thực tế để đối chiếu.')
        if db.scalar(select(BookingDeposit.id).where(BookingDeposit.method == method,
                BookingDeposit.reference == reference).limit(1)) is not None:
            raise ValueError('Mã giao dịch này đã được ghi nhận.')

    deposit = BookingDeposit(
        booking_id=booking.id,
        amount=amount,
        method=method,
        reference=str(reference)[:100],
        status='paid',
        recorded_by=actor_id,
        notes=str(notes)[:500],
    )
    db.add(deposit)

    # Nếu đơn đang ở trạng thái pending (chờ xác nhận), nhận cọc sẽ tự động chuyển sang confirmed
    if booking.status == 'pending':
        booking.status = 'confirmed'
        log_event(db, actor_id, 'booking.status', f'{booking.code}: confirmed (sau khi thu đủ tiền phòng)')

    log_event(db, actor_id, 'deposit.record', f'Đơn {booking.code} - Thu tiền phòng {amount:,.0f} VND ({method})')
    db.flush()
    if commit:
        db.commit()
        db.refresh(deposit)
    return deposit


def suggest_cancellation_refund(booking: Booking) -> dict:
    """Chính sách hiện tại: không áp dụng hoàn tiền / hoàn cọc khi hủy phòng hoặc không đến."""
    from hotel.models.common import hotel_today
    days_ahead = (booking.checkin_date - hotel_today()).days
    return {
        'suggested_amount': Decimal('0'),
        'refundable_limit': Decimal('0'),
        'policy': 'Khách sạn không áp dụng hoàn tiền / hoàn cọc khi hủy phòng hoặc không đến.',
        'days_ahead': days_ahead,
    }


def record_refund(db: Session, booking: Booking, amount: Decimal | str | float,
                  method: str, reason: str = '', actor_id: int | None = None,
                  deposit_id: int | None = None, invoice_id: int | None = None) -> Refund:
    """Chức năng hoàn tiền trong ứng dụng đã được tắt."""
    raise ValueError('Hệ thống hiện không áp dụng chức năng hoàn tiền.')


def comprehensive_financial_report(db: Session, date_from: date, date_to: date) -> dict:
    """Thống kê & Báo cáo tài chính toàn diện cho Quản lý / Admin:
    - Doanh thu hóa đơn (Payments)
    - Tiền cọc thu được (Deposits)
    - Tiền hoàn lại cho khách (Refunds)
    - Doanh thu thuần (Net Revenue)
    - Công nợ chưa thanh toán (Due)
    - Cơ cấu theo phương thức thanh toán
    - Cơ cấu theo loại phòng & dịch vụ
    - Danh sách giao dịch chi tiết
    """
    if date_from > date_to:
        raise ValueError('Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.')

    d1_utc, d2_utc = hotel_date_bounds(date_from, date_to)

    # 1. Các khoản thanh toán hóa đơn
    payments = db.scalars(
        select(Payment)
        .where(Payment.created_at >= d1_utc,
               Payment.created_at < d2_utc)
        .order_by(Payment.created_at.desc())
    ).all()

    from hotel.services.service_payment import unposted
    from hotel.models.entities import ServicePayment
    # Receipts already transferred to invoice payments are excluded here.
    service_receipts=db.execute(unposted(db).where(ServicePayment.paid_at>=d1_utc, ServicePayment.paid_at<d2_utc)).all()
    # 2. Các khoản đặt cọc
    deposits = db.scalars(
        select(BookingDeposit)
        .where(BookingDeposit.created_at >= d1_utc,
               BookingDeposit.created_at < d2_utc)
        .order_by(BookingDeposit.created_at.desc())
    ).all()

    # 3. Các khoản hoàn tiền
    refunds = db.scalars(
        select(Refund)
        .where(Refund.created_at >= d1_utc,
               Refund.created_at < d2_utc)
        .order_by(Refund.created_at.desc())
    ).all()

    # 4. Các hóa đơn trong kỳ để tính công nợ và cơ cấu
    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.created_at >= d1_utc,
               Invoice.created_at < d2_utc)
    ).all()

    # Chart and headline totals use the same recognized cash events.
    daily = {}
    for records, sign in ((payments, 1),
                          ([d for d in deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')], 1),
                          ([r for r in refunds if r.status == 'completed'], -1)):
        for record in records:
            key = hotel_local_time(record.created_at).date().isoformat()
            daily[key] = daily.get(key, Decimal('0')) + sign * record.amount

    for receipt, order in service_receipts:
        key=hotel_local_time(receipt.paid_at).date().isoformat()
        daily[key]=daily.get(key,Decimal('0'))+receipt.amount
    # Tổng tiền
    payments_total = sum((p.amount for p in payments), Decimal('0')) + sum((p.amount for p,_ in service_receipts),Decimal('0'))
    deposits_total = sum((d.amount for d in deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0'))
    refunds_total = sum((r.amount for r in refunds if r.status == 'completed'), Decimal('0'))
    gross_revenue = payments_total + deposits_total
    net_revenue = gross_revenue - refunds_total

    # Tính công nợ hóa đơn trong kỳ
    total_invoice_amount = sum((inv.total_amount for inv in invoices), Decimal('0'))
    from hotel.services.business import invoice_due
    total_due = sum((invoice_due(inv) for inv in invoices), Decimal('0'))

    # Cơ cấu phương thức thanh toán
    method_labels = {'cash': 'Tiền mặt', 'bank_transfer': 'Chuyển khoản', 'card_manual': 'Thẻ tín dụng / ghi nợ', 'vnpay': 'VNPay'}
    methods_data = {k: {'name': label, 'payment': Decimal('0'), 'deposit': Decimal('0'), 'refund': Decimal('0'), 'net': Decimal('0')}
                    for k, label in method_labels.items()}

    for method in {p.method for p in payments} | {d.method for d in deposits} | {r.method for r in refunds}:
        if method not in methods_data:
            methods_data[method]={'name':f'Khác ({method})','payment':Decimal('0'),'deposit':Decimal('0'),'refund':Decimal('0'),'net':Decimal('0')}
    for p in payments:
        if p.method in methods_data:
            methods_data[p.method]['payment'] += p.amount
    for d in deposits:
        if d.method in methods_data and d.status in ('paid', 'applied', 'refunded', 'forfeited'):
            methods_data[d.method]['deposit'] += d.amount
    for r in refunds:
        if r.method in methods_data and r.status == 'completed':
            methods_data[r.method]['refund'] += r.amount

    for receipt,_ in service_receipts:
        m=methods_data.setdefault(receipt.method,{'name':method_labels.get(receipt.method,receipt.method),'payment':Decimal('0'),'deposit':Decimal('0'),'refund':Decimal('0'),'net':Decimal('0')})
        m['payment']+=receipt.amount
    for m in methods_data.values():
        m['net'] = (m['payment'] + m['deposit']) - m['refund']

    # Cơ cấu doanh thu theo Loại phòng
    room_type_revenue: dict[str, dict] = {}
    for inv in invoices:
        names={a.room.room_type.name for a in inv.booking.room_assignments if a.room and a.room.room_type} if inv.booking else set()
        rt_name = ('Đơn nhiều loại phòng' if len(names)>1 else next(iter(names)) if names else inv.booking.room.room_type.name if inv.booking and inv.booking.room and inv.booking.room.room_type else 'Khác')
        if rt_name not in room_type_revenue:
            room_type_revenue[rt_name] = {'count': 0, 'room_amount': Decimal('0'), 'services_amount': Decimal('0'), 'total': Decimal('0')}
        room_type_revenue[rt_name]['count'] += 1
        room_type_revenue[rt_name]['room_amount'] += inv.room_amount
        room_type_revenue[rt_name]['services_amount'] += inv.services_amount
        room_type_revenue[rt_name]['total'] += inv.total_amount

    # Danh sách giao dịch hợp nhất
    transactions = []
    for p in payments:
        transactions.append({
            'id': f"PAY-{p.id}",
            'type': 'Thanh toán',
            'code': p.invoice.booking.code if p.invoice and p.invoice.booking else '-',
            'customer': p.invoice.booking.customer.full_name if p.invoice and p.invoice.booking and p.invoice.booking.customer else '-',
            'amount': p.amount,
            'method': method_labels.get(p.method, p.method),
            'date': hotel_local_time(p.created_at).strftime('%Y-%m-%d %H:%M'),
            'reference': p.reference or '',
        })
    for d in deposits:
        if d.status not in ('paid','applied','refunded','forfeited'):continue
        transactions.append({
            'id': f"DEP-{d.id}",
            'type': 'Đặt cọc',
            'code': d.booking.code if d.booking else '-',
            'customer': d.booking.customer.full_name if d.booking and d.booking.customer else '-',
            'amount': d.amount,
            'method': method_labels.get(d.method, d.method),
            'date': hotel_local_time(d.created_at).strftime('%Y-%m-%d %H:%M'),
            'reference': f"Cọc ({d.status}) - {d.reference}",
        })

    for receipt,order in service_receipts:
        b=db.get(Booking,order.booking_id)
        transactions.append(dict(id=f'DV-{order.id}',type='Thanh toán dịch vụ',code=b.code,customer=b.customer.full_name,amount=receipt.amount,method=method_labels.get(receipt.method,receipt.method),date=hotel_local_time(receipt.paid_at).strftime('%Y-%m-%d %H:%M'),reference=receipt.reference or ''))
    transactions.sort(key=lambda x: x['date'], reverse=True)

    # 5. Thống kê vận hành & dịch vụ phổ biến trong kỳ
    created_bookings = db.scalars(
        select(Booking)
        .where(Booking.created_at >= d1_utc,
               Booking.created_at < d2_utc)
    ).all()
    total_bookings = len(created_bookings)
    cancelled_bookings = sum(b.status == 'cancelled' for b in created_bookings)
    cancellation_rate = round(cancelled_bookings / total_bookings * 100, 1) if total_bookings else 0.0
    checkins_count = db.scalar(
        select(func.count(Booking.id))
        .where(Booking.checked_in_at >= d1_utc, Booking.checked_in_at < d2_utc)
    ) or 0
    checkouts_count = db.scalar(
        select(func.count(Booking.id))
        .where(Booking.checked_out_at >= d1_utc, Booking.checked_out_at < d2_utc)
    ) or 0
    customer_ids = {b.customer_id for b in created_bookings}
    returning_ids = set(db.scalars(
        select(Booking.customer_id)
        .where(Booking.customer_id.in_(customer_ids), Booking.created_at < d1_utc)
        .distinct()
    ).all()) if customer_ids else set()
    returning_customers = len(returning_ids)
    new_customers = len(customer_ids) - returning_customers

    service_rows = db.execute(
        select(
            HotelService.name,
            func.sum(ServiceUsage.quantity),
            func.sum(ServiceUsage.quantity * ServiceUsage.unit_price),
        )
        .join(ServiceUsage, ServiceUsage.service_id == HotelService.id)
        .where(ServiceUsage.created_at >= d1_utc, ServiceUsage.created_at < d2_utc)
        .group_by(HotelService.id, HotelService.name)
        .order_by(func.sum(ServiceUsage.quantity * ServiceUsage.unit_price).desc(), HotelService.name)
    ).all()
    top_services = [
        {'name': r[0], 'quantity': int(r[1] or 0), 'amount': Decimal(r[2] or 0)}
        for r in service_rows
    ]

    return {
        'daily_net': daily,
        'date_from': date_from,
        'date_to': date_to,
        'payments_count': len(payments)+len(service_receipts),
        'payments_total': payments_total,
        'deposits_count': sum(d.status in ('paid', 'applied', 'refunded', 'forfeited') for d in deposits),
        'deposits_total': deposits_total,
        'refunds_count': sum(r.status == 'completed' for r in refunds),
        'refunds_total': refunds_total,
        'gross_revenue': gross_revenue,
        'net_revenue': net_revenue,
        'invoices_count': len(invoices),
        'total_invoice_amount': total_invoice_amount,
        'total_due': total_due,
        'methods': methods_data,
        'room_types': room_type_revenue,
        'transactions': transactions,
        'operations': {
            'total_bookings': total_bookings,
            'cancelled_bookings': cancelled_bookings,
            'cancellation_rate': cancellation_rate,
            'checkins_count': checkins_count,
            'checkouts_count': checkouts_count,
            'new_customers': new_customers,
            'returning_customers': returning_customers,
        },
        'top_services': top_services,
    }
