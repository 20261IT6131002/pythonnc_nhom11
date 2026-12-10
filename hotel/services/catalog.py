"""Validation and writes for catalog, customer and staff administration."""
from datetime import date
from decimal import Decimal, InvalidOperation
from sqlalchemy import delete, func, select
from hotel.models.entities import (Booking, Customer, HotelService, Room, RoomType,
                                   ServiceCategoryAssignment, ServiceDetails, ServiceOrder, ServiceUsage, User)
from hotel.models.rooms import Amenity, RoomImage, RoomRate
from hotel.services.business import active_booking_clause, log_event, money
from hotel.services.security import hash_password


def checked_name(value, minimum=2, maximum=160):
    value = str(value).strip()
    if not minimum <= len(value) <= maximum:
        raise ValueError(f'Độ dài phải từ {minimum} tới {maximum} ký tự.')
    return value


def positive_int(value, minimum=1, maximum=1000):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError('Vui lòng nhập số nguyên.') from exc
    if not minimum <= number <= maximum:
        raise ValueError(f'Giá trị phải trong khoảng {minimum}–{maximum}.')
    return number


def _area_sqm(value):
    try:
        area = Decimal(str(value or '0')).quantize(Decimal('0.01'))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError('Diện tích cần là số hợp lệ.') from exc
    if not area.is_finite() or area < 0 or area > Decimal('10000'):
        raise ValueError('Diện tích phải nằm trong khoảng 0–10000 m².')
    return area


def add_type(db, actor_id, name, capacity, price, description='', area_sqm='0'):
    name = checked_name(name, maximum=100)
    db.add(RoomType(name=name, capacity=positive_int(capacity, 1, 30),
                    nightly_price=money(price), area_sqm=_area_sqm(area_sqm),
                    description=str(description).strip()[:500]))
    log_event(db, actor_id, 'room_type.create', name)
    db.commit()


def edit_type(db, actor_id, room_type, capacity, price, description='', area_sqm='0'):
    room_type.capacity = positive_int(capacity, 1, 30)
    room_type.nightly_price = money(price)
    room_type.area_sqm = _area_sqm(area_sqm)
    room_type.description = str(description).strip()[:500]
    log_event(db, actor_id, 'room_type.update', room_type.name)
    db.commit()


def add_room(db, actor_id, number, type_id, floor):
    number = checked_name(number, 1, 30)
    if not db.get(RoomType, int(type_id)):
        raise ValueError('Loại phòng không tồn tại.')
    db.add(Room(number=number, room_type_id=int(type_id), floor=positive_int(floor, 0, 200)))
    log_event(db, actor_id, 'room.create', number)
    db.commit()


def edit_room(db, actor_id, room, type_id, floor):
    type_id = int(type_id)
    if not db.get(RoomType, type_id):
        raise ValueError('Loại phòng không tồn tại.')
    if room.room_type_id != type_id:
        occupied = db.scalar(select(Booking.id).where(Booking.room_id == room.id,
            active_booking_clause()).limit(1))
        if occupied:
            raise ValueError('Không thể đổi loại phòng khi còn đơn hiệu lực.')
    room.room_type_id = type_id
    room.floor = positive_int(floor, 0, 200)
    log_event(db, actor_id, 'room.update', room.number)
    db.commit()


def toggle_room(db, actor_id, room):
    if room.active:
        reserved = db.scalar(select(Booking.id).where(Booking.room_id == room.id,
            active_booking_clause(),
            Booking.checkout_date > date.today()).limit(1))
        if reserved:
            raise ValueError('Phòng còn lịch đặt hiệu lực, không thể tắt.')
    room.active = not room.active
    log_event(db, actor_id, 'room.toggle', room.number)
    db.commit()


def save_amenity(db, actor_id, name, description='', amenity_id=None):
    name = checked_name(name, 2, 100)
    amenity = db.get(Amenity, int(amenity_id)) if amenity_id else Amenity()
    if amenity is None:
        raise ValueError('Tiện nghi không tồn tại.')
    amenity.name, amenity.description = name, str(description).strip()[:500]
    db.add(amenity)
    log_event(db, actor_id, 'amenity.save', name)
    db.commit()
    return amenity.id


def delete_amenity(db, actor_id, amenity_id):
    amenity = db.get(Amenity, int(amenity_id))
    if amenity is None:
        raise ValueError('Tiện nghi không tồn tại.')
    name = amenity.name
    db.delete(amenity)
    log_event(db, actor_id, 'amenity.delete', name)
    db.commit()


def save_room_image(db, actor_id, room_type_id, image_url, caption='', image_id=None):
    room_type = db.get(RoomType, int(room_type_id))
    image_url = str(image_url).strip()
    if not room_type or not image_url or len(image_url) > 1000:
        raise ValueError('Loại phòng hoặc đường dẫn hình ảnh không hợp lệ.')
    image = db.get(RoomImage, int(image_id)) if image_id else RoomImage()
    if image is None:
        raise ValueError('Hình ảnh không tồn tại.')
    image.room_type_id, image.image_url = room_type.id, image_url
    image.caption = str(caption).strip()[:250]
    db.add(image)
    log_event(db, actor_id, 'room_image.save', f'{room_type.name}: {image_url}')
    db.commit()
    return image.id


def delete_room_image(db, actor_id, image_id):
    image = db.get(RoomImage, int(image_id))
    if image is None:
        raise ValueError('Hình ảnh không tồn tại.')
    url = image.image_url
    db.delete(image)
    log_event(db, actor_id, 'room_image.delete', url)
    db.commit()


