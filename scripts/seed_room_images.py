"""Register the bundled demo albums without replacing existing room pictures."""
from sqlalchemy import delete, select, update

from hotel.models.database import SessionLocal
from hotel.models.entities import Amenity, RoomImage, RoomType


ALBUMS = {
    'Standard': ('standard', 'Phòng ngủ', 'Góc bàn làm việc'),
    'Deluxe': ('deluxe', 'Phòng hai giường', 'Góc ngồi cạnh cửa sổ'),
    'VIP Suite': ('vip-suite', 'Phòng ngủ suite', 'Phòng khách suite'),
}


def run():
    added = 0
    with SessionLocal.begin() as db:
        for old, new in [('N2 Demo M?y l?nh', 'N2 Demo Máy lạnh'),
                         ('N2 Demo T? l?nh mini', 'N2 Demo Tủ lạnh mini')]:
            db.execute(update(Amenity).where(Amenity.name == old).values(name=new))
        descriptions = {
            'Ph?ng demo ?? ki?m th? t?m ki?m v? ??t ph?ng.': 'Phòng demo để kiểm thử tìm kiếm và đặt phòng.',
            'Ph?ng demo r?ng cho gia ??nh.': 'Phòng demo rộng cho gia đình.',
        }
        for room_type in db.scalars(select(RoomType).order_by(RoomType.id).with_for_update()):
            album = ALBUMS.get(room_type.name.removeprefix('N2 Demo '))
            if album is None:
                continue
            slug, *captions = album
            if room_type.name.startswith('N2 Demo '):
                if room_type.description in descriptions:
                    room_type.description = descriptions[room_type.description]
                db.execute(delete(RoomImage).where(
                    RoomImage.room_type_id == room_type.id,
                    RoomImage.image_url == f'https://example.com/n2-demo-{slug}.jpg'))
            existing = db.execute(select(RoomImage.image_url, RoomImage.sort_order)
                                  .where(RoomImage.room_type_id == room_type.id)).all()
            paths = {row.image_url for row in existing}
            last = max((row.sort_order for row in existing), default=0)
            for index, caption in enumerate(captions, 1):
                path = f'assets/rooms/grandstay-demo/{slug}-{index}.jpg'
                if path not in paths:
                    db.add(RoomImage(room_type_id=room_type.id, image_url=path,
                                     caption=f'{caption} · Ảnh minh họa', sort_order=last + index))
                    added += 1
    print(f'Added {added} demo room images.')


if __name__ == '__main__':
    run()
