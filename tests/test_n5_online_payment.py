"""Shared checkout and staff reconciliation on isolated SQLAlchemy database."""
import os
os.environ["GRANDSTAY_TEST_MODE"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
from datetime import timedelta,date
from decimal import Decimal
import pytest
from sqlalchemy import select,func
from hotel.models.entities import Booking, BookingPaymentRequest, BookingDeposit, SystemSetting
from hotel.models.common import utc_now
from hotel.controllers.desktop_controller import DesktopController
from test_n5_natural_booking import hotel, draft


def setup(hotel, via_chat=True):
    c,f=hotel
    with f() as db:
        for k,v in {'bank_name':'Test Bank','bank_account':'000000000','bank_holder':'TEST FIXTURE'}.items():
            db.add(SystemSetting(key=k,value=v))
        db.commit()
    c.login('customer','StrongTest123')
    staff=DesktopController(f); staff.login('staff','StrongTest123')
    if via_chat:
        r=draft(c)
        result=c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{})
        assert result['open_payment'] and 'Đặt phòng thành công!' not in result['reply']
        code=result['booking_code']
    else:
        start=date.today()+timedelta(days=3)
        code=c.book(dict(room_id=1,guests=3,name='',phone='',checkin=str(start),checkout=str(start+timedelta(days=1))),online_payment=True)
    return c,f,staff,code

@pytest.mark.parametrize('via_chat',[True,False])
def test_shared_payment(hotel,via_chat):
    c,f,staff,code=setup(hotel,via_chat)
    item=c.booking_payment_status(code)
    assert item['state']=='awaiting' and Decimal(item['amount'])==600000 and item['seconds']<=900
    with pytest.raises(ValueError,match='đối soát'):
        staff.set_booking_status(item['booking_id'],'confirmed')
    with pytest.raises(ValueError,match='Đối soát'):
        staff.record_deposit(item['booking_id'],600000,'cash',send_email=False)
    with pytest.raises(PermissionError):
        c.review_booking_payment(item['booking_id'],True,600000,'TX001',send_email=False)
    c.submit_booking_payment(code,'bank_transfer','TX001')
    assert c.booking_payment_status(code)['state']=='submitted'
    with f() as db: assert db.scalar(select(func.count(BookingDeposit.id)))==0
    with pytest.raises(ValueError,match='Số tiền'):
        staff.review_booking_payment(item['booking_id'],True,500000,'TX001',send_email=False)
    with pytest.raises(ValueError,match='không khớp'):
        staff.review_booking_payment(item['booking_id'],True,600000,'TX002',send_email=False)
    verified=staff.review_booking_payment(item['booking_id'],True,600000,'TX001',send_email=False)
    assert verified['state']=='verified' and c.lookup(code,'0912345678')['status']=='confirmed'
    assert staff.review_booking_payment(item['booking_id'],True,600000,'TX001',send_email=False)['deposit_id']==verified['deposit_id']
    with f() as db: assert db.scalar(select(func.count(BookingDeposit.id)))==1
    assert c.booking_payment_status(code)['state']=='verified'
    staff.set_booking_status(item['booking_id'],'checked_in')
    inv=staff.make_invoice(item['booking_id'])
    from hotel.models.entities import Invoice
    from hotel.services.business import invoice_due
    with f() as db: assert invoice_due(db.get(Invoice,inv))==0


def test_expired_and_retry(hotel):
    c,f,staff,code=setup(hotel)
    item=c.booking_payment_status(code)
    c.submit_booking_payment(code,'bank_transfer','TX001')
    staff.review_booking_payment(item['booking_id'],False,note='Chưa nhận tiền',send_email=False)
    assert c.booking_payment_status(code)['state']=='rejected'
    c.submit_booking_payment(code,'bank_transfer','TX002')
    with f() as db:
        b=db.get(Booking,item['booking_id']); b.created_at=utc_now()-timedelta(minutes=16); db.commit()
    assert c.booking_payment_status(code)['state']=='expired'
    with pytest.raises(ValueError,match='hết hạn'):
        staff.review_booking_payment(item['booking_id'],True,600000,'TX002',send_email=False)
    with f() as db: assert db.scalar(select(func.count(BookingDeposit.id)))==0
    assert staff.online_payment_queue()[0]['state']=='expired'
    staff.review_booking_payment(item['booking_id'],False,note='Đã kiểm tra, không nhận tiền',send_email=False)
    assert not staff.online_payment_queue()


def test_ownership_and_unconfigured(hotel):
    c,f=hotel; c.login('customer','StrongTest123'); r=draft(c)
    code=c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{})['booking_code']
    with pytest.raises(ValueError,match='chưa cấu hình'): c.submit_booking_payment(code,'bank_transfer','TX001')
    c.submit_booking_payment(code,'cash')
    other=DesktopController(f); other.login('other','StrongTest123')
    with pytest.raises(PermissionError): other.booking_payment_status(code)
    with pytest.raises(PermissionError): other.submit_booking_payment(code,'cash')


def test_discount_snapshot_and_receipt(hotel,tmp_path):
    c,f=hotel; c.login('customer','StrongTest123')
    from hotel.models.entities import Promotion
    with f() as db:
        db.add(Promotion(code='SAVE10',name='10%',discount_type='percent',value=10,minimum_amount=0,starts_on=date.today(),ends_on=date.today()+timedelta(days=10),usage_limit=10,active=True)); db.commit()
    r=draft(c); code=c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{'promotion_code':'SAVE10'})['booking_code']
    item=c.booking_payment_status(code)
    assert Decimal(item['amount'])==540000 and Decimal(item['discount'])==60000
    c.submit_booking_payment(code,'cash')
    staff=DesktopController(f);staff.login('staff','StrongTest123')
    staff.review_booking_payment(item['booking_id'],True,540000,'CASH-01',send_email=False)
    dest=tmp_path/'receipt.pdf'; c.export_booking_payment_receipt(code,dest)
    assert dest.stat().st_size>1000
    assert code in c.chat_payment_verified(r['session_id'],code)
    assert 'thành công' in c.chat_payment_verified(r['session_id'],code)


def test_payment_window_updates_after_verification(hotel):
    import tkinter as tk
    import time
    from hotel.views.components.booking_payment import show_booking_payment
    c,f,staff,code=setup(hotel)
    try: root=tk.Tk()
    except tk.TclError: pytest.skip('Tk display unavailable')
    seen=[]
    try:
        win=show_booking_payment(root,c,code,on_verified=seen.append)
        c.submit_booking_payment(code,'bank_transfer','TX008')
        item=c.booking_payment_status(code)
        staff.review_booking_payment(item['booking_id'],True,600000,'TX008',send_email=False)
        deadline=time.monotonic()+4
        while not seen and time.monotonic()<deadline:
            root.update(); time.sleep(0.05)
        assert seen and seen[0]['state']=='verified'
        assert code in seen[0]['code']
        win.destroy()
    finally: root.destroy()
