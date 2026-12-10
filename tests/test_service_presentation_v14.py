import os
os.environ["GRANDSTAY_TEST_MODE"]="1"
os.environ["DATABASE_URL"]="sqlite:///:memory:"
from io import BytesIO
from PIL import Image
import pytest
from sqlalchemy import select, func
from hotel.models.entities import ServicePhoto, ServicePresentation, ServiceOrder, ServiceUsage, Invoice, HotelService
from hotel.controllers.desktop_controller import DesktopController
from hotel.services import business
from test_payment_policy_reconciled import hotel, values


def jpeg(color='red'):
    out=BytesIO();Image.new('RGB',(320,200),color).save(out,'JPEG');return out.getvalue()


def admin(factory):
    from hotel.models.entities import User
    from hotel.services.security import hash_password
    with factory.begin() as db:
        db.add(User(username='catalog_admin',full_name='Admin',role='admin',password_hash=hash_password('StrongTest123')))
    c=DesktopController(factory);c.login('catalog_admin','StrongTest123');return c


def test_catalog_album_and_permissions(hotel):
    c,f=hotel;a=admin(f);sid=a.save_service({'name':'Spa demo','price':'950000','category':'Spa','description':'Thư giãn','requires_schedule':True,'duration_minutes':90,'slot_capacity':2})
    a.save_service_presentation(sid,{'content':'Nội dung chi tiết','location':'Tầng 2','hours':'09:00–21:00','conditions':'Đến đúng giờ'},[jpeg(),jpeg('blue')])
    r=next(r for r in c.service_catalog(public=True) if r['id']==sid);ids=r['photo_ids'];assert len(ids)==2 and r['content']=='Nội dung chi tiết' and r['price']=='950000.00'
    assert c.service_photo(sid,ids[0]).startswith(b'\xff\xd8')
    a.save_service_presentation(sid,{'hours':'10:00–20:00'},[ids[1],ids[0]])
    assert next(r for r in a.service_catalog() if r['id']==sid)['photo_ids']==ids[::-1]
    c.login('staff','StrongTest123')
    with pytest.raises(PermissionError):c.save_service_presentation(sid,{},[])
    assert c.service_photo(sid,ids[0],public=False)
    a.save_service({'name':'Spa demo','price':'950000','active':False},sid)
    assert sid not in [r['id'] for r in c.service_catalog(public=True)]
    with pytest.raises(ValueError):c.service_photo(sid,ids[0])
    assert c.service_photo(sid,ids[0],public=False)
    a.delete_service(sid)
    with f() as db:assert db.scalar(select(func.count(ServicePhoto.id)))==0 and db.get(ServicePresentation,sid) is None


def test_invalid_album_rollback(hotel):
    c,f=hotel;a=admin(f);sid=a.save_service({'name':'Spa demo','price':'950000','category':'Spa'})
    a.save_service_presentation(sid,{'content':'Gốc'},[jpeg()]);r=next(r for r in a.service_catalog() if r['id']==sid);pid=r['photo_ids'][0]
    for photos in ([b'bad'],[pid,pid],[99999],[jpeg()]*7):
        with pytest.raises(ValueError):a.save_service_presentation(sid,{'content':'Sai'},photos)
    r=next(r for r in a.service_catalog() if r['id']==sid);assert r['content']=='Gốc' and r['photo_ids']==[pid]


def test_service_stay_payment_and_snapshot(hotel):
    from hotel.models.common import hotel_today
    from datetime import timedelta
    c,f=hotel;a=admin(f);sid=a.save_service({'name':'Spa demo','price':'950000','category':'Spa','requires_schedule':True,'duration_minutes':90,'slot_capacity':1})
    c.login('staff','StrongTest123');v=values();code=c.book(v);bid=c.lookup(code,v['phone'])['id'];when=f'{hotel_today()+timedelta(days=1)} 10:00'
    with pytest.raises(ValueError):c.request_service(bid,sid,1,scheduled_at=when)
    c.record_deposit(bid,1200000,'cash',send_email=False);c.set_booking_status(bid,'checked_in')
    with pytest.raises(ValueError):c.request_service(bid,sid,1)
    order=c.request_service(bid,sid,1,scheduled_at=when)
    with pytest.raises(ValueError):c.request_service(bid,sid,1,scheduled_at=when)
    a.save_service_presentation(sid,{'content':'Đổi mô tả'},[jpeg()]);a.save_service({'name':'Spa demo','price':'1000000'},sid)
    c.collect_service_payment(order,950000,'cash');c.set_service_order_status(order,'completed');c.set_service_order_status(order,'completed')
    with f() as db:
        assert db.get(ServiceOrder,order).unit_price==950000
        assert db.scalar(select(func.count(ServiceUsage.id)))==1
    inv=c.make_invoice(bid)
    with f() as db:assert business.invoice_due(db.get(Invoice,inv))==0
