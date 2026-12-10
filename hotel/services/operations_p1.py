"""Shared P1 rules. Room/order writers acquire the existing parent locks first."""
from datetime import timedelta, timezone
from sqlalchemy import select
from hotel.models.common import utc_now, HOTEL_TZ, hotel_local_time
from hotel.models.entities import Room, RoomTurnover, ServiceDeadline, ServiceOrder, ServicePayment


def dirty(db, room_id):
    row = db.get(RoomTurnover, room_id)
    return bool(row and row.dirty)


def mark_dirty(db, room_id):
    db.scalar(select(Room.id).where(Room.id == room_id).with_for_update())
    row = db.get(RoomTurnover, room_id)
    if row is None:
        db.add(RoomTurnover(room_id=room_id, dirty=True))
    else:
        row.dirty = True; row.changed_at = utc_now()


def mark_ready(db, room_id, actor_id):
    from hotel.services.business import occupied_room_ids, log_event
    room = db.scalar(select(Room).where(Room.id == room_id).with_for_update())
    if not room or not room.active or room_id in occupied_room_ids(db):
        raise ValueError('Chỉ xác nhận dọn xong phòng đang hoạt động và không có khách.')
    row = db.get(RoomTurnover, room_id)
    if not row or not row.dirty:
        return
    row.dirty = False; row.changed_at = utc_now()
    log_event(db, actor_id, 'room.cleaned', room.number); db.commit()


def set_deadline(db, order):
    db.flush()
    expiry = utc_now() + timedelta(minutes=15)
    if order.scheduled_at:
        appointment = order.scheduled_at.replace(tzinfo=HOTEL_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        expiry = min(expiry, appointment)
    if expiry <= utc_now():
        raise ValueError('Giờ hẹn đã qua.')
    db.add(ServiceDeadline(order_id=order.id, expires_at=expiry))


def deadline(db, order):
    row = db.get(ServiceDeadline, order.id)
    return row.expires_at if row else None


def expired(db, order, payment=None):
    from hotel.services.service_payment import unresolved
    limit = deadline(db, order)
    if payment is None:
        payment = db.get(ServicePayment, order.id)
    return (order.status == 'confirmed' and limit is not None and limit <= utc_now()
            and not unresolved(payment) and not (payment and payment.state == 'paid'))


def deadline_label(db, order):
    limit = deadline(db, order)
    return hotel_local_time(limit).strftime('%d/%m/%Y %H:%M:%S') if limit else ''


def sweep(factory):
    """Expire only uncharged requests. One transaction per booking/order avoids lock inversion."""
    from hotel.services import service_orders
    from hotel.services.business import log_event
    from hotel.models.entities import HotelService
    with factory() as db:
        ids = db.scalars(select(ServiceDeadline.order_id).join(ServiceOrder, ServiceOrder.id == ServiceDeadline.order_id)
                         .where(ServiceDeadline.expires_at <= utc_now(), ServiceOrder.status == 'confirmed')).all()
    for oid in ids:
        with factory() as db:
            if db.get_bind().dialect.name == 'mysql':
                db.connection(execution_options={'isolation_level':'READ COMMITTED'})
            initial = db.get(ServiceOrder, oid)
            if not initial: continue
            service_orders.locked_booking(db, initial.booking_id)
            db.scalar(select(HotelService.id).where(HotelService.id == initial.service_id).with_for_update())
            order = db.scalar(select(ServiceOrder).where(ServiceOrder.id == oid).with_for_update().execution_options(populate_existing=True))
            payment = db.scalar(select(ServicePayment).where(ServicePayment.order_id == oid).with_for_update().execution_options(populate_existing=True))
            if order and expired(db, order, payment):
                order.status = 'cancelled'
                order.notes = (order.notes[:450] + ' · Hết hạn thanh toán').strip(' ·')
                log_event(db, None, 'service.payment_expired', str(oid)); db.commit()
