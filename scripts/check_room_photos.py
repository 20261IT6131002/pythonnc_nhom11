"""Read-only diagnosis of missing room photos. No credentials or customer data."""
from hotel.models.database import SessionLocal
from hotel.models import entities
from hotel.models.rooms import Room, RoomType
from hotel.models.room_presentation import RoomPresentation
from hotel.controllers.room_presentation import album_from,display_album,type_cover,local_image,PROJECT_ROOT
from sqlalchemy import select

def main():
    print('Project:',PROJECT_ROOT)
    with SessionLocal() as db:
        for typ in db.scalars(select(RoomType).order_by(RoomType.id)):
            cover=type_cover(db,typ.id)
            print(f'Loai phong {typ.name}: {cover or "CHUA CO ANH HOP LE"}')
        for room in db.scalars(select(Room).order_by(Room.number)):
            own=album_from(db.get(RoomPresentation,room.id));shown=display_album(db,room.id,room.room_type_id)
            print(f'Phong {room.number} | active={room.active} | anh rieng={len(own)} | anh hien thi={len(shown)}')
            for path,_ in own:print('  ', 'OK' if local_image(path) else 'MISSING',path)
            if shown:print('  Cover:',shown[0][0], 'OK' if local_image(shown[0][0]) else 'MISSING')
            else:print('  Chua co anh.')
if __name__=='__main__':main()
