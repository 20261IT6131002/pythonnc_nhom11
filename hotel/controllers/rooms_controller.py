from __future__ import annotations
from hotel.controllers.room_presentation import display_album, enrich_room
from hotel.controllers.room_presentation import room_presentation, save_room_presentation, enrich_room, album_from, RoomPresentation
from datetime import date, timedelta
from hotel.models.common import hotel_today
from pathlib import Path
from sqlalchemy import select
from hotel.models.entities import (AuditLog, Booking, Customer, HotelService, Invoice, Room, RoomType, User)
from hotel.repositories.catalog import HotelRepository
from hotel.services import business, catalog, chatbot, pdf_service
from hotel.services.security import verify_password
from hotel.controllers.utils import vnd
from hotel.models.rooms import Amenity, RoomImage, RoomRate


class RoomsControllerMixin:
    room_presentation = room_presentation
    save_room_presentation = save_room_presentation

    def save_amenity(self, name, description='', amenity_id=None):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            return catalog.save_amenity(db, actor, name, description, amenity_id)

    def delete_amenity(self, amenity_id):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            catalog.delete_amenity(db, actor, amenity_id)

    def save_room_image(self, room_type_id, image_url, caption='', image_id=None):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            return catalog.save_room_image(db, actor, room_type_id, image_url, caption, image_id)

    def delete_room_image(self, image_id):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            catalog.delete_room_image(db, actor, image_id)

    def save_room_rate(self, room_type_id, start_date, end_date, price, rate_kind='season', rate_id=None):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            return catalog.save_room_rate(db, actor, room_type_id, start_date, end_date,
                                          price, rate_kind, rate_id)

    def room_rates(self, room_type_id):
        with self._session() as db:
            self._require_staff(db, admin=True)
            rows = db.scalars(select(RoomRate).where(
                RoomRate.room_type_id == int(room_type_id)).order_by(
                    RoomRate.start_date, RoomRate.rate_kind)).all()
            return [{'id': row.id, 'start_date': str(row.start_date),
                     'end_date': str(row.end_date), 'price': str(row.nightly_price),
                     'rate_kind': row.rate_kind} for row in rows]

    def delete_room_rate(self, rate_id):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            catalog.delete_room_rate(db, actor, rate_id)

    def public_room_album(self, room_id):
        with self._session() as db:
            room = db.get(Room, int(room_id))
            if room is None or not room.active:
                return []
            return display_album(db, room.id, room.room_type_id)

    def room_images(self, room_type_id):
        with self._session() as db:
            self._require_staff(db, admin=True)
            rows = db.scalars(select(RoomImage).where(
                RoomImage.room_type_id == int(room_type_id)).order_by(
                    RoomImage.sort_order, RoomImage.id)).all()
            return [{'id': row.id, 'image_url': row.image_url, 'caption': row.caption}
                    for row in rows]

    def amenity_options(self):
        with self._session() as db:
            self._require_staff(db)
            return [{'id': row.id, 'name': row.name} for row in
                    db.scalars(select(Amenity).order_by(Amenity.name)).all()]

    def room_type_amenities(self, room_type_id):
        with self._session() as db:
            self._require_staff(db, admin=True)
            room_type = self._must(db, RoomType, room_type_id)
            selected = {row.id for row in room_type.amenities}
            return [{'id': row.id, 'name': row.name, 'description': row.description,
                     'selected': row.id in selected} for row in
                    db.scalars(select(Amenity).order_by(Amenity.name)).all()]

    def set_room_type_amenities(self, room_type_id, amenity_ids):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            room_type = self._must(db, RoomType, room_type_id)
            ids = {int(value) for value in amenity_ids}
            rows = db.scalars(select(Amenity).where(Amenity.id.in_(ids))).all() if ids else []
            if len(rows) != len(ids):
                raise ValueError('Một tiện nghi được chọn không còn tồn tại.')
            room_type.amenities = rows
            catalog.log_event(db, actor, 'room_type.amenities', room_type.name)
            db.commit()

    def save_type(self, values, row_id=None):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            if row_id:
                catalog.edit_type(db, actor, self._must(db, RoomType, row_id),
                                  values['capacity'], values['price'], values.get('description', ''),
                                  values.get('area_sqm', '0'))
            else:
                catalog.add_type(db, actor, values['name'], values['capacity'],
                                 values['price'], values.get('description', ''),
                                 values.get('area_sqm', '0'))

    def save_room(self, values, row_id=None):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            if row_id:
                catalog.edit_room(db, actor, self._must(db, Room, row_id),
                                  values['type_id'], values['floor'])
            else:
                catalog.add_room(db, actor, values['number'], values['type_id'], values['floor'])

    def toggle_room(self, row_id):
        with self._session() as db:
            actor = self._require_staff(db, admin=True)
            catalog.toggle_room(db, actor, self._must(db, Room, row_id))

    def available_room_count(self, checkin, checkout, room_type_id=None):
        start, end = date.fromisoformat(checkin), date.fromisoformat(checkout)
        with self._session() as db:
            return len(list(business.find_rooms(db, start, end, guests=1, room_type_id=room_type_id)))

    def available(self, checkin, checkout, guests=1, room_type_id=None,
                  amenity_id=None, min_price=None, max_price=None):
        start, end = date.fromisoformat(checkin), date.fromisoformat(checkout)
        guests = catalog.positive_int(guests, 1, 30)
        with self._session() as db:
            nights = (end - start).days
            result = []
            for x in business.find_rooms(db, start, end, guests=guests,
                                         room_type_id=room_type_id, amenity_id=amenity_id):
                image = db.scalar(select(RoomImage.image_url).where(
                    RoomImage.room_type_id == x.room_type_id).order_by(
                        RoomImage.sort_order, RoomImage.id).limit(1))
                average_price = business.booking_total_price(db, x.room_type, start, end) / nights
                minimum = catalog.money(min_price) if str(min_price or '').strip() else None
                maximum = catalog.money(max_price) if str(max_price or '').strip() else None
                if minimum is not None and average_price < minimum:
                    continue
                if maximum is not None and average_price > maximum:
                    continue
                result.append(enrich_room(db, x.id, {'id': x.id, 'number': x.number, 'type': x.room_type.name,
                     'floor': x.floor, 'description': x.room_type.description,
                     'capacity': x.room_type.capacity,
                     'area_sqm': str(x.room_type.area_sqm or 0),
                     'amenities': [amenity.name for amenity in x.room_type.amenities],
                     'image_path': image,
                     'nightly_price': average_price,
                     'price': vnd(average_price)}))
            return result

    def public_room_catalog(self, checkin, checkout, room_type_id=None):
        """Read-only catalogue, including unavailable active rooms for the chosen dates."""
        start, end = date.fromisoformat(checkin), date.fromisoformat(checkout)
        business.dates_in_order(start, end)
        nights = (end - start).days
        with self._session() as db:
            rooms = business.find_rooms(db, guests=1, room_type_id=room_type_id)
            available_ids = {r.id for r in business.find_rooms(
                db, start, end, guests=1, room_type_id=room_type_id)}
            result = []
            checkin_time = business._configured_time(db, 'checkin_time', '14:00').strftime('%H:%M')
            checkout_time = business._configured_time(db, 'checkout_time', '12:00').strftime('%H:%M')
            for x in rooms:
                t = x.room_type
                image = db.scalar(select(RoomImage.image_url).where(
                    RoomImage.room_type_id == t.id).order_by(
                    RoomImage.sort_order, RoomImage.id).limit(1))
                total = business.booking_total_price(db, t, start, end)
                average = total / nights
                result.append(dict(id=x.id, number=x.number, type=t.name,
                    floor=x.floor, description=t.description, capacity=t.capacity,
                    area_sqm=str(t.area_sqm or 0), amenities=[a.name for a in t.amenities],
                    image_path=image, nightly_price=average, price=vnd(average),
                    stay_total=total, bookable=x.id in available_ids,
                    checkin_time=checkin_time, checkout_time=checkout_time))
            return result

    def room_map(self, on_date=None):
        day = date.fromisoformat(on_date) if on_date else hotel_today()
        with self._session() as db:
            self._require_staff(db)
            rooms = HotelRepository(db).rooms()
            bookings = db.scalars(select(Booking).where(
                business.active_booking_clause(), ((Booking.checkin_date <= day) & (Booking.checkout_date > day)) | ((Booking.status == 'checked_in') if day == hotel_today() else False))).all()
            by_room = {}
            for booking in bookings:
                assigned = [item.room_id for item in booking.room_assignments] or [booking.room_id]
                for room_id in assigned:
                    by_room.setdefault(room_id, []).append(booking)
            result = []
            for room in rooms:
                candidates = by_room.get(room.id, [])
                booking = next((b for b in candidates if b.status == 'checked_in'), next(iter(candidates), None))
                status = ('inactive' if not room.active else
                          'occupied' if booking and booking.status == 'checked_in' and day == hotel_today() else
                          'reserved' if booking else 'available')
                image = db.scalar(select(RoomImage.image_url).where(
                    RoomImage.room_type_id == room.room_type_id).order_by(
                        RoomImage.sort_order, RoomImage.id).limit(1))
                result.append(enrich_room(db, room.id, {'id': room.id, 'number': room.number,
                    'type': room.room_type.name, 'floor': room.floor,
                    'capacity': room.room_type.capacity,
                    'area_sqm': str(room.room_type.area_sqm or 0),
                    'image_path': image, 'status': status,
                    'booking_code': booking.code if booking else '',
                    'customer': booking.customer.full_name if booking else ''}))
            return result

    def quote_rooms(self, room_ids, checkin, checkout, guests):
        from decimal import Decimal
        start, end = date.fromisoformat(checkin), date.fromisoformat(checkout)
        business.dates_in_order(start,end)
        ids = sorted({int(i) for i in room_ids})
        count = catalog.positive_int(guests,1,30)
        if not ids or len(ids)>20 or len(ids)>count or (end-start).days>366:
            raise ValueError('Số phòng hoặc thời gian lưu trú không hợp lệ.')
        with self._session() as db:
            rooms = [self._must(db,Room,rid) for rid in ids]
            if sum(room.room_type.capacity for room in rooms)<count:
                raise ValueError('Phòng không đủ sức chứa.')
            for room in rooms:
                if not room.active or db.scalar(business.conflicting_query(room.id,start,end).limit(1)):
                    raise ValueError('Phòng không còn khả dụng. Vui lòng tìm lại.')
            rows=[]
            for i in range((end-start).days):
                day=start+timedelta(days=i)
                rows.append({'day':str(day),'amount':sum((business.nightly_rate(db,room.room_type,day) for room in rooms),Decimal('0'))})
            total=sum((row['amount'] for row in rows),Decimal('0'))
            return {'nights':rows,'total':total,'average':business.money(total/len(rows))}

    def public_room_catalog(self, checkin, checkout, room_type_id=None):
        """List active rooms, flag conflicts for the entire requested stay."""
        from hotel.controllers.room_presentation import enrich_room
        start, end = date.fromisoformat(checkin), date.fromisoformat(checkout)
        if end <= start:
            raise ValueError('Ngày trả phòng phải sau ngày nhận phòng.')
        with self._session() as db:
            free_ids = {r.id for r in business.find_rooms(db, start, end, guests=1,
                                                         room_type_id=room_type_id)}
            all_rooms = business.find_rooms(db, guests=1, room_type_id=room_type_id)
            results = []
            for room in all_rooms:
                rt = room.room_type
                average = business.booking_total_price(db, rt, start, end) / (end-start).days
                results.append(enrich_room(db, room.id, {
                    'id': room.id, 'number': room.number, 'type': rt.name,
                    'floor': room.floor, 'description': rt.description,
                    'capacity': rt.capacity, 'area_sqm': str(rt.area_sqm or 0),
                    'amenities': [a.name for a in rt.amenities], 'image_path': None,
                    'nightly_price': average, 'price': vnd(average),
                    'bookable': room.id in free_ids,
                }))
            return results

