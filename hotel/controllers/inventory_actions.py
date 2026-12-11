"""Admin-only inventory actions; preserve reservations and audit trail."""
from sqlalchemy import select, or_
from hotel.models.rooms import Room, RoomType
from hotel.models.bookings import Booking, BookingRoom
from hotel.services import business, catalog


def archive_inventory_room(self, room_id):
    with self._session(read_committed=True) as db:
        actor=self._require_staff(db,admin=True)
        room=db.scalar(select(Room).where(Room.id==int(room_id)).with_for_update())
        if room is None:raise ValueError('Phòng không tồn tại.')
        if not room.active:return
        active=db.scalar(select(Booking.id).where(business.active_booking_clause(),or_(Booking.room_id==room.id,Booking.id.in_(select(BookingRoom.booking_id).where(BookingRoom.room_id==room.id)))).limit(1))
        if active:raise ValueError('Phòng còn đơn hiệu lực hoặc khách đang lưu trú; không thể ngừng bán.')
        room.active=False;catalog.log_event(db,actor,'room.archive',room.number);db.commit()


def delete_inventory_type(self, type_id):
    with self._session(read_committed=True) as db:
        actor=self._require_staff(db,admin=True)
        t=db.scalar(select(RoomType).where(RoomType.id==int(type_id)).with_for_update())
        if t is None:raise ValueError('Loại phòng không tồn tại.')
        # Refuse every reference except shared configuration explicitly removed by FK cascade.
        for table in RoomType.metadata.tables.values():
            if table.name in {'room_images','room_rates','room_type_amenities'}:continue
            for fk in table.foreign_keys:
                if fk.column.table.name=='room_types' and fk.column.name=='id':
                    if db.execute(select(fk.parent).where(fk.parent==t.id).limit(1)).first():
                        raise ValueError('Loại phòng còn dữ liệu tham chiếu, không thể xóa.')
        name=t.name;db.delete(t);catalog.log_event(db,actor,'room_type.delete',name);db.commit()


def save_inventory_type(self, values, row_id=None):
    if not row_id:return self.save_type(values)
    with self._session(read_committed=True) as db:
        actor=self._require_staff(db,admin=True)
        t=db.scalar(select(RoomType).where(RoomType.id==int(row_id)).with_for_update())
        if t is None:raise ValueError('Loại phòng không tồn tại.')
        name=catalog.checked_name(values['name'],maximum=100)
        if db.scalar(select(RoomType.id).where(RoomType.name==name,RoomType.id!=t.id).limit(1)):raise ValueError('Tên loại phòng đã tồn tại.')
        t.name=name
        catalog.edit_type(db,actor,t,values['capacity'],values['price'],values.get('description',''),values.get('area_sqm','0'))
