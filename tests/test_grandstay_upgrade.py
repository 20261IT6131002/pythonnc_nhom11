"""Regression tests for the new presentation data and payment labels."""
import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from hotel.controllers.desktop_controller import DesktopController
from hotel.models.database import Base
from hotel.models.entities import User, RoomType, Room
from hotel.models.room_presentation import RoomPresentation
from hotel.services.security import hash_password
from hotel.services.grandstay_presentation import payment_label

@pytest.mark.parametrize('state,due,inv,inv_due,deposit,status,expected', [
    ('verified',Decimal('0'),False,None,700000,'confirmed','Đã thanh toán tiền phòng'),
    ('verified',Decimal('50000'),False,None,700000,'confirmed','Đã trả trước · còn chênh lệch tiền phòng'),
    ('verified',0,True,10000,700000,'checked_in','Hóa đơn còn phải thu'),
    ('verified',0,True,0,700000,'checked_out','Đã thanh toán đủ'),
    ('awaiting',None,False,None,0,'pending','Chờ thanh toán'),
    ('late_received',None,False,None,700000,'cancelled','Tiền đến muộn · liên hệ lễ tân xử lý'),
    ('verified',0,False,None,700000,'cancelled','Đơn đã hủy / hết hiệu lực · xem chi tiết giao dịch'),
])
def test_payment_labels(state,due,inv,inv_due,deposit,status,expected):
    assert payment_label(state,due,inv,inv_due,deposit,status)==expected

@pytest.fixture
def controller():
    engine=create_engine('sqlite:///:memory:',connect_args={'check_same_thread':False},poolclass=StaticPool)
    factory=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
    Base.metadata.create_all(engine)
    with factory() as db:
        db.add_all([User(username='admin',full_name='Admin',password_hash=hash_password('AdminPassword123'),role='admin'),User(username='desk',full_name='Lễ tân',password_hash=hash_password('Reception123'),role='receptionist'),RoomType(name='Standard',capacity=2,nightly_price=Decimal('350000'))]);db.commit()
    c=DesktopController(factory);c.login('admin','AdminPassword123');yield c,factory;engine.dispose()


def values(number='101'):
    return {'number':number,'type_id':1,'floor':1,'description':'Mô tả riêng','view_label':'Hướng vườn','images':[{'path':'output/room_images/a.jpg','caption':'Ảnh chính'},{'path':'output/room_images/b.jpg','caption':'Ảnh phụ'}]}


def test_room_album_is_per_room_and_edit_order(controller):
    c,f=controller
    a=c.save_room_presentation(values());b=c.save_room_presentation(values('102'))
    changed=values();changed['images'].reverse();c.save_room_presentation(changed,a)
    assert c.public_room_album(a)[0][0].endswith('b.jpg')
    assert c.public_room_album(b)[0][0].endswith('a.jpg')
    assert c.room_presentation(a)['description']=='Mô tả riêng'
    with f() as db:assert len(db.scalars(select(RoomPresentation)).all())==2


def test_room_validation_and_permission(controller):
    c,f=controller
    v=values();v['images']=[]
    with pytest.raises(ValueError):c.save_room_presentation(v)
    v=values();v['images']=[{'path':'../secret.jpg'}]
    with pytest.raises(ValueError):c.save_room_presentation(v)
    c.logout();c.login('desk','Reception123')
    with pytest.raises(PermissionError):c.save_room_presentation(values())
    with f() as db:assert not db.scalars(select(Room)).all()
