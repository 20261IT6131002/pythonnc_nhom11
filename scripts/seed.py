"""Dữ liệu mẫu an toàn: không xóa dữ liệu thật; chỉ tạo khi chưa tồn tại."""
from sqlalchemy import select
from hotel.models.database import engine, SessionLocal, Base
from hotel.models.entities import HotelService, Room, RoomType, ServiceDetails
from hotel.services.n1_core import bootstrap_n1
from hotel.services.email_schema import migrate_email_columns
from hotel.services.service_categories import assign_category
from decimal import Decimal

def run():
    migrate_email_columns(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        bootstrap_n1(db)
    with SessionLocal() as db:
        if db.scalar(select(RoomType.id).limit(1)):
            print('Đã có dữ liệu loại phòng; không nạp lặp.');return
        types=[RoomType(name='Standard',nightly_price=Decimal('350000'),capacity=2,description='Phòng tiêu chuẩn đầy đủ tiện nghi.'),
               RoomType(name='Deluxe',nightly_price=Decimal('600000'),capacity=3,description='Không gian rộng rãi, thoải mái.'),
               RoomType(name='VIP Suite',nightly_price=Decimal('1200000'),capacity=4,description='Không gian cao cấp cho kỳ nghỉ đặc biệt.')]
        db.add_all(types);db.flush()
        for number,typ in [('101',0),('102',0),('201',1),('202',1),('301',2)]:
            db.add(Room(number=number,floor=int(number[0]),room_type_id=types[typ].id))
        if db.scalar(select(HotelService.id).limit(1)) is None:
            for category, name, price, unit in (
                ('Ăn uống', 'Cơm gà', 85000, 'suất'),
                ('Ăn uống', 'Bún bò', 70000, 'tô'),
                ('Giặt là', 'Giặt là', 50000, 'lượt'),
                ('Đưa đón', 'Đưa đón', 150000, 'lượt'),
            ):
                service = HotelService(name=name, price=Decimal(price))
                db.add(service)
                db.flush()
                assign_category(db, service, category_name=category)
                db.add(ServiceDetails(service_id=service.id, unit=unit))
        db.commit()
        print('Đã tạo dữ liệu phòng và bổ sung danh mục mẫu nếu còn trống.')
if __name__=='__main__':run()
