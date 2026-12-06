from __future__ import annotations
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from sqlalchemy import select
from hotel.models.entities import (AuditLog, Booking, Customer, HotelService, Invoice, Room, RoomType, User)
from hotel.repositories.catalog import HotelRepository
from hotel.services import business, catalog, chatbot, pdf_service, email_otp
from hotel.services.security import verify_password
from hotel.controllers.utils import vnd
from hotel.services.phone import phones_match


class BookingsControllerMixin:
    def request_guest_booking_otp(self, email):
        if self.user:
            raise ValueError('Đã đăng nhập thì không cần OTP đặt phòng vãng lai.')
        with self._session() as db:
            email_otp.issue_otp(db, email, 'guest_booking')

    def book(self, values, *, online_payment=False):
        start, end = date.fromisoformat(values['checkin']), date.fromisoformat(values['checkout'])
        with self._session(read_committed=True) as db:
            actor, selected_customer = None, None
            name, phone, email = values['name'], values['phone'], values.get('email', '')
            if self.user:
                user = self._require_user(db)
                if user.role == 'customer':
                    # User cannot pick someone else's customer_id through a form.
                    if not user.phone:
                        raise ValueError('Tài khoản cũ cần cập nhật SĐT trước khi đặt phòng.')
                    profile = db.scalar(select(Customer).where(
                                        Customer.user_id == user.id, Customer.phone == user.phone)
                                        .order_by(Customer.id).limit(1))
                    if profile is None:
                        profile = Customer(user_id=user.id, full_name=user.full_name,
                                           phone=user.phone, email=user.email or '')
                        db.add(profile)
                        db.flush()
                    selected_customer = profile.id
                    name, phone, email = user.full_name, user.phone, user.email or ''
                else:
                    actor = self._require_staff(db)
                    if values.get('customer_id'):
                        profile = self._must(db, Customer, values['customer_id'])
                        if not phones_match(profile.phone, phone):
                            raise ValueError('SĐT không trùng với hồ sơ đã chọn.')
                        selected_customer = profile.id
                        name, phone, email = profile.full_name, profile.phone, profile.email
            else:
                if not email:
                    raise ValueError('Đặt phòng online không đăng nhập cần Gmail để nhận OTP.')
                email_otp.consume_otp(db, email, 'guest_booking', values.get('guest_otp', ''))
            booking = business.create_booking(db, name=name, phone=phone,
                email=email, room_id=int(values['room_id']),
                checkin=start, checkout=end, guests=catalog.positive_int(values['guests'], 1, 30),
                notes=values.get('notes', ''), status='confirmed' if actor else 'pending',
                actor_id=actor, customer_id=selected_customer,
                promotion_code=values.get('promotion_code', ''),
                expected_nightly_price=values.get('nightly_price'), online_payment=online_payment and not actor)
            if online_payment and not actor and not self.user:
                codes = getattr(self, '_guest_payment_codes', set())
                codes.add(booking.code)
                self._guest_payment_codes = codes
            return booking.code

    def lookup(self, code, phone):
        with self._session() as db:
            booking = db.scalar(select(Booking).where(Booking.code == str(code).strip().upper()))
            if not booking or not (phones_match(booking.customer.phone, phone) or booking.customer.phone == str(phone).strip()):
                raise ValueError('Không tìm thấy đơn đúng mã và số điện thoại.')
            from hotel.models.entities import BookingPaymentRequest
            request = db.get(BookingPaymentRequest, booking.id)
            dep_total = sum((d.amount for d in booking.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0')) if getattr(booking, 'deposits', None) else Decimal('0')
            has_inv = booking.invoice is not None
            inv_due = business.invoice_due(booking.invoice) if has_inv else None
            from hotel.services import booking_payment
            payment_state = booking_payment.state(booking, request) if request else None
            return {
                'id': booking.id,
                'code': booking.code, 'room': booking.room.number,
                'checkin': str(booking.checkin_date), 'checkout': str(booking.checkout_date),
                'status': business.effective_booking_status(booking), 'customer': booking.customer.full_name,
                'deposit': vnd(dep_total),
                'online_payment': bool(request),
                'online_payment_state': payment_state,
                'room_total': vnd(request.amount) if request else None,
                'has_invoice': has_inv,
                'invoice_id': booking.invoice.id if has_inv else None,
                'total_amount': vnd(booking.invoice.total_amount) if has_inv else None,
                'due': vnd(inv_due) if has_inv else None,
                'payment_status': ('Đã thanh toán đủ' if inv_due == 0 else f'Còn thiếu {vnd(inv_due)}') if has_inv else ('Đã đặt cọc' if dep_total > 0 else 'Chưa thanh toán')
            }

    def set_booking_status(self, booking_id, status, *, enforce_schedule=False):
        with self._session() as db:
            actor = self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            if enforce_schedule:
                business.validate_stay_schedule(db, booking, status)
            business.change_booking_status(db, booking, status, actor)

    def calendar(self, first_day, days=7):
        start = date.fromisoformat(first_day)
        days = catalog.positive_int(days, 1, 31)
        end = start + timedelta(days=days)
        with self._session() as db:
            self._require_staff(db)
            rooms = HotelRepository(db).rooms()
            bookings = db.scalars(select(Booking).where(
                business.active_booking_clause(),
                Booking.checkin_date < end, Booking.checkout_date > start)).all()
            headers = [(start + timedelta(days=i)).strftime('%d/%m') for i in range(days)]
            result = []
            for room in rooms:
                cells = []
                for offset in range(days):
                    day = start + timedelta(days=offset)
                    active = next((b for b in bookings if b.room_id == room.id and
                                   b.checkin_date <= day < b.checkout_date), None)
                    cells.append(active.code if active else ('—' if not room.active else 'Trống'))
                result.append({'room': room.number, 'cells': cells})
            return headers, result
