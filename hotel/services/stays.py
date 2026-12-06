"""Stay lifecycle operations; room moves append history instead of overwriting it."""
from datetime import date
from sqlalchemy import select
from hotel.models.entities import Booking, BookingRoom, Room, Stay, StayRoom
from hotel.services.business import active_booking_clause, conflicting_query, log_event
from hotel.models.common import utc_now


def check_in(db, booking: Booking, actor_id: int | None, at=None) -> Stay:
    booking = db.scalar(select(Booking).where(Booking.id == booking.id).with_for_update())
    stay = db.scalar(select(Stay).where(Stay.booking_id == booking.id).with_for_update())
    if stay:
        if stay.status != 'in_house':
            raise ValueError('Lượt lưu trú của đơn này đã kết thúc.')
        return stay
    if booking.status != 'checked_in':
        raise ValueError('Đơn phải ở trạng thái checked_in trước khi tạo lưu trú.')
    room = db.scalar(select(Room).where(Room.id == booking.room_id).with_for_update())
    if not room or not room.active:
        raise ValueError('Phòng không tồn tại hoặc đã ngừng hoạt động.')
    stamp = at or utc_now()
    stay = Stay(booking_id=booking.id, checked_in_at=stamp or booking.checked_in_at,
                status='in_house')
    db.add(stay)
    db.flush()
    assignments = booking.room_assignments or [None]
    for assignment in assignments:
        room_id = assignment.room_id if assignment else room.id
        db.add(StayRoom(stay_id=stay.id, room_id=room_id,
                        started_at=stamp or booking.checked_in_at, reason='Check-in'))
    log_event(db, actor_id, 'stay.check_in', booking.code)
    return stay


def check_out(db, booking: Booking, actor_id: int | None, at=None) -> Stay:
    stay = db.scalar(select(Stay).where(Stay.booking_id == booking.id).with_for_update())
    if not stay or stay.status != 'in_house':
        raise ValueError('Không tìm thấy lượt lưu trú đang hoạt động.')
    stamp = at or booking.checked_out_at
    stay.checked_out_at, stay.status = stamp, 'checked_out'
    current_rows = db.scalars(select(StayRoom).where(StayRoom.stay_id == stay.id,
                            StayRoom.ended_at.is_(None)).with_for_update()).all()
    for current in current_rows:
        current.ended_at = stamp
    log_event(db, actor_id, 'stay.check_out', booking.code)
    return stay


def transfer_room(db, booking_id: int, new_room_id: int, actor_id: int | None,
                  reason: str = 'Chuyển phòng', at=None, from_room_id: int | None = None):
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if not booking or booking.status != 'checked_in':
        raise ValueError('Chỉ chuyển phòng cho khách đang lưu trú.')
    stay = db.scalar(select(Stay).where(Stay.booking_id == booking.id).with_for_update())
    if not stay or stay.status != 'in_house':
        raise ValueError('Không tìm thấy lượt lưu trú đang hoạt động.')
    target = db.scalar(select(Room).where(Room.id == int(new_room_id)).with_for_update())
    if not target or not target.active:
        raise ValueError('Phòng đích không tồn tại hoặc đã ngừng hoạt động.')
    assignments = booking.room_assignments
    current_assignment = next((row for row in assignments
                              if row.room_id == int(from_room_id)), None) if from_room_id else None
    if assignments and current_assignment is None:
        current_assignment = next((row for row in assignments if row.room_id == booking.room_id), None)
    source_room_id = current_assignment.room_id if current_assignment else booking.room_id
    assigned_guests = current_assignment.guests if current_assignment else booking.guests
    if target.id == source_room_id or any(row.room_id == target.id for row in assignments):
        raise ValueError('Phòng đích đang thuộc đơn lưu trú này.')
    if target.room_type.capacity < assigned_guests:
        raise ValueError('Phòng đích không đủ sức chứa số khách của phòng được chuyển.')
    # The destination must remain free for the stay's remaining nights.
    conflict = db.scalar(conflicting_query(target.id, date.today(), booking.checkout_date)
                         .where(Booking.id != booking.id).limit(1)) if booking.checkout_date > date.today() else None
    if conflict:
        raise ValueError('Phòng đích đã có lịch đặt trùng.')
    stamp = at or utc_now()
    current = db.scalar(select(StayRoom).where(StayRoom.stay_id == stay.id,
        StayRoom.room_id == source_room_id, StayRoom.ended_at.is_(None)).with_for_update())
    if current:
        current.ended_at = stamp
    db.add(StayRoom(stay_id=stay.id, room_id=target.id,
                    started_at=stamp, reason=str(reason).strip()[:250]))
    if current_assignment:
        current_assignment.room_id = target.id
    if source_room_id == booking.room_id:
        booking.room_id = target.id
    log_event(db, actor_id, 'stay.room_transfer', f'{booking.code}: room {target.number}')
    return stay