def save_room_rate(db, actor_id, room_type_id, start_date, end_date, price,
                   rate_kind='season', rate_id=None):
    room_type = db.get(RoomType, int(room_type_id))
    start_date, end_date = date.fromisoformat(str(start_date)), date.fromisoformat(str(end_date))
    if not room_type or start_date > end_date or rate_kind not in {'weekday', 'weekend', 'holiday', 'season'}:
        raise ValueError('Loại phòng, khoảng ngày hoặc kiểu giá không hợp lệ.')
    value = money(price)
    rate = db.get(RoomRate, int(rate_id)) if rate_id else RoomRate()
    if rate is None:
        raise ValueError('Bảng giá không tồn tại.')
    overlap = db.scalar(select(RoomRate.id).where(RoomRate.room_type_id == room_type.id,
        RoomRate.rate_kind == rate_kind, RoomRate.start_date <= end_date,
        RoomRate.end_date >= start_date, RoomRate.id != rate.id if rate_id else True).limit(1))
    if overlap:
        raise ValueError('Khoảng giá bị chồng lấn với một mức giá cùng loại.')
    rate.room_type_id, rate.start_date, rate.end_date = room_type.id, start_date, end_date
    rate.nightly_price, rate.rate_kind = value, rate_kind
    db.add(rate)
    log_event(db, actor_id, 'room_rate.save', f'{room_type.name}: {start_date}–{end_date}')
    db.commit()
    return rate.id


def delete_room_rate(db, actor_id, rate_id):
    rate = db.get(RoomRate, int(rate_id))
    if rate is None:
        raise ValueError('Bảng giá không tồn tại.')
    details = f'{rate.room_type.name}: {rate.rate_kind} {rate.start_date}–{rate.end_date}'
    db.delete(rate)
    log_event(db, actor_id, 'room_rate.delete', details)
    db.commit()


def save_customer(db, actor_id, customer, name, phone, email='', document_no='', **profile):
    from hotel.services.customers import preserve_invoice_customers, update_profile

    name = checked_name(name)
    phone = checked_name(phone, 8, 20)
    if customer is not None and customer.user_id is not None and customer.phone != phone:
        raise ValueError('Hồ sơ đã liên kết tài khoản. Không đổi SĐT tại đây để tránh lệch danh tính.')
    if customer is None:
        customer = Customer()
        db.add(customer)
    else:
        preserve_invoice_customers(db, customer)
    customer.full_name, customer.phone = name, phone
    customer.email, customer.document_no = str(email).strip()[:160], str(document_no).strip()[:70]
    db.flush()
    if profile:
        update_profile(db, customer, profile)
    log_event(db, actor_id, 'customer.save', name)
    db.commit()
    return customer.id


def save_service(db, actor_id, service, name, price, active=True, *, category_id=None, category=None, **details):
    from hotel.services.service_categories import assign_category
    from hotel.services.service_orders import update_details

    if service is None:
        service = HotelService()
        db.add(service)
    service.name = checked_name(name, 2, 130)
    service.price = money(price)
    service.active = bool(active)
    db.flush()
    assign_category(db, service, category_id=category_id, category_name=category)
    if details:
        update_details(db, service, details)
    log_event(db, actor_id, 'service.save', service.name)
    db.commit()
    return service.id


def delete_service(db, actor_id, service):
    # The caller locks the service before checking its references. New requests
    # and direct usage also take this lock before adding a reference.
    for model in (ServiceOrder, ServiceUsage):
        if db.scalar(select(model.id).where(model.service_id == service.id).limit(1)) is not None:
            raise ValueError('Dịch vụ đã có yêu cầu hoặc phát sinh chi phí. Hãy ngừng cung cấp để giữ lịch sử.')
    db.execute(delete(ServiceCategoryAssignment).where(ServiceCategoryAssignment.service_id == service.id))
    from hotel.models.service_presentation import ServicePhoto, ServicePresentation
    db.execute(delete(ServicePhoto).where(ServicePhoto.service_id == service.id))
    db.execute(delete(ServicePresentation).where(ServicePresentation.service_id == service.id))
    db.execute(delete(ServiceDetails).where(ServiceDetails.service_id == service.id))
    db.delete(service)
    log_event(db, actor_id, 'service.delete', service.name)
    db.commit()


def add_user(db, actor_id, username, name, password, role):
    if role not in ('admin', 'receptionist'):
        raise ValueError('Vai trò không hợp lệ.')
    username = checked_name(username, 3, 60)
    db.add(User(username=username, full_name=checked_name(name, 2, 120),
                password_hash=hash_password(password), role=role))
    log_event(db, actor_id, 'user.create', username)
    db.commit()


def toggle_user(db, actor_id, user):
    if user.archived_at is not None:
        raise ValueError('Tài khoản đã ngừng sử dụng, không thể mở khóa.')
    if user.id == actor_id:
        raise ValueError('Không thể khóa tài khoản đang sử dụng.')
    if user.active and user.role == 'admin':
        n = db.scalar(select(func.count(User.id)).where(User.role == 'admin', User.active.is_(True)))
        if n <= 1:
            raise ValueError('Phải còn ít nhất một Admin hoạt động.')
    user.active = not user.active
    log_event(db, actor_id, 'user.toggle', user.username)
    db.commit()
