from __future__ import annotations
from hotel.controllers.room_presentation import type_cover, enrich_room
from hotel.controllers.room_presentation import enrich_room
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from sqlalchemy import select
from hotel.models.common import hotel_local_time
from hotel.models.entities import (AuditLog, Booking, BookingDeposit, Customer,
                                   HotelService, Invoice, Payment, Refund, Room,
                                   RoomType, User)
from hotel.repositories.catalog import HotelRepository
from hotel.services import business, catalog, chatbot, finance_mailer, pdf_service
from hotel.services.security import verify_password
from hotel.controllers.utils import vnd
from hotel.models.n1_core import Employee
from hotel.models.customer_services import InvoiceCustomerSnapshot
from hotel.models.rooms import RoomImage


class CatalogControllerMixin:
    def choices(self, kind):
        with self._session() as db:
            repo = HotelRepository(db)
            if kind == 'types':
                return [(r.id, f'{r.id} - {r.name}') for r in repo.types()]
            if kind == 'rooms':
                return [(r.id, f'{r.id} - Phòng {r.number} ({r.room_type.name})')
                        for r in repo.rooms() if r.active]
            if kind == 'services':
                return [(r.id, f'{r.id} - {r.name}') for r in repo.services() if r.active]
            if kind == 'stays':
                self._require_staff(db)
                return [(r.id, f'{r.id} - {r.code} / {r.customer.full_name}')
                        for r in repo.bookings() if r.status == 'checked_in' and r.invoice is None]
            raise ValueError('Danh mục không hỗ trợ.')

    def public_types(self):
        with self._session() as db:
            return [{'id': x.id, 'name': x.name, 'capacity': x.capacity,
                     'price': vnd(x.nightly_price), 'description': x.description,
                     'image_path': type_cover(db, x.id)}
                    for x in HotelRepository(db).types()]

    def public_services(self):
        with self._session() as db:
            return [{'name': x.name, 'price': vnd(x.price)}
                    for x in HotelRepository(db).services() if x.active]

    def table(self, kind):
        with self._session() as db:
            self._require_staff(db, admin=(kind in ('users', 'logs', 'refunds')))
            repo = HotelRepository(db)
            if kind == 'types':
                return [{'id': x.id, 'name': x.name, 'capacity': x.capacity,
                         'area_sqm': str(x.area_sqm or 0), 'price': str(x.nightly_price),
                         'description': x.description} for x in repo.types()]
            if kind == 'rooms':
                rows = []
                for x in repo.rooms():
                    image = db.scalar(select(RoomImage.image_url).where(
                        RoomImage.room_type_id == x.room_type_id).order_by(
                            RoomImage.sort_order, RoomImage.id).limit(1))
                    rows.append({'id': x.id, 'number': x.number, 'type': x.room_type.name,
                                 'type_id': x.room_type_id, 'floor': x.floor, 'active': x.active,
                                 'image_path': enrich_room(db, x.id, {'image_path': image})['image_path'], 'price': str(x.room_type.nightly_price)})
                return rows
            if kind == 'customers':
                return [{'id': x.id, 'name': x.full_name, 'phone': x.phone,
                         'email': x.email, 'document_no': x.document_no,
                         'linked': 'Đã liên kết' if x.user_id else 'Khách tại quầy'}
                        for x in repo.customers()]
            if kind == 'bookings':
                rows = []
                from hotel.models.entities import BookingPaymentRequest
                from hotel.services import booking_payment
                for x in repo.bookings():
                    request = db.get(BookingPaymentRequest,x.id)
                    dep = sum((d.amount for d in x.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0')) if getattr(x, 'deposits', None) else Decimal('0')
                    deposit_label = f"Đã thu {vnd(dep)}" if dep > 0 else "Chưa thu"
                    if request:
                        pay_state=booking_payment.state(x,request)
                        deposit_label={'awaiting':'Chờ thanh toán','submitted':'Chờ kết quả ngân hàng','rejected':'Chưa xác minh','verified':f'Đã thu {vnd(dep)}','expired':'Hết hạn','cancelled':'Đã hủy'}.get(pay_state,deposit_label)
                    rows.append({
                        'id': x.id, 'code': x.code, 'customer': x.customer.full_name,
                        'phone': x.customer.phone, 'customer_id': x.customer_id,
                        'room': ', '.join(item.room.number for item in x.room_assignments) if x.room_assignments else x.room.number,
                        'checkin': str(x.checkin_date), 'checkout': str(x.checkout_date),
                        'checked_in_at': x.checked_in_at.isoformat(sep=' ', timespec='seconds') if x.checked_in_at else '',
                        'checked_out_at': x.checked_out_at.isoformat(sep=' ', timespec='seconds') if x.checked_out_at else '',
                        'guests': x.guests, 'status': business.effective_booking_status(x),
                        'deposit': deposit_label,
                        'room_payment_due': str(business.room_prepayment_due(db,x)),
                        'online_payment': bool(request),
                        'online_payment_state': booking_payment.state(x,request) if request else None,
                        'estimate': vnd(business.room_charge(x))
                    })
                return rows
            if kind == 'services':
                return [{'id': x.id, 'name': x.name, 'price': str(x.price),
                         'active': x.active} for x in repo.services()]
            if kind == 'invoices':
                snapshots = {row.invoice_id: row for row in db.scalars(select(InvoiceCustomerSnapshot)).all()}
                rows = []
                for x in repo.invoices():
                    b = x.booking
                    due = business.invoice_due(x)
                    dep_total = sum((d.amount for d in b.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0')) if b and getattr(b, 'deposits', None) else Decimal('0')
                    paid_total = x.total_amount - due
                    status = 'Đã thanh toán đủ' if due == 0 else f'Còn thiếu {vnd(due)}'
                    customer_email = (snapshots[x.id].email if x.id in snapshots and snapshots[x.id].email
                                      else (finance_mailer.resolve_customer_email(b) if b else ''))
                    rows.append({
                        'id': x.id, 'code': b.code if b else '-',
                        'customer': (snapshots[x.id].full_name if x.id in snapshots else (b.customer.full_name if b and b.customer else '-')),
                        'customer_email': customer_email,
                        'room': vnd(x.room_amount), 'services': vnd(x.services_amount),
                        'discount': vnd(x.discount_amount),
                        'deposit': vnd(dep_total),
                        'total': vnd(x.total_amount), 'paid': vnd(paid_total),
                        'due': vnd(due), 'status': status
                    })
                return rows
            if kind == 'deposits':
                deposits = db.scalars(select(BookingDeposit).order_by(BookingDeposit.id.desc())).all()
                return [{'id': d.id, 'booking_id': d.booking_id,
                         'code': d.booking.code if d.booking else '-',
                         'customer': d.booking.customer.full_name if d.booking and d.booking.customer else '-',
                         'customer_email': finance_mailer.resolve_customer_email(d.booking) if d.booking else '',
                         'room': business.assigned_room_numbers(d.booking) if d.booking else '-',
                         'amount': vnd(d.amount), 'method': d.method, 'reference': d.reference,
                         'status': 'Đã nhận' if d.status == 'paid' else 'Đã cấn trừ' if d.status == 'applied' else 'Đã hoàn (lịch sử)' if d.status == 'refunded' else d.status,
                         'date': hotel_local_time(d.created_at).strftime('%Y-%m-%d %H:%M')}
                        for d in deposits]
            if kind == 'refunds':
                refunds = db.scalars(select(Refund).order_by(Refund.id.desc())).all()
                return [{'id': r.id, 'booking_id': r.booking_id,
                         'code': r.booking.code if r.booking else '-',
                         'customer': r.booking.customer.full_name if r.booking and r.booking.customer else '-',
                         'customer_email': finance_mailer.resolve_customer_email(r.booking) if r.booking else '',
                         'amount': vnd(r.amount), 'method': r.method, 'reason': r.reason,
                         'status': 'Đã hoàn tất' if r.status == 'completed' else r.status,
                         'date': hotel_local_time(r.created_at).strftime('%Y-%m-%d %H:%M')}
                        for r in refunds]
            if kind == 'users':
                users = repo.users()
                employees = {x.user_id: x for x in db.scalars(select(Employee)).all()}
                return [{'id': x.id, 'username': x.username, 'name': x.full_name,
                         'role': x.role, 'active': x.active,
                         'account_status': ('Ngừng sử dụng' if x.archived_at else
                                            'Đã khóa' if not x.active else
                                            'Chờ đổi mật khẩu' if x.must_change_password else
                                            'Hoạt động'),
                         'email': x.email or '',
                         'phone': x.phone or (employees[x.id].phone if x.id in employees else ''),
                         'position': employees[x.id].position if x.id in employees else ''}
                        for x in users]
            if kind == 'logs':
                return [{'id': x.id, 'date': str(x.created_at), 'actor': x.actor_id or '-',
                         'action': x.action, 'details': x.details} for x in repo.logs()]
            raise ValueError('Loại bảng không hợp lệ.')

    def admin_overview(self):
        """Admin snapshot from real hotel data; no new schema or duplicate billing."""
        from sqlalchemy import func
        from hotel.services import finance, booking_payment
        from hotel.models.common import hotel_today
        from hotel.models.entities import BookingPaymentRequest
        with self._session() as db:
            self._require_staff(db, admin=True)
            today = hotel_today()
            total = db.scalar(select(func.count()).select_from(Room).where(Room.active.is_(True))) or 0
            occupied = len(business.occupied_room_ids(db) & set(db.scalars(select(Room.id).where(Room.active.is_(True))).all()))
            arrivals = db.scalar(select(func.count()).select_from(Booking).where(Booking.checkin_date == today, Booking.status == 'confirmed')) or 0
            departures = db.scalar(select(func.count()).select_from(Booking).where(Booking.checkout_date <= today, Booking.status == 'checked_in')) or 0
            pending = sum(business.effective_booking_status(b) == 'pending' for b in db.scalars(select(Booking).where(Booking.status == 'pending')).all())
            report = finance.comprehensive_financial_report(db, today, today)
            payment_queue = sum(booking_payment.state(b, row) in ('submitted', 'expired')
                                for b, row in db.execute(select(Booking, BookingPaymentRequest).join(BookingPaymentRequest, Booking.id == BookingPaymentRequest.booking_id).where(BookingPaymentRequest.status == 'submitted')).all())
            recent = db.scalars(select(Booking).order_by(Booking.id.desc()).limit(10)).all()
            return {'rooms': total, 'occupied': occupied, 'occupancy': f'{occupied / total * 100:.1f}%' if total else '—',
                    'net': vnd(report['net_revenue']), 'payment_queue': payment_queue, 'arrivals': arrivals, 'departures': departures, 'pending': pending,
                    'recent': [{'id': b.id, 'code': b.code, 'customer': b.customer.full_name, 'room': business.assigned_room_numbers(b),
                                'status': business.effective_booking_status(b)} for b in recent]}

    def frontdesk_overview(self):
        from hotel.services.frontdesk import snapshot
        with self._session() as db:
            self._require_staff(db)
            return snapshot(db)

    def dashboard(self):
        with self._session() as db:
            self._require_staff(db)
            repo = HotelRepository(db)
            today = date.today()
            _, today_total = business.revenue_summary(db, today, today)
            return {'rooms': len([r for r in repo.rooms() if r.active]),
                    'customers': repo.count(Customer), 'bookings': repo.count(Booking),
                    'staying': repo.count_bookings_with_status('checked_in'),
                    'revenue': vnd(today_total), 'recent': [
                        (b.code, b.customer.full_name, business.assigned_room_numbers(b),
                         business.effective_booking_status(b))
                        for b in repo.bookings()[:10]]}
