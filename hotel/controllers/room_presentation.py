"""Admin-only transactional room presentation operations."""
import json
from pathlib import Path, PurePosixPath
from sqlalchemy import select
from hotel.models.room_presentation import RoomPresentation
from hotel.models.rooms import Room, RoomImage, RoomType
from hotel.models.bookings import Booking, BookingRoom
from hotel.services import catalog, business


def album_from(record):
    if not record:
        return []
    return [(str(x['path']), str(x.get('caption', ''))) for x in json.loads(record.images_json or '[]')]


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def local_image(path):
    if not path:
        return False
    try:
        p = Path(str(path).replace('\\', '/'))
        return (p if p.is_absolute() else PROJECT_ROOT / p).is_file()
    except (OSError, ValueError):
        return False


def type_album(db, type_id):
    rows = db.execute(select(RoomImage.image_url, RoomImage.caption).where(
        RoomImage.room_type_id == type_id).order_by(RoomImage.sort_order, RoomImage.id))
    return [(path, caption) for path, caption in rows]


def display_album(db, room_id, type_id=None):
    own = album_from(db.get(RoomPresentation, room_id))
    if type_id is None:
        room = db.get(Room, room_id)
        if room is None: return []
        type_id = room.room_type_id
    # Prefer the first readable local file from the room's album. Fall back
    # to shared type images only when the room has no accessible own image.
    existing = [item for item in own if local_image(item[0])]
    if existing: return existing
    legacy = type_album(db, type_id)
    existing = [item for item in legacy if local_image(item[0])]
    return existing or own or legacy


def type_cover(db, type_id):
    # Home page is grouped by room type, but new uploads are per-room.
    # Use a real photo belonging to an active room of this type.
    rooms = db.scalars(select(Room).where(Room.room_type_id == type_id,
        Room.active.is_(True)).order_by(Room.id)).all()
    for room in rooms:
        for path, _ in album_from(db.get(RoomPresentation, room.id)):
            if local_image(path):return path
    legacy = type_album(db, type_id)
    return next((path for path, _ in legacy if local_image(path)), None)


def enrich_room(db, room_id, data):
    p = db.get(RoomPresentation, room_id)
    album = display_album(db, room_id)
    if album:
        data['image_path'] = album[0][0]
    if p:
        if p.description:
            data['description'] = p.description
        data['view_label'] = p.view_label
    return data


def room_presentation(self, room_id):
    with self._session() as db:
        self._require_staff(db, admin=True)
        room = self._must(db, Room, room_id)
        p = db.get(RoomPresentation, room.id)
        return {'number': room.number, 'type_id': room.room_type_id, 'floor': room.floor,
                'description': p.description if p else '', 'view_label': p.view_label if p else '',
                'images': [{'path': path, 'caption': caption} for path, caption in album_from(p)]}


def save_room_presentation(self, values, room_id=None):
    images = values.get('images', [])
    if not isinstance(images, list) or len(images) > 20 or (not room_id and not images):
        raise ValueError('Phòng mới cần ít nhất một ảnh; tối đa 20 ảnh.')
    clean = []
    for image in images:
        path = str(image['path']); parts = PurePosixPath(path).parts
        if len(parts) != 3 or parts[:2] != ('output', 'room_images') or '..' in parts or '\\' in path:
            raise ValueError('Đường dẫn ảnh phòng không hợp lệ.')
        clean.append({'path': path, 'caption': str(image.get('caption',''))[:250]})
    with self._session(read_committed=True) as db:
        actor = self._require_staff(db, admin=True)
        type_id = int(values['type_id']); floor = catalog.positive_int(values['floor'], 0, 200)
        self._must(db, RoomType, type_id)
        if room_id:
            room = db.scalar(select(Room).where(Room.id == int(room_id)).with_for_update())
            if room is None: raise ValueError('Phòng không tồn tại.')
            if room.room_type_id != type_id:
                occupied = db.scalar(select(Booking.id).where(business.active_booking_clause(),
                    (Booking.room_id == room.id) | Booking.id.in_(select(BookingRoom.booking_id).where(BookingRoom.room_id == room.id))).limit(1))
                if occupied: raise ValueError('Không thể đổi loại phòng khi còn đơn hiệu lực.')
            room.room_type_id, room.floor = type_id, floor
        else:
            number = catalog.checked_name(values['number'], 1, 30)
            if db.scalar(select(Room.id).where(Room.number == number)) is not None:
                raise ValueError('Số phòng đã tồn tại.')
            room = Room(number=number, room_type_id=type_id, floor=floor)
            db.add(room); db.flush()
        p = db.get(RoomPresentation, room.id)
        if p is None:
            p = RoomPresentation(room_id=room.id); db.add(p)
        p.description = str(values.get('description','')).strip()[:10000]
        p.view_label = str(values.get('view_label','')).strip()[:250]
        p.images_json = json.dumps(clean, ensure_ascii=False)
        catalog.log_event(db, actor, 'room.presentation.update' if room_id else 'room.presentation.create', room.number)
        db.commit()
        return room.id
