"""Pure controller/service tests on throwaway SQLite; NEVER touch live MySQL."""
import os
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal

os.environ['GRANDSTAY_TEST_MODE'] = '1'
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hotel.controllers.desktop_controller import DesktopController
from hotel.models.database import Base
from hotel.models.entities import Booking, HotelService, Room, RoomType, SystemSetting, User
from hotel.services import business
from hotel.services.security import hash_password


@pytest.fixture
def hotel(monkeypatch):
    messages = []
    monkeypatch.setenv('EMAIL_OTP_SECRET', 'only-test-key')
    monkeypatch.setattr('hotel.services.mailer.send_email',
                        lambda recipient, subject, body: messages.append((recipient, subject, body)))
    engine = create_engine('sqlite:///:memory:', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with factory() as db:
        room_type = RoomType(name='Deluxe', capacity=3, nightly_price=Decimal('600000'))
        db.add(room_type)
        db.flush()
        db.add(Room(number='201', floor=2, room_type_id=room_type.id))
        db.add(HotelService(name='Giặt là', price=Decimal('50000')))
        db.add(User(username='admin', full_name='Admin Test',
                    password_hash=hash_password('StrongAdmin123'), role='admin'))
        db.add(User(username='reception', full_name='Staff Test',
                    password_hash=hash_password('StrongStaff123'), role='receptionist'))
        db.commit()
    c = DesktopController(factory)
    c.test_outbox = messages
    yield c, factory
    engine.dispose()


def request(room_id=1, name='Nguyễn Văn A', phone='0912345678', offset=2, nights=2):
    start = date.today() + timedelta(days=offset)
    return {'room_id': room_id, 'name': name, 'phone': phone, 'email': 'a@example.com',
            'checkin': str(start), 'checkout': str(start + timedelta(days=nights)),
            'guests': '2', 'notes': 'Đặt phòng thử'}


def test_guest_search_reserve_lookup_and_overlap(hotel):
    c, factory = hotel
    value = request()
    assert c.public_types()[0]['name'] == 'Deluxe'
    assert c.public_services()[0]['name'] == 'Giặt là'
    assert len(c.available(value['checkin'], value['checkout'], 2, room_type_id=1)) == 1
    assert len(c.available(value['checkin'], value['checkout'], 2)) == 1
    c.request_guest_booking_otp(value['email'])
    value['guest_otp'] = re.search(r'Mã OTP GrandStay của bạn: (\d{6})',
                                    c.test_outbox[-1][2]).group(1)
    code = c.book(value)
    assert code.startswith('BK-')
    assert c.lookup(code, value['phone'])['status'] == 'pending'
    with pytest.raises(ValueError):
        c.lookup(code, '00000000')
    assert c.available(value['checkin'], value['checkout'], 2) == []
    c.login('admin', 'StrongAdmin123')
    with pytest.raises(ValueError, match='trùng'):
        c.book(value)
    with factory() as db:
        assert db.scalar(select(Booking)).nightly_price == Decimal('600000')


def test_staff_lifecycle_payment_pdf_and_calendar(hotel, tmp_path):
    c, factory = hotel
    c.login('reception', 'StrongStaff123')
    code = c.book(request())  # staff books as confirmed
    row_id = c.table('bookings')[0]['id']
    assert c.table('bookings')[0]['status'] == 'confirmed'
    headers, rows = c.calendar(request()['checkin'], 7)
    assert len(headers) == 7 and any(code in x['cells'] for x in rows)
    c.set_booking_status(row_id, 'checked_in')
    c.add_usage(row_id, 1, 2)
    invoice_id = c.make_invoice(row_id)
    assert c.table('invoices')[0]['total'].startswith('1,300,000')
    with pytest.raises(ValueError, match='thanh toán'):
        c.set_booking_status(row_id, 'checked_out')
    c.pay(invoice_id, '500000', 'cash')
    with pytest.raises(ValueError):
        c.pay(invoice_id, '900000', 'cash')
    c.pay(invoice_id, '800000', 'bank_transfer', 'TX123')
    c.set_booking_status(row_id, 'checked_out')
    assert c.table('bookings')[0]['status'] == 'checked_out'
    target = tmp_path / 'invoice.pdf'
    c.export_invoice(invoice_id, target)
    assert target.read_bytes().startswith(b'%PDF')

def test_pending_booking_hold_expires_and_releases_room(hotel):
    c, factory = hotel
    value = request()
    with factory() as db:
        booking = business.create_booking(
            db, name=value['name'], phone=value['phone'], email=value['email'],
            room_id=value['room_id'], checkin=date.fromisoformat(value['checkin']),
            checkout=date.fromisoformat(value['checkout']), guests=2, status='pending')
        booking_id = booking.id
        assert c.available(value['checkin'], value['checkout'], 2) == []
        booking.created_at = business.utc_now() - timedelta(minutes=16)
        db.commit()

    assert len(c.available(value['checkin'], value['checkout'], 2)) == 1
    c.login('admin', 'StrongAdmin123')
    with pytest.raises(ValueError, match='hết hạn'):
        c.set_booking_status(booking_id, 'confirmed')
    row = next(row for row in c.table('bookings') if row['id'] == booking_id)
    assert row['status'] == 'expired'

    with factory() as db:
        replacement = business.create_booking(
            db, name='Khách thay thế', phone='0912345688', email='new@example.com',
            room_id=value['room_id'], checkin=date.fromisoformat(value['checkin']),
            checkout=date.fromisoformat(value['checkout']), guests=2, status='pending')
        assert replacement.id != booking_id

def test_n2_checkin_checkout_schedule_uses_hotel_settings(hotel):
    _controller, factory = hotel
    value = request()
    start = date.fromisoformat(value['checkin'])
    end = date.fromisoformat(value['checkout'])
    with factory() as db:
        db.add_all([
            SystemSetting(key='checkin_time', value='14:00'),
            SystemSetting(key='checkout_time', value='12:00'),
        ])
        booking = business.create_booking(
            db, name=value['name'], phone=value['phone'], email=value['email'],
            room_id=value['room_id'], checkin=start, checkout=end, guests=2,
            status='confirmed')

        with pytest.raises(ValueError, match='ngày đặt'):
            business.validate_stay_schedule(
                db, booking, 'checked_in', datetime.combine(start - timedelta(days=1), time(15)))
        with pytest.raises(ValueError, match='14:00'):
            business.validate_stay_schedule(
                db, booking, 'checked_in', datetime.combine(start, time(13, 59)))
        assert not business.validate_stay_schedule(
            db, booking, 'checked_in', datetime.combine(start, time(14)))

        with pytest.raises(ValueError, match='ngày trả'):
            business.validate_stay_schedule(
                db, booking, 'checked_out', datetime.combine(end - timedelta(days=1), time(15)))
        assert business.validate_stay_schedule(
            db, booking, 'checked_out', datetime.combine(end, time(13)))


def test_permissions_and_admin_catalog(hotel):
    c, factory = hotel
    with pytest.raises(ValueError):
        c.login('admin', 'wrong')
    c.login('reception', 'StrongStaff123')
    with pytest.raises(PermissionError):
        c.save_type({'name': 'VIP', 'capacity': '4', 'price': '2000000'})
    with pytest.raises(PermissionError):
        c.table('users')
    c.login('admin', 'StrongAdmin123')
    c.save_type({'name': 'VIP', 'capacity': '4', 'price': '2000000'})
    assert len(c.table('types')) == 2
    c.save_room({'number': '301', 'type_id': 2, 'floor': '3'})
    assert len(c.table('rooms')) == 2
    c.toggle_room(2)
    assert c.table('rooms')[1]['active'] is False
    c.add_user({'username': 'staff2', 'name': 'Nguyễn Văn B',
                'email': 'staff2@example.com', 'phone': '0912345684',
                'position': 'Lễ tân', 'role': 'receptionist'})
    assert len(c.table('users')) == 3


def test_validate_dates_price_and_chatbot(hotel):
    c, _ = hotel
    bad = request(nights=0)
    with pytest.raises(ValueError):
        c.book(bad)
    assert 'Deluxe' in c.ask_chatbot('Giá phòng Deluxe bao nhiêu?')
    assert 'Giặt là' in c.ask_chatbot('Bạn có dịch vụ nào?')
    c.login('admin', 'StrongAdmin123')
    with pytest.raises(ValueError):
        c.save_service({'name': 'Spa', 'price': '-2000', 'active': True})


def test_walkin_guest_history_link_requires_admin_approval(hotel):
    c, factory = hotel
    c.login('reception', 'StrongStaff123')
    code = c.book(request())
    c.logout()
    # The new customer account knows the same phone, but has no history yet.
    c.request_registration_otp('walkin@example.com')
    registration_otp = re.search(r'Mã OTP GrandStay của bạn: (\d{6})',
                                 c.test_outbox[-1][2]).group(1)
    c.register_customer('walkin', 'Nguyễn Văn A', 'walkin@example.com',
                        'CustomerPass123', 'CustomerPass123', registration_otp,
                        '0912345678')
    c.login('walkin@example.com', 'CustomerPass123')
    assert c.customer_history() == []
    with pytest.raises(ValueError):
        c.request_customer_link('BK-NOTFOUND', '0912345678')
    c.request_customer_link(code, '0912345678')
    with pytest.raises(ValueError, match='chờ'):
        c.request_customer_link(code, '0912345678')
    assert c.customer_history() == []
    c.login('reception', 'StrongStaff123')
    with pytest.raises(PermissionError):
        c.link_requests()
    c.login('admin', 'StrongAdmin123')
    pending = c.link_requests()
    assert len(pending) == 1
    c.decide_customer_link(pending[0]['id'], True)
    c.login('walkin@example.com', 'CustomerPass123')
    assert [row['code'] for row in c.customer_history()] == [code]


def test_anonymous_online_booking_requires_real_email_otp(hotel):
    c, _factory = hotel
    request_data = request(phone='0988888999')
    with pytest.raises(ValueError, match='OTP'):
        c.book(request_data)
    c.request_guest_booking_otp(request_data['email'])
    request_data['guest_otp'] = re.search(r'Mã OTP GrandStay của bạn: (\d{6})',
                                          c.test_outbox[-1][2]).group(1)
    code = c.book(request_data)
    assert c.lookup(code, request_data['phone'])['status'] == 'pending'
