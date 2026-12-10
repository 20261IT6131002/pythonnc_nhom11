"""Integration tests using GrandStay's actual controller and an isolated SQLite DB."""
import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import timedelta
from decimal import Decimal
import pytest
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from hotel.controllers.desktop_controller import DesktopController
from hotel.controllers import room_presentation as photos
from hotel.models.database import Base
from hotel.models.entities import User, RoomType, RoomImage, Room
from hotel.models.common import hotel_today
from hotel.services.security import hash_password

@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.setattr(photos,'PROJECT_ROOT',tmp_path)
    folder=tmp_path/'output'/'room_images';folder.mkdir(parents=True)
    for name,color in [('a.jpg','red'),('b.jpg','blue'),('legacy.jpg','green')]:
        Image.new('RGB',(80,60),color).save(folder/name)
    engine=create_engine('sqlite:///:memory:',connect_args={'check_same_thread':False},poolclass=StaticPool)
    factory=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
    Base.metadata.create_all(engine)
    with factory() as db:
        db.add_all([User(username='admin',full_name='Admin',password_hash=hash_password('AdminPassword123'),role='admin'),RoomType(name='Deluxe',capacity=2,nightly_price=Decimal(700000))]);db.commit()
        db.add(RoomImage(room_type_id=1,image_url='output/room_images/legacy.jpg',caption='Ảnh chung',sort_order=0));db.commit()
    c=DesktopController(factory);c.login('admin','AdminPassword123');yield c,factory,folder;engine.dispose()

def test_admin_album_reaches_all_customer_pages(setup):
    c,factory,folder=setup
    path='output/room_images/'
    values={'number':'201','type_id':1,'floor':2,'description':'Mô tả riêng','view_label':'Hướng vườn','images':[{'path':path+'a.jpg','caption':'Ảnh chính'},{'path':path+'b.jpg','caption':'Ảnh phụ'}]}
    rid=c.save_room_presentation(values)
    assert c.public_types()[0]['image_path']==path+'a.jpg'
    start=hotel_today()+timedelta(days=1);end=start+timedelta(days=1)
    assert next(r for r in c.available(str(start),str(end),1) if r['id']==rid)['image_path']==path+'a.jpg'
    assert c.public_room_album(rid)==[(path+'a.jpg','Ảnh chính'),(path+'b.jpg','Ảnh phụ')]
    values['images'].reverse();c.save_room_presentation(values,rid)
    assert c.public_types()[0]['image_path']==path+'b.jpg'
    assert c.public_room_album(rid)[0][0]==path+'b.jpg'
    (folder/'b.jpg').unlink()
    assert c.public_types()[0]['image_path']==path+'a.jpg'
    assert c.public_room_album(rid)[0][0]==path+'a.jpg'
    (folder/'a.jpg').unlink()
    assert c.public_types()[0]['image_path']==path+'legacy.jpg'
    assert c.public_room_album(rid)[0][0]==path+'legacy.jpg'
    c.logout()
    assert c.public_types()[0]['image_path']==path+'legacy.jpg'
    assert c.public_room_album(rid)[0][0]==path+'legacy.jpg'
