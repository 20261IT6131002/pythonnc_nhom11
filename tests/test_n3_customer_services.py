"""N3 regressions run on disposable SQLite with the existing Controller facade."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import sessionmaker

from test_desktop_core import hotel, request
from hotel.controllers.desktop_controller import DesktopController
from hotel.models.database import Base
from hotel.models.common import hotel_today, utc_now
from hotel.models.entities import (Booking, BookingGuest, BookingPromotion, Customer,
    CustomerProfile, HotelService, Invoice, InvoiceCustomerSnapshot, Promotion, ServiceOrder,
    ServiceCategory, ServiceCategoryAssignment, ServiceDetails, ServiceUsage, User)
from hotel.services import business, pdf_service, service_orders
from hotel.services.service_categories import backfill_service_categories
from hotel.services.service_schema import migrate_service_columns
from hotel.services.security import hash_password


@pytest.fixture
def n3(hotel):
    controller, factory = hotel
    with factory.kw['bind'].connect() as connection:
        connection.exec_driver_sql('PRAGMA foreign_keys=ON')
    with factory() as db:
        for index in (1, 2):
            user = User(username=f'guest{index}', full_name=f'Guest {index}', role='customer',
                phone=f'091234560{index}', email=f'guest{index}@example.com',
                password_hash=hash_password('CustomerPass123'))
            db.add(user)
            db.flush()
            db.add(Customer(user_id=user.id, full_name=user.full_name,
                            phone=user.phone, email=user.email))
        db.commit()
    controller.login('admin', 'StrongAdmin123')
    return controller, factory


@pytest.fixture
def receptionist(n3):
    controller = DesktopController(n3[1])
    controller.login('reception', 'StrongStaff123')
    return controller


def reserve(controller, *, room_id=1, room_ids=None, customer_id=None):
    values = request(room_id=room_id, offset=1)
    checkin = hotel_today() + timedelta(days=1)
    values.update(checkin=str(checkin), checkout=str(checkin + timedelta(days=2)))
    if room_ids is not None:
        values['room_ids'] = room_ids
    if customer_id:
        row = controller.customer_details(customer_id)
        values.update(customer_id=customer_id, phone=row['phone'])
    code = controller.book(values)
    booking_id = next(row['id'] for row in controller.table('bookings') if row['code'] == code)
    controller.set_booking_status(booking_id, 'checked_in')
    return booking_id


def service_appointment():
    return f'{hotel_today() + timedelta(days=1)} 10:00'


def legacy_service_order(db, booking_id, token, quantity=1):
    order = ServiceOrder(booking_id=booking_id, service_id=1, service_name='Giặt là',
                         quantity=quantity, unit_price=50000, status='pending', request_token=token)
    db.add(order)
    db.flush()
    return order.id


def promotion(**changes):
    values = {'code': 'WELCOME10', 'name': 'Welcome offer', 'discount_type': 'percent',
              'value': '10', 'minimum_amount': '100000', 'starts_on': str(date.today()),
              'ends_on': str(date.today() + timedelta(days=30)), 'usage_limit': '2', 'active': True}
    return dict(values, **changes)


def test_profile_search_spending_history_and_invoice_identity_are_preserved(n3, monkeypatch):
    c, factory = n3
    booking_id = reserve(c)
    invoice_id = c.make_invoice(booking_id)
    c.pay(invoice_id, '200000', 'cash')
    with factory() as db:
        customer_id = db.get(Booking, booking_id).customer_id
        original_name = db.get(Customer, customer_id).full_name
        # Simulate an invoice issued by an older application without N3 snapshots.
        db.delete(db.get(InvoiceCustomerSnapshot, invoice_id))
        db.commit()
    c.save_customer({'name': 'Corporate guest', 'phone': '0912345678', 'email': 'corp@example.com',
                     'category': 'corporate', 'organization': 'Example Ltd', 'preferences': 'Quiet room'}, customer_id)
    assert c.search_customers('CORPORATE')[0]['id'] == customer_id
    assert c.search_customers('corp@example.com')[0]['id'] == customer_id
    assert c.search_customers(str(customer_id))[0]['id'] == customer_id
    detail = c.customer_details(customer_id)
    assert detail['booking_count'] == detail['stay_count'] == 1
    assert detail['paid_total'].startswith('200,000')
    assert detail['category'] == 'corporate' and detail['preferences'] == 'Quiet room'
    c.save_customer({'name': 'Second edit', 'phone': '0912345678'}, customer_id)
    captured = []
    monkeypatch.setattr(pdf_service, '_build', lambda _title, _headers, rows, _footers: captured.extend(rows))
    with factory() as db:
        snapshot = db.get(InvoiceCustomerSnapshot, invoice_id)
        assert snapshot.full_name == original_name
        pdf_service.invoice_pdf(db.get(Invoice, invoice_id), snapshot)
    assert ('Khách hàng', original_name) in captured
    assert c.table('invoices')[0]['customer'] == original_name


def test_customer_updates_only_own_profile_without_granting_vip_or_changing_identity(n3):
    c, factory = n3
    c.login('guest1', 'CustomerPass123')
    c.save_own_customer_profile({'name': 'Updated guest', 'address': 'HCM', 'category': 'vip',
                                'user_id': 999, 'phone': '0988888888', 'email': 'other@example.com'})
    own = c.own_customer_profile()
    assert own['category'] == 'normal' and own['phone'] == '0912345601'
    assert own['email'] == 'guest1@example.com' and own['address'] == 'HCM'
    with pytest.raises(PermissionError):
        c.customer_details(2)
    with pytest.raises(PermissionError):
        c.search_customers('')
    with pytest.raises(ValueError):
        c.save_own_customer_profile({'name': 'Should roll back', 'birth_date': '3000-01-01'})
    assert c.own_customer_profile()['name'] == 'Updated guest'
    with factory() as db:
        assert db.get(Customer, 2).full_name == 'Guest 2'


def test_staying_list_guest_capacity_primary_guest_and_closed_booking(n3):
    c, factory = n3
    booking_id = reserve(c)
    first = c.save_booking_guest(booking_id, {'name': 'First guest', 'is_primary': True})
    second = c.save_booking_guest(booking_id, {'name': 'Second guest', 'is_primary': True})
    guests = c.booking_guests(booking_id)
    assert sum(row['is_primary'] for row in guests) == 1
    assert guests[0]['id'] == second
    with pytest.raises(ValueError, match='đủ'):
        c.save_booking_guest(booking_id, {'name': 'Extra guest'})
    with pytest.raises(ValueError, match='không thuộc'):
        c.save_booking_guest(booking_id, {'name': 'Wrong guest'}, 999)
    assert c.staying_customers()[0]['registered'] == 2
    invoice_id = c.make_invoice(booking_id)
    c.pay(invoice_id, '1200000', 'cash')
    c.set_booking_status(booking_id, 'checked_out')
    assert c.staying_customers() == []
    with pytest.raises(ValueError, match='hiệu lực'):
        c.save_booking_guest(booking_id, {'name': 'Late edit'}, first)


def test_service_order_snapshots_price_posts_once_and_preserves_legacy_usage(n3, receptionist):
    c, factory = n3
    booking_id = reserve(c)
    receptionist.add_usage(booking_id, 1, 1)
    values = {'scheduled_at': service_appointment(), 'request_token': 'request-1'}
    order_id = receptionist.request_service(booking_id, 1, 2, **values)
    assert receptionist.request_service(booking_id, 1, 2, **values) == order_id
    with pytest.raises(ValueError, match='nội dung khác'):
        receptionist.request_service(booking_id, 1, 3, **values)
    with factory() as db:
        confirmed = db.get(ServiceOrder, order_id)
        assert confirmed.status == 'confirmed'
        assert confirmed.requested_by == confirmed.confirmed_by == receptionist.user['id']
        assert confirmed.scheduled_at == datetime.fromisoformat(values['scheduled_at'])
        assert confirmed.usage_id is None
        assert db.scalar(select(func.count(ServiceUsage.id))) == 1
    c.save_service({'name': 'New catalog name', 'price': '90000', 'active': False}, 1)
    with pytest.raises(ValueError, match='dịch vụ'):
        c.make_invoice(booking_id)
    usage_id = receptionist.set_service_order_status(order_id, 'completed')
    assert receptionist.set_service_order_status(order_id, 'completed') == usage_id
    invoice_id = c.make_invoice(booking_id)
    with factory() as db:
        assert db.scalar(select(func.count(ServiceUsage.id))) == 2
        order = db.get(ServiceOrder, order_id)
        assert order.service_name == 'Giặt là' and order.unit_price == Decimal('50000')
        assert db.get(Invoice, invoice_id).services_amount == Decimal('150000')
    with pytest.raises(ValueError, match='chốt'):
        receptionist.request_service(booking_id, 1, 1, scheduled_at=values['scheduled_at'])


def test_service_requests_are_reception_only_and_customer_can_read_own_ledger(n3, receptionist):
    c, factory = n3
    booking_id = reserve(c, customer_id=1)
    appointment = service_appointment()
    assert [row['id'] for row in receptionist.service_bookings()] == [booking_id]
    order_id = receptionist.request_service(booking_id, 1, 1, scheduled_at=appointment)
    c.login('guest1', 'CustomerPass123')
    assert c.booking_service_details(booking_id)['rows'][0]['status'] == 'confirmed'
    with pytest.raises(PermissionError):
        c.service_orders()
    with pytest.raises(PermissionError):
        c.service_bookings()
    with pytest.raises(PermissionError):
        c.request_service(booking_id, 1, 1, scheduled_at=appointment)
    with pytest.raises(PermissionError):
        c.set_service_order_status(order_id, 'cancelled')
    c.login('guest2', 'CustomerPass123')
    with pytest.raises(PermissionError):
        c.booking_service_details(booking_id)
    receptionist.set_service_order_status(order_id, 'cancelled')
    assert receptionist.service_orders()[0]['status'] == 'cancelled'
    c.login('admin', 'StrongAdmin123')
    invoice_id = c.make_invoice(booking_id)
    with factory() as db:
        assert db.get(Invoice, invoice_id).services_amount == 0


def test_service_cancel_cutoff_is_sixty_minutes_in_vietnam_time(n3, receptionist, monkeypatch):
    c, factory = n3
    booking_id = reserve(c)
    appointment = service_appointment()
    at_cutoff = receptionist.request_service(booking_id, 1, 1, scheduled_at=appointment)
    after_cutoff = receptionist.request_service(booking_id, 1, 1, scheduled_at=appointment)
    # The appointment is Vietnamese local time. The clock used by the service is naive UTC.
    cutoff_utc = datetime.fromisoformat(appointment) - timedelta(hours=8)
    monkeypatch.setattr(service_orders, 'utc_now', lambda: cutoff_utc)
    receptionist.set_service_order_status(at_cutoff, 'cancelled')
    monkeypatch.setattr(service_orders, 'utc_now', lambda: cutoff_utc + timedelta(seconds=1))
    with pytest.raises(ValueError, match='1 tiếng'):
        receptionist.set_service_order_status(after_cutoff, 'cancelled')
    receptionist.set_service_order_status(at_cutoff, 'cancelled')  # idempotent retry after cutoff
    with factory() as db:
        assert db.get(ServiceOrder, at_cutoff).status == 'cancelled'
        assert db.get(ServiceOrder, after_cutoff).status == 'confirmed'
        assert db.scalar(select(func.count(ServiceUsage.id))) == 0


def test_regular_service_needs_future_time_within_the_stay(n3, receptionist):
    c, factory = n3
    booking_id = reserve(c)
    today = hotel_today()
    for invalid, explanation in (
        ('', 'ngày và giờ'), (str(today + timedelta(days=1)), 'YYYY-MM-DD HH:MM'),
        (f'{today - timedelta(days=1)} 10:00', 'tương lai'),
        (f'{today + timedelta(days=4)} 10:00', 'thời gian lưu trú'),
    ):
        with pytest.raises(ValueError, match=explanation):
            receptionist.request_service(booking_id, 1, 1, scheduled_at=invalid)
    assert receptionist.service_orders() == []
    with factory.begin() as db:
        legacy = legacy_service_order(db, booking_id, 'legacy-comp')
    assert receptionist.set_service_order_status(legacy, 'completed')
    assert c.booking_service_details(booking_id)['service_total'].startswith('50,000')


def test_service_request_is_assigned_to_the_selected_room_in_a_multiroom_booking(n3, receptionist):
    c, factory = n3
    c.save_room({'number': '202-SVC', 'type_id': 1, 'floor': 2})
    booking_id = reserve(c, room_ids=[1, 2])
    rooms = [row['room'] for row in receptionist.service_bookings() if row['id'] == booking_id]
    assert sorted(rooms) == ['201', '202-SVC']
    values = {'scheduled_at': service_appointment(), 'request_token': 'multiroom-order'}
    with pytest.raises(ValueError):
        receptionist.request_service(booking_id, 1, 2, room_number='999', **values)
    with pytest.raises(ValueError):
        receptionist.request_service(booking_id, 1, 2, **values)
    order_id = receptionist.request_service(booking_id, 1, 2, room_number='202-SVC', **values)
    assert receptionist.request_service(booking_id, 1, 2, room_number='202-SVC', **values) == order_id
    with pytest.raises(ValueError, match='nội dung khác'):
        receptionist.request_service(booking_id, 1, 2, room_number='201', **values)
    with factory() as db:
        assert db.get(ServiceOrder, order_id).room_number == '202-SVC'
        assert db.scalar(select(func.count(ServiceOrder.id))) == 1
    assert [row['id'] for row in receptionist.service_orders(query='202-SVC')] == [order_id]
    assert receptionist.service_orders(booking_id)[0]['room'] == '202-SVC'


def test_admin_manages_catalog_and_reception_handles_requests(n3, receptionist):
    admin, factory = n3
    booking_id = reserve(admin)
    food = admin.save_service_category(' Ăn   uống ')
    with pytest.raises(ValueError, match='đã tồn tại'):
        admin.save_service_category('ĂN UỐNG')
    chicken = admin.save_service({'name': 'Cơm gà', 'price': 85000, 'category_id': food, 'unit': 'suất'})
    soup = admin.save_service({'name': 'Bún bò', 'price': 70000, 'category_id': food, 'unit': 'tô'})
    admin.save_service_category('Ẩm thực', food)
    assert {row['name'] for row in receptionist.service_catalog(public=True)
            if row['category'] == 'Ẩm thực'} == {'Cơm gà', 'Bún bò'}
    with pytest.raises(PermissionError):
        receptionist.save_service_category('Danh mục mới')
    with pytest.raises(PermissionError):
        receptionist.save_service({'name': 'Sửa món', 'price': 1}, chicken)
    with pytest.raises(PermissionError):
        receptionist.delete_service(soup)
    with pytest.raises(PermissionError):
        admin.request_service(booking_id, chicken, 1)
    with pytest.raises(PermissionError):
        admin.service_orders()
    with pytest.raises(PermissionError):
        admin.add_usage(booking_id, chicken, 1)

    order_id = receptionist.request_service(booking_id, chicken, 2, scheduled_at=service_appointment())
    with pytest.raises(PermissionError):
        admin.set_service_order_status(order_id, 'completed')
    with pytest.raises(ValueError, match='giữ lịch sử'):
        admin.delete_service(chicken)
    admin.delete_service(soup)
    admin.save_service({'name': 'Cơm gà đặc biệt', 'price': 100000, 'active': False}, chicken)
    assert not any(row['id'] in (soup, chicken) for row in receptionist.service_catalog(public=True))
    receptionist.set_service_order_status(order_id, 'completed')
    invoice_id = admin.make_invoice(booking_id)
    with factory() as db:
        assert db.get(ServiceCategoryAssignment, soup) is None and db.get(ServiceDetails, soup) is None
        assert db.get(ServiceCategoryAssignment, chicken).category_id == food
        assert db.get(ServiceOrder, order_id).service_name == 'Cơm gà'
        assert db.get(Invoice, invoice_id).services_amount == Decimal('170000')


def test_schedule_capacity_overlaps_adjacent_appointments_and_legacy_bypass(n3):
    c, factory = n3
    first = reserve(c)
    c.save_room({'number': '202', 'type_id': 1, 'floor': 2})
    second = reserve(c, room_id=2)
    c.save_service({'name': 'Spa', 'price': '200000', 'requires_schedule': True,
                    'duration_minutes': 60, 'slot_capacity': 1}, 1)
    c.login('reception', 'StrongStaff123')
    day = str(hotel_today() + timedelta(days=1))
    order = c.request_service(first, 1, 1, scheduled_at=f'{day} 10:00', request_token='spa-1')
    assert c.request_service(first, 1, 1, scheduled_at=f'{day} 10:00', request_token='spa-1') == order
    with pytest.raises(ValueError, match='nội dung khác'):
        c.request_service(first, 1, 1, scheduled_at=f'{day} 11:00', request_token='spa-1')
    with pytest.raises(ValueError, match='đủ suất'):
        c.request_service(second, 1, 1, scheduled_at=f'{day} 10:30')
    adjacent = c.request_service(second, 1, 1, scheduled_at=f'{day} 11:00')
    assert adjacent != order
    with pytest.raises(ValueError, match='lịch hẹn'):
        c.add_usage(first, 1, 1)
    with pytest.raises(ValueError, match='ngày và giờ'):
        c.request_service(first, 1, 1)
    c.set_service_order_status(order, 'cancelled')
    assert c.request_service(second, 1, 1, scheduled_at=f'{day} 10:00')


def test_service_reservation_counts_peak_capacity_instead_of_sum_of_all_overlaps(n3, receptionist):
    c, _ = n3
    booking_id = reserve(c)
    c.save_service({'name': 'Spa', 'price': '100000', 'requires_schedule': True,
                    'duration_minutes': 30, 'slot_capacity': 2}, 1)
    day = str(hotel_today() + timedelta(days=1))
    receptionist.request_service(booking_id, 1, 1, scheduled_at=f'{day} 10:00')
    receptionist.request_service(booking_id, 1, 1, scheduled_at=f'{day} 10:30')
    c.save_service({'name': 'Spa', 'price': '100000', 'requires_schedule': True,
                    'duration_minutes': 60, 'slot_capacity': 2}, 1)
    assert receptionist.request_service(booking_id, 1, 1, scheduled_at=f'{day} 10:00')
    with pytest.raises(ValueError, match='sức chứa'):
        c.save_service({'name': 'Spa', 'price': '100000', 'slot_capacity': 1}, 1)


def test_promotion_snapshot_limit_idempotence_and_invoice_integration(n3, receptionist):
    c, factory = n3
    promotion_id = c.save_promotion(promotion(usage_limit='1'))
    booking_id = reserve(c)
    assert c.apply_promotion(booking_id, 'welcome10').startswith('120,000')
    assert c.apply_promotion(booking_id, 'WELCOME10').startswith('120,000')
    c.save_promotion(promotion(value='50', usage_limit='1', active=False), promotion_id)
    receptionist.add_usage(booking_id, 1, 1)
    invoice_id = c.make_invoice(booking_id)
    assert c.make_invoice(booking_id) == invoice_id
    with factory() as db:
        assert db.get(Promotion, promotion_id).used_count == 1
        invoice = db.get(Invoice, invoice_id)
        assert invoice.discount_amount == Decimal('120000')
        assert invoice.total_amount == Decimal('1130000')
    assert c.promotions(public=True) == []
    c.save_promotion(promotion(usage_limit='1'), promotion_id)
    c.save_room({'number': '202', 'type_id': 1, 'floor': 2})
    other = reserve(c, room_id=2)
    with pytest.raises(ValueError, match='hết lượt'):
        c.apply_promotion(other, 'WELCOME10')


def test_bad_promotion_rolls_back_new_booking_and_fixed_discount_is_capped(n3):
    c, factory = n3
    values = dict(request(), promotion_code='MISSING')
    with factory() as db:
        before = db.scalar(select(func.count(Customer.id)))
    with pytest.raises(ValueError, match='khuyến mãi'):
        c.book(values)
    with factory() as db:
        assert db.scalar(select(func.count(Customer.id))) == before
        assert db.scalar(select(func.count(Booking.id))) == 0
    c.save_promotion(promotion(discount_type='fixed', value='5000000'))
    c.book(dict(values, promotion_code='WELCOME10'))
    with factory() as db:
        assert db.scalar(select(BookingPromotion)).discount_amount == Decimal('1200000')


@pytest.mark.parametrize('changes', [
    {'value': '101'}, {'value': '-1'}, {'ends_on': '2000-01-01'},
    {'code': 'bad code'}, {'usage_limit': '0'},
])
def test_invalid_promotions_are_rejected_without_partial_writes(n3, changes):
    c, factory = n3
    with pytest.raises(ValueError):
        c.save_promotion(promotion(**changes))
    with factory() as db:
        assert db.scalar(select(func.count(Promotion.id))) == 0


def test_promotions_permissions_expiry_and_minimum_spend(n3):
    c, factory = n3
    booking_id = reserve(c, customer_id=1)
    c.save_promotion(promotion(minimum_amount='2000000'))
    c.save_promotion(promotion(code='EXPIRED', starts_on='2000-01-01', ends_on='2001-01-01'))
    c.login('reception', 'StrongStaff123')
    with pytest.raises(PermissionError):
        c.save_promotion(promotion(code='STAFF'))
    with pytest.raises(PermissionError):
        c.save_service({'name': 'Denied', 'price': '1'})
    with pytest.raises(ValueError, match='tối thiểu'):
        c.apply_promotion(booking_id, 'WELCOME10')
    with pytest.raises(ValueError, match='hết hạn'):
        c.apply_promotion(booking_id, 'EXPIRED')
    c.login('guest2', 'CustomerPass123')
    with pytest.raises(PermissionError):
        c.apply_promotion(booking_id, 'WELCOME10')
    with factory() as db:
        assert db.scalar(select(func.count(BookingPromotion.booking_id))) == 0


def test_new_references_preserve_existing_staff_deletion_and_service_history(n3):
    c, factory = n3
    booking_id = reserve(c)
    c.save_promotion(promotion())
    c.login('reception', 'StrongStaff123')
    staff_id = c.user['id']
    order_id = c.request_service(booking_id, 1, 1, scheduled_at=service_appointment())
    c.apply_promotion(booking_id, 'WELCOME10')
    c.login('admin', 'StrongAdmin123')
    c.delete_staff_permanently(staff_id)
    with factory() as db:
        order = db.get(ServiceOrder, order_id)
        assert order.requested_by is None and order.confirmed_by is None
        assert db.get(BookingPromotion, booking_id).applied_by is None
        db.add(User(username='replacement', full_name='Replacement staff', role='receptionist',
                    password_hash=hash_password('StrongStaff123')))
        db.commit()
    c.login('replacement', 'StrongStaff123')
    c.set_service_order_status(order_id, 'completed')
    assert c.make_invoice(booking_id)


def test_existing_schema_and_records_survive_additive_table_creation():
    engine = create_engine('sqlite:///:memory:')
    additions = {'customer_profiles', 'booking_guests', 'service_details', 'service_orders',
                 'promotions', 'booking_promotions', 'invoice_customer_snapshots',
                 'service_categories', 'service_category_assignments'}
    legacy_tables = [table for name, table in Base.metadata.tables.items() if name not in additions]
    Base.metadata.create_all(engine, tables=legacy_tables)
    original_columns = {name: [column['name'] for column in inspect(engine).get_columns(name)]
                        for name in ('customers', 'hotel_services', 'bookings', 'invoices')}
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add(Customer(full_name='Historic customer', phone='0900000000'))
        db.add(HotelService(name='Historic service', price=12345))
        db.add(HotelService(name='Ăn uống', price=200000))
        db.commit()
    Base.metadata.create_all(engine)
    Base.metadata.create_all(engine)
    with factory.begin() as db:
        db.add(ServiceDetails(service_id=1, category='Dịch vụ theo yêu cầu'))
    with factory.begin() as db:
        backfill_service_categories(db)
    with factory.begin() as db:
        backfill_service_categories(db)
    for name, columns in original_columns.items():
        assert [column['name'] for column in inspect(engine).get_columns(name)] == columns
    with factory() as db:
        assert db.get(Customer, 1).full_name == 'Historic customer'
        assert db.get(HotelService, 1).price == 12345
        assert dict(db.execute(select(ServiceCategoryAssignment.service_id, ServiceCategory.name)
                               .join(ServiceCategory)).all()) == {1: 'Dịch vụ theo yêu cầu', 2: 'Ăn uống'}
    engine.dispose()


def test_service_room_column_upgrade_preserves_existing_requests():
    engine = create_engine('sqlite:///:memory:')
    try:
        migrate_service_columns(engine)  # Fresh schema is created by Base.metadata later.
        with engine.begin() as db:
            db.exec_driver_sql('CREATE TABLE service_orders (id INTEGER PRIMARY KEY, service_name VARCHAR(130))')
            db.exec_driver_sql("INSERT INTO service_orders (id, service_name) VALUES (1, 'Historic service')")
        migrate_service_columns(engine)
        migrate_service_columns(engine)
        with engine.connect() as db:
            order = db.exec_driver_sql('SELECT id, service_name, room_number FROM service_orders').one()
            assert tuple(order) == (1, 'Historic service', None)
    finally:
        engine.dispose()


@pytest.mark.parametrize('already_applied', [False, True])
def test_expired_booking_cannot_apply_or_reapply_promotion_and_history_agrees(n3, already_applied):
    c, factory = n3
    promotion_id = c.save_promotion(promotion())
    c.login('guest1', 'CustomerPass123')
    code = c.book(request())
    booking_id = c.customer_history()[0]['id']
    if already_applied:
        c.apply_promotion(booking_id, 'WELCOME10')
    with factory() as db:
        db.get(Booking, booking_id).created_at = utc_now() - timedelta(minutes=16)
        db.commit()
    assert c.lookup(code, '0912345601')['status'] == 'expired'
    assert c.customer_history()[0]['status'] == 'expired'
    assert c.own_customer_profile()['history'][0]['status'] == 'expired'
    with pytest.raises(ValueError, match='hết hạn'):
        c.apply_promotion(booking_id, 'WELCOME10')
    with factory() as db:
        assert db.get(Promotion, promotion_id).used_count == int(already_applied)
        assert (db.get(BookingPromotion, booking_id) is not None) == already_applied


def test_service_details_include_legacy_and_orders_once_and_preview_does_not_issue_invoice(n3, receptionist):
    c, factory = n3
    booking_id = reserve(c)
    c.save_promotion(promotion())
    c.apply_promotion(booking_id, 'WELCOME10')
    receptionist.add_usage(booking_id, 1, 1)
    appointment = service_appointment()
    completed = receptionist.request_service(booking_id, 1, 2, scheduled_at=appointment)
    receptionist.set_service_order_status(completed, 'completed')
    with factory.begin() as db:
        pending = legacy_service_order(db, booking_id, 'legacy-cancel', quantity=3)
    confirmed = receptionist.request_service(booking_id, 1, 4, scheduled_at=appointment)
    cancelled = receptionist.request_service(booking_id, 1, 5, scheduled_at=appointment)
    receptionist.set_service_order_status(cancelled, 'cancelled')
    before = len(c.table('logs'))
    details = c.booking_service_details(booking_id)
    assert len(details['rows']) == 5
    assert details['service_total'].startswith('150,000')
    assert details['open_total'].startswith('350,000')
    assert details['discount'].startswith('120,000')
    assert details['total'].startswith('1,230,000')
    assert details['invoice_id'] is None
    assert len(c.table('logs')) == before
    with factory() as db:
        assert db.scalar(select(func.count(Invoice.id))) == 0
        assert db.scalar(select(func.count(ServiceUsage.id))) == 2
    receptionist.set_service_order_status(pending, 'cancelled')
    receptionist.set_service_order_status(confirmed, 'cancelled')
    invoice_id = c.make_invoice(booking_id)
    c.pay(invoice_id, '100000', 'cash')
    with factory() as db:
        db.get(Booking, booking_id).nightly_price = Decimal('999')
        db.commit()
    billed = c.booking_service_details(booking_id)
    assert billed['invoice_id'] == invoice_id
    assert billed['room_total'].startswith('1,200,000')
    assert billed['total'] == details['total']
    assert billed['paid'].startswith('100,000')
    assert billed['due'].startswith('1,130,000')


def test_service_details_keep_price_and_name_snapshot_and_scope_customer_access(n3, receptionist):
    c, factory = n3
    booking_id = reserve(c, customer_id=1)
    order_id = receptionist.request_service(booking_id, 1, 2, scheduled_at=service_appointment())
    receptionist.set_service_order_status(order_id, 'completed')
    c.save_service({'name': 'Renamed service', 'price': '90000'}, 1)
    c.login('guest1', 'CustomerPass123')
    details = c.booking_service_details(booking_id)
    assert details['rows'][0]['service'] == 'Giặt là'
    assert details['rows'][0]['unit_price'].startswith('50,000')
    c.login('guest2', 'CustomerPass123')
    with pytest.raises(PermissionError):
        c.booking_service_details(booking_id)
    c.logout()
    with pytest.raises(PermissionError):
        c.booking_service_details(booking_id)
    c.login('reception', 'StrongStaff123')
    assert c.booking_service_details(booking_id)['booking_id'] == booking_id


def test_service_order_filters_combine_query_status_local_date_and_booking(n3):
    c, factory = n3
    first = reserve(c, customer_id=1)
    c.save_room({'number': '202', 'type_id': 1, 'floor': 2})
    second = reserve(c, room_id=2, customer_id=2)
    c.login('reception', 'StrongStaff123')
    appointment = service_appointment()
    first_order = c.request_service(first, 1, 1, scheduled_at=appointment)
    second_order = c.request_service(second, 1, 2, scheduled_at=appointment)
    third_order = c.request_service(first, 1, 3, scheduled_at=appointment)
    c.set_service_order_status(third_order, 'cancelled')
    # UTC timestamps cross midnight in Vietnam; date filters use hotel-local dates.
    with factory() as db:
        db.get(ServiceOrder, first_order).created_at = datetime(2026, 11, 24, 17, 30)
        db.get(ServiceOrder, second_order).created_at = datetime(2026, 11, 24, 16, 59)
        db.get(ServiceOrder, third_order).created_at = datetime(2026, 11, 25, 17)
        db.commit()
    filtered = c.service_orders(query='201', status='confirmed', date_from='2026-11-25', date_to='2026-11-25')
    assert [row['id'] for row in filtered] == [first_order]
    assert filtered[0]['room'] == '201' and filtered[0]['created_at'] == '2026-11-25 00:30'
    assert [row['id'] for row in c.service_orders(date_from='2026-11-25', date_to='2026-11-25')] == [first_order]
    assert {row['id'] for row in c.service_orders(status='confirmed')} == {first_order, second_order}
    assert {row['id'] for row in c.service_orders(query='Guest 1')} == {first_order, third_order}
    assert {row['id'] for row in c.service_orders(query='0912345601')} == {first_order, third_order}
    code = c.customer_details(1)['history'][0]['code']
    assert {row['id'] for row in c.service_orders(query=code)} == {first_order, third_order}
    assert c.service_orders(query='%') == []
    assert [row['id'] for row in c.service_orders(query='202')] == [second_order]
    assert [row['id'] for row in c.service_orders(second)] == [second_order]
    assert {row['id'] for row in c.service_orders(first)} == {first_order, third_order}


@pytest.mark.parametrize('filters', [
    {'status': 'paid'}, {'date_from': 'invalid'}, {'date_to': '2026-02-30'},
    {'date_from': '2026-12-02', 'date_to': '2026-12-01'}, {'date_from': '0001-01-01'},
])
def test_service_order_filters_reject_invalid_inputs(receptionist, filters):
    with pytest.raises(ValueError):
        receptionist.service_orders(**filters)


def test_service_ledger_totals_include_all_usages_beyond_list_limit(n3):
    c, factory = n3
    booking_id = reserve(c)
    with factory() as db:
        db.add_all(ServiceUsage(booking_id=booking_id, service_id=1, quantity=1, unit_price=50000)
                   for _ in range(501))
        db.commit()
    details = c.booking_service_details(booking_id)
    assert len(details['rows']) == 501
    assert details['service_total'].startswith('25,050,000')
    assert details['invoice_id'] is None
