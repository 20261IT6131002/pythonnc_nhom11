from __future__ import annotations
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from sqlalchemy import select
from hotel.models.entities import (AuditLog, Booking, BookingRoom, Customer, HotelService, Invoice, Room, RoomType, User)
from hotel.repositories.catalog import HotelRepository
from hotel.services import business, catalog, chatbot, pdf_service, email_otp
from hotel.services.security import verify_password
from hotel.controllers.utils import vnd
from hotel.services.phone import phones_match


class BookingsControllerMixin:
    def transfer_preview(self, booking_id, room_id, from_room_id=None):
        from hotel.models.common import hotel_today
        with self._session() as db:
            self._require_staff(db)
            b = self._must(db,Booking,booking_id)
            source = self._must(db,Room,from_room_id or b.room_id)
            target = self._must(db,Room,room_id)
            if b.status != 'checked_in' or b.invoice or source.id not in business.assigned_room_ids(b):
                raise ValueError('Không thể chuyển phòng cho đơn này.')
            old = business.room_charge(b)
            nights = {n.day:n.amount for n in b.nightly_charges}
            delta = Decimal('0')
            d=max(hotel_today(),b.checkin_date)
            while d<b.checkout_date:
                amount=nights.get(d,b.nightly_price)
                diff=business.nightly_rate(db,target.room_type,d)-business.nightly_rate(db,source.room_type,d)
                delta += max(Decimal('0'),amount+diff)-amount
                d+=timedelta(days=1)
            return {'old':old,'new':old+delta,'delta':delta}

    def transfer_room(self, booking_id, room_id, reason='Chuyển phòng', from_room_id=None):
        from hotel.services.stays import transfer_room
        with self._session() as db:
            actor = self._require_staff(db)
            transfer_room(db, int(booking_id), int(room_id), actor, reason,
                          from_room_id=int(from_room_id) if from_room_id else None)
            db.commit()

    def transfer_options(self, booking_id, from_room_id=None):
        """Return rooms free for the remainder of an in-house booking."""
        with self._session() as db:
            self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            if booking.status != 'checked_in':
                raise ValueError('Chỉ đổi phòng cho khách đang lưu trú.')
            assignments = list(booking.room_assignments)
            current_ids = {row.room_id for row in assignments}
            source_id = int(from_room_id) if from_room_id else booking.room_id
            if source_id not in current_ids and assignments:
                raise ValueError('Phòng hiện tại không thuộc đơn lưu trú này.')
            occupied_by_booking = current_ids or {booking.room_id}
            today = date.today()
            if booking.checkout_date <= today:
                raise ValueError('Ngày trả phòng đã đến; không thể đổi sang phòng mới.')
            source = next((row for row in assignments if row.room_id == source_id), None)
            guests = source.guests if source else booking.guests
            rooms = business.find_rooms(db, today, booking.checkout_date, guests=guests)
            return [{'id': room.id, 'label': f'{room.number} - {room.room_type.name}'}
                    for room in rooms if room.id not in occupied_by_booking]

    def booking_room_options(self, booking_id):
        with self._session() as db:
            self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            assignments = list(booking.room_assignments)
            if not assignments:
                return [{'id': booking.room_id, 'label': booking.room.number}]
            return [{'id': row.room_id, 'label': row.room.number} for row in assignments]

    def prepare_early_checkout(self, booking_id):
        from hotel.models.common import hotel_today
        with self._session(read_committed=True) as db:
            actor=self._require_staff(db)
            b=self._must(db,Booking,booking_id)
            if b.status!='checked_in' or b.invoice:
                raise ValueError('Chỉ điều chỉnh trả sớm trước khi chốt hóa đơn.')
            # Keep the contracted nights and price. Actual departure is stored separately.
            return business.room_balance(db,b)

    def booking_balance(self, booking_id):
        with self._session() as db:
            self._require_staff(db)
            b = self._must(db, Booking, booking_id)
            return business.room_balance(db,b)

    def reschedule_preview(self, booking_id, checkin, checkout):
        from hotel.models.common import hotel_today
        with self._session() as db:
            self._require_staff(db)
            b=self._must(db,Booking,booking_id)
            start,end=date.fromisoformat(checkin),date.fromisoformat(checkout)
            if b.status=='checked_in':
                if start!=b.checkin_date or end<hotel_today() or end<=start:raise ValueError('Ngày đổi không hợp lệ.')
                if end < b.checkout_date:
                    raise ValueError('Không thể rút ngắn ngày trả phòng sau khi đã nhận phòng (chỉ hỗ trợ gia hạn).')
            else:business.dates_in_order(start,end)
            if (end-start).days>366:raise ValueError('Tối đa 366 đêm.')
            rooms=[self._must(db,Room,rid) for rid in business.assigned_room_ids(b)]
            preserved={n.day:n.amount for n in b.nightly_charges} or {b.checkin_date+timedelta(days=i):b.nightly_price for i in range((b.checkout_date-b.checkin_date).days)}
            new=sum((preserved.get(d,sum((business.nightly_rate(db,r.room_type,d) for r in rooms),Decimal('0'))) for d in (start+timedelta(days=i) for i in range((end-start).days))),Decimal('0'))
            old=business.room_charge(b)
            return {'old':old,'new':new,'delta':new-old}

    def reschedule(self, booking_id, checkin, checkout):
        with self._session() as db:
            actor = self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            return business.reschedule_booking(db, booking, date.fromisoformat(checkin),
                                               date.fromisoformat(checkout), actor).code

    def stay_history(self, booking_id):
        from hotel.models.entities import Stay, StayRoom
        with self._session() as db:
            self._require_staff(db)
            stay = db.scalar(select(Stay).where(Stay.booking_id == int(booking_id)))
            if not stay:
                return []
            return [{'room': row.room.number, 'started_at': row.started_at.isoformat(sep=' ', timespec='seconds'),
                     'ended_at': row.ended_at.isoformat(sep=' ', timespec='seconds') if row.ended_at else None,
                     'reason': row.reason} for row in stay.room_history]

    def request_guest_booking_otp(self, email):
        if self.user:
            raise ValueError('Đã đăng nhập thì không cần OTP đặt phòng vãng lai.')
        with self._session() as db:
            email_otp.issue_otp(db, email, 'guest_booking')

    def book(self, values, *, online_payment=False):
        if str(values.get('promotion_code') or '').strip():
            raise ValueError('GrandStay không áp dụng mã khuyến mãi.')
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
            create = (business.create_multi_room_booking if values.get('room_ids')
                      else business.create_booking)
            room_args = ({'room_ids': values['room_ids']} if values.get('room_ids')
                         else {'room_id': int(values['room_id'])})
            booking = create(db, name=name, phone=phone, email=email, **room_args,
                checkin=start, checkout=end, guests=catalog.positive_int(values['guests'], 1, 30),
                notes=values.get('notes', ''), status='pending',
                actor_id=actor, customer_id=selected_customer,
                expected_nightly_price=values.get('nightly_price'), expected_total=values.get('total'), online_payment=not bool(actor))
            if not actor and not self.user:
                codes = getattr(self, '_guest_payment_codes', set())
                codes.add(booking.code)
                self._guest_payment_codes = codes
            return booking.code

    def booking_online_ids(self):
        from hotel.models.entities import BookingPaymentRequest
        with self._session() as db:
            self._require_staff(db)
            return set(db.scalars(select(BookingPaymentRequest.booking_id)).all())

    def lookup(self, code, phone=None):
        with self._session() as db:
            booking = db.scalar(select(Booking).where(Booking.code == str(code).strip().upper()))
            if phone is None:
                user = self._require_user(db)
                if user.role != 'customer' or not booking or booking.customer.user_id != user.id:
                    raise ValueError('Không tìm thấy đơn trong lịch sử của bạn.')
            elif not booking or not (phones_match(booking.customer.phone, phone) or booking.customer.phone == str(phone).strip()):
                raise ValueError('Không tìm thấy đơn đúng mã và số điện thoại.')
            from hotel.models.entities import BookingPaymentRequest
            request = db.get(BookingPaymentRequest, booking.id)
            dep_total = sum((d.amount for d in booking.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0')) if getattr(booking, 'deposits', None) else Decimal('0')
            has_inv = booking.invoice is not None
            inv_due = business.invoice_due(booking.invoice) if has_inv else None
            from hotel.services import booking_payment
            payment_state = booking_payment.state(booking, request) if request else None
            rooms = [assignment.room for assignment in booking.room_assignments] or [booking.room]
            return {
                'id': booking.id,
                'code': booking.code, 'room': ', '.join(room.number for room in rooms),
                'room_type': rooms[0].room_type.name if len(rooms) == 1 else '\n'.join(
                    f'{room.number}: {room.room_type.name}' for room in rooms),
                'checkin': str(booking.checkin_date), 'checkout': str(booking.checkout_date),
                'status': business.effective_booking_status(booking), 'customer': booking.customer.full_name,
                'deposit': vnd(dep_total),
                'online_payment': bool(request),
                'online_payment_state': payment_state,
                'room_total': vnd(business.room_balance(db, booking)['total']),
                'room_balance_due': vnd(business.room_balance(db,booking)['due']),
                'room_excess': vnd(business.room_balance(db,booking)['excess']),
                'has_invoice': has_inv,
                'invoice_id': booking.invoice.id if has_inv else None,
                'total_amount': vnd(booking.invoice.total_amount) if has_inv else None,
                'due': vnd(inv_due) if has_inv else None,
                'payment_status': ('Đã thanh toán đủ' if inv_due == 0 else f'Còn thiếu {vnd(inv_due)}') if has_inv else ('Đã thanh toán đủ tiền phòng' if business.room_prepayment_due(db, booking) == 0 else ('Thanh toán một phần' if dep_total > 0 else 'Chưa thanh toán'))
            }

    def cancel_own_booking(self, code, reason, acknowledge=False):
        if acknowledge is not True or not str(reason).strip() or len(str(reason).strip())>500:
            raise ValueError('Nhập lý do (tối đa 500 ký tự) và xác nhận chính sách không hoàn tiền.')
        with self._session(read_committed=True) as db:
            user=self._require_user(db)
            if user.role!='customer':raise PermissionError('Chỉ khách hàng được hủy đơn của mình.')
            b=db.scalar(select(Booking).where(Booking.code==str(code).strip().upper()).with_for_update())
            if not b or b.customer.user_id!=user.id:raise PermissionError('Không tìm thấy đơn thuộc tài khoản.')
            if b.status=='cancelled':return
            if b.status not in ('pending','confirmed'):raise ValueError('Chỉ hủy đơn trước khi nhận phòng.')
            from hotel.models.entities import BookingPaymentRequest
            req=db.get(BookingPaymentRequest,b.id)
            from hotel.services.booking_payment import unresolved
            if b.status=='pending' and unresolved(req):
                raise ValueError('Đang có giao dịch ngân hàng chưa có kết quả. Liên hệ lễ tân trước khi hủy.')
            business.log_event(db,user.id,'booking.customer_cancel',f'{b.code}: {str(reason).strip()}')
            business.change_booking_status(db,b,'cancelled',user.id)

    def set_booking_status(self, booking_id, status, *, enforce_schedule=False, allow_early=False):
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            # enforce_schedule retained for compatibility; check-in is always enforced in business.
            if status == 'checked_out' and enforce_schedule:
                business.validate_stay_schedule(db, booking, status, allow_early=allow_early)
            business.change_booking_status(db, booking, status, actor, allow_early=allow_early)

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
            by_room = {}
            for booking in bookings:
                assigned = [item.room_id for item in booking.room_assignments] or [booking.room_id]
                for room_id in assigned:
                    by_room.setdefault(room_id, []).append(booking)
            headers = [(start + timedelta(days=i)).strftime('%d/%m') for i in range(days)]
            result = []
            for room in rooms:
                cells = []
                for offset in range(days):
                    day = start + timedelta(days=offset)
                    active = next((b for b in by_room.get(room.id, []) if
                                   b.checkin_date <= day < b.checkout_date), None)
                    cells.append(active.code if active else ('—' if not room.active else 'Trống'))
                result.append({'room': room.number, 'cells': cells})
            return headers, result
