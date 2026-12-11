from __future__ import annotations
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload
from hotel.controllers.utils import vnd
from hotel.models.entities import Booking, BookingRoom, HotelService, User
from hotel.repositories.services import ServiceRepository
from hotel.services import business, catalog, service_categories, service_orders, service_presentation
from hotel.services.operations_p1 import deadline_label


class ServicesControllerMixin:
    @staticmethod
    def _locked_service(db, row_id):
        service = db.scalar(select(HotelService).where(HotelService.id == int(row_id)).with_for_update())
        if service is None:
            raise ValueError('Dịch vụ không tồn tại.')
        return service

    def service_categories(self):
        with self._session() as db:
            self._require_staff(db)
            return [{'id': row.id, 'name': row.name} for row in ServiceRepository(db).categories()]

    def save_service_category(self, name, row_id=None):
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db, admin=True)
            return service_categories.save_category(db, actor, name, row_id)

    def save_service(self, values, row_id=None):
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db, admin=True)
            service = self._locked_service(db, row_id) if row_id is not None else None
            details = {key: values[key] for key in service_orders.details_values(None) if key in values}
            return catalog.save_service(db, actor, service,
                values['name'], values['price'], values.get('active', True),
                category_id=values.get('category_id'), category=values.get('category'), **details)

    def delete_service(self, row_id):
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db, admin=True)
            catalog.delete_service(db, actor, self._locked_service(db, row_id))

    def add_usage(self, booking_id, service_id, quantity):
        raise ValueError('Dịch vụ mới phải tạo yêu cầu, thanh toán đủ rồi hoàn thành. Không ghi phí trực tiếp.')

    def service_catalog(self, public=False):
        with self._session() as db:
            if not public:
                self._require_staff(db)
            records = ServiceRepository(db).catalog(active_only=public)
            presentation = service_presentation.presentation_map(db, [row.id for row, _, _ in records])
            return [dict(id=row.id, name=row.name, price=str(row.price), price_label=vnd(row.price),
                         active=row.active, category_id=category.id if category else None,
                         category=category.name if category else service_categories.legacy_category(
                             row.name, details.category if details else None),
                         schedule_label='Có' if details and details.requires_schedule else 'Không',
                         **service_orders.details_values(details), **presentation[row.id])
                    for row, details, category in records]

    def save_service_presentation(self, service_id, values, photos=None):
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db, admin=True)
            service = self._locked_service(db, service_id)
            service_presentation.update(db, service, values, photos)
            business.log_event(db, actor, 'service.presentation.save', service.name)
            db.commit()

    def service_photo(self, service_id, photo_id, *, public=True):
        with self._session() as db:
            if not public:
                self._require_staff(db)
            return service_presentation.photo(db, service_id, photo_id, public=public)

    def service_bookings(self):
        with self._session() as db:
            user = self._require_user(db)
            service_orders.require_request_access(user)
            query = select(Booking).where(Booking.status == 'checked_in', ~Booking.invoice.has()).options(
                joinedload(Booking.customer), joinedload(Booking.room),
                selectinload(Booking.room_assignments).joinedload(BookingRoom.room))
            rows = [{'id': row.id, 'code': row.code, 'room': room.number,
                     'customer': row.customer.full_name}
                    for row in db.scalars(query) for room in service_orders.service_rooms(row)]
            return sorted(rows, key=lambda row: (row['room'], row['code']))

    def request_service(self, booking_id, service_id, quantity, *, room_number=None,
                        scheduled_at='', notes='', request_token=None, expected_price=None):
        with self._session(read_committed=True) as db:
            user = self._require_user(db)
            return service_orders.request_service(db, booking_id, service_id, quantity, user.id,
                room_number=room_number, scheduled_at=scheduled_at, notes=notes, request_token=request_token, expected_price=expected_price)

    def request_services_online(self, booking_id, room_number, items):
        """Submit a customer cart atomically; never use the staff-only counter path."""
        if not isinstance(items, list) or not 1 <= len(items) <= 50:
            raise ValueError('Chọn từ 1 đến 50 dòng dịch vụ.')
        tokens = [str(i['request_token']) for i in items]
        if any(not t or len(t) > 64 for t in tokens) or len(set(tokens)) != len(tokens):
            raise ValueError('Mã yêu cầu không hợp lệ.')
        if not str(room_number or '').strip():
            raise ValueError('Hãy chọn phòng sử dụng dịch vụ.')
        with self._session(read_committed=True) as db:
            user = self._require_user(db)
            if user.role != 'customer':
                raise PermissionError('Chỉ khách hàng được gửi giỏ dịch vụ online.')
            try:
                service_orders.locked_booking(db, booking_id)
                ids = [None] * len(items)
                for index, item in sorted(enumerate(items), key=lambda pair: int(pair[1]['service_id'])):
                    ids[index] = service_orders.request_service(
                        db, booking_id, item['service_id'], item['quantity'], user.id,
                        room_number=room_number, scheduled_at=item.get('scheduled_at', ''),
                        notes=item.get('notes', ''), request_token=tokens[index],
                        expected_price=item['expected_price'], _commit=False)
                db.commit()
                return ids
            except Exception:
                db.rollback()
                raise

    def request_services_at_counter(self, booking_id, room_number, items):
        """Create the entire cart or none; prices and capacity checked by existing rules."""
        if not items or len(items)>50 or len({i['request_token'] for i in items})!=len(items):
            raise ValueError('Chọn từ 1 đến 50 dòng dịch vụ hợp lệ.')
        with self._session(read_committed=True) as db:
            user=self._require_user(db)
            service_orders.require_request_access(user)
            service_orders.locked_booking(db,booking_id)
            ids=[]
            for item in sorted(items,key=lambda r:int(r['service_id'])):
                ids.append(service_orders.request_service(db,booking_id,item['service_id'],item['quantity'],user.id,
                    room_number=room_number,scheduled_at=item.get('scheduled_at',''),notes=item.get('notes',''),
                    request_token=item['request_token'],expected_price=item['expected_price'],_commit=False))
            db.commit()
            return ids

    def collect_services_at_counter(self, order_ids, amount, method, reference=''):
        from hotel.services import service_payment
        with self._session(read_committed=True) as db:
            user=self._require_user(db)
            return service_payment.counter_batch(db,order_ids,user.id,amount,method,reference)

    def service_orders(self, booking_id=None, *, query='', status='', date_from='', date_to=''):
        self.expire_services()
        with self._session() as db:
            user = self._require_user(db)
            service_orders.require_request_access(user)
            filters = service_orders.order_filters(query, status, date_from, date_to)
            return [{'id': row.id, 'booking_id': row.booking_id, 'code': code, 'customer': name,
                     'room': room, 'created_at': service_orders.local_timestamp(row.created_at),
                     'service': row.service_name, 'quantity': row.quantity, 'price': str(row.unit_price),
                     'amount': vnd(row.unit_price * row.quantity), 'status': row.status,
                     'scheduled_at': str(row.scheduled_at or ''), 'notes': row.notes,
                     'amount_raw': str(row.unit_price * row.quantity),
                     'payment_deadline': deadline_label(db,row),
                     'status_label': {'pending':'Chờ xác nhận','confirmed':'Chờ thanh toán','paid':'Đã thanh toán','in_progress':'Đang phục vụ','completed':'Hoàn thành','cancelled':'Đã hủy'}.get(row.status,row.status),
                     'source_label': 'Online' if row.requested_by and db.get(User,row.requested_by) and db.get(User,row.requested_by).role=='customer' else 'Tại quầy / cũ'}
                    for row, code, name, room in ServiceRepository(db).orders(user, booking_id, **filters)]

    def expire_services(self):
        from hotel.services.operations_p1 import sweep
        with self._session() as db:
            self._require_user(db)
        sweep(self.session_factory)

    def booking_service_details(self, booking_id):
        self.expire_services()
        with self._session() as db:
            user = self._require_user(db)
            details = service_orders.booking_details(db, self._must(db, Booking, booking_id), user.id)
            money_fields = ('room_total', 'service_total', 'open_total', 'prepaid_open', 'discount', 'total', 'paid', 'due')
            return dict(details, **{field: vnd(details[field]) for field in money_fields},
                        rows=[dict(row, unit_price=vnd(row['unit_price']), amount=vnd(row['amount']))
                              for row in details['rows']])

    def set_service_order_status(self, order_id, status):
        with self._session(read_committed=True) as db:
            user = self._require_user(db)
            return service_orders.change_status(db, order_id, status, user.id)

    def service_payment_status(self, order_id):
        self.expire_services()
        from hotel.services import service_payment
        with self._session() as db:
            user=self._require_user(db)
            _,_,order,row=service_payment.locked(db,order_id,user.id)
            return service_payment.snapshot(order,row,db)

    def collect_service_payment(self, order_id, amount, method, reference=''):
        from hotel.services import service_payment
        with self._session(read_committed=True) as db:
            user=self._require_user(db)
            return service_payment.counter(db,order_id,user.id,amount,method,reference)

    def start_service_payment(self, order_id, return_url):
        from hotel.services import service_payment
        with self._session(read_committed=True) as db:
            user=self._require_user(db)
            return service_payment.start(db,order_id,user.id,return_url)

    def complete_service_payment(self, order_id, params):
        from hotel.services import service_payment
        with self._session(read_committed=True) as db:
            user=self._require_user(db)
            return service_payment.complete(db,order_id,user.id,params)
