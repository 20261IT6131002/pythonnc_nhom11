"""P0 callback-only: isolated SQLite and signed return fixtures."""
import os
os.environ['GRANDSTAY_TEST_MODE']='1';os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import datetime,time,timedelta
from decimal import Decimal
from urllib.parse import urlparse,parse_qs
import json
import pytest
from sqlalchemy import select,func
from hotel.models.entities import Booking,BookingDeposit,GatewayReceipt,BookingFee,SystemSetting,Invoice,Refund
from hotel.models.common import hotel_today,utc_now
from hotel.services import business,vnpay
from hotel.controllers.desktop_controller import DesktopController
from test_payment_policy_reconciled import hotel,values
from test_n5_online_payment import enable_vnpay,build_vnpay_return,TEST_SECRET,TEST_TMN
URL='http://127.0.0.1:8765/vnpay_return'
def clock(monkeypatch,day,hour=15):monkeypatch.setattr(business,'local_now',lambda:datetime.combine(day,time(hour)))
def counter(hotel):
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());bid=c.lookup(code,'0912345678')['id'];c.record_deposit(bid,1200000,'cash',send_email=False);return c,f,bid
def online(hotel,m):
    enable_vnpay(m);m.setenv('VNPAY_PAYMENT_URL',vnpay.DEFAULT_PAYMENT_URL);c,f=hotel;c.login('customer','StrongTest123');code=c.book(values());bid=c.booking_payment_status(code)['booking_id'];p=c.start_vnpay_payment(code,URL);return c,f,code,bid,p

@pytest.mark.parametrize('offset',[0,3])
def test_checkin_outside_dates(hotel,monkeypatch,offset):
    c,f,bid=counter(hotel);clock(monkeypatch,hotel_today()+timedelta(days=offset))
    for flag in (False,True):
        with pytest.raises(ValueError,match='khoảng ngày'):c.set_booking_status(bid,'checked_in',enforce_schedule=False,allow_early=flag)
    with f() as db:assert db.get(Booking,bid).status=='confirmed'
def test_early_and_checkout(hotel,monkeypatch):
    c,f,bid=counter(hotel);clock(monkeypatch,hotel_today()+timedelta(days=1),10)
    with f.begin() as db:db.add(SystemSetting(key='early_checkin_fee',value='100000'))
    with pytest.raises(ValueError,match='14:00'):c.set_booking_status(bid,'checked_in',enforce_schedule=False)
    c.set_booking_status(bid,'checked_in',allow_early=True)
    with pytest.raises(ValueError):c.set_booking_status(bid,'checked_in',allow_early=True)
    with f() as db:assert db.scalar(select(func.count(BookingFee.id)))==1
    c.prepare_early_checkout(bid);inv=c.make_invoice(bid)
    with f() as db:assert db.get(Invoice,inv).total_amount==1300000;assert not db.scalars(select(Refund)).all()
def test_exact_ref_and_receipt(hotel,monkeypatch):
    c,f,code,bid,p=online(hotel,monkeypatch);ref=p['txn_ref'];assert p['snapshot']['state']=='submitted'
    with pytest.raises(ValueError):c.start_vnpay_payment(code,URL)
    with pytest.raises(ValueError):c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=code+'-wrong'),send_email=False)
    with pytest.raises(ValueError):c.cancel_own_booking(code,'Test',True)
    staff=DesktopController(f);staff.login('staff','StrongTest123')
    with pytest.raises(ValueError):staff.review_booking_payment(bid,True,1200000,'MANUAL',send_email=False)
    assert staff.online_payment_queue()[0]['code']==code
    assert c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=ref,txn_no='123456'),send_email=False)['state']=='verified'
    assert c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=ref,txn_no='123456'),send_email=False)['state']=='verified'
    with f() as db:assert db.scalar(select(func.count(BookingDeposit.id)))==1;assert db.scalar(select(func.count(GatewayReceipt.key)))==1
def signed(code,amount,ref,resp,status,txn='123456'):
    result=build_vnpay_return(code,amount,txn_ref=ref,response_code=resp,txn_no=txn)
    result['vnp_TransactionStatus']=status
    result['vnp_SecureHash']=vnpay.sign_params(result,TEST_SECRET)[1]
    return result

@pytest.mark.parametrize('mode',['pending','reversal','signature','wrong_amount','wrong_ref','no_callback'])
def test_unknown(hotel,monkeypatch,mode):
    c,f,code,bid,p=online(hotel,monkeypatch);ref=p['txn_ref']
    if mode!='no_callback':
        params=signed(code,1 if mode=='wrong_amount' else 1200000,'wrong' if mode=='wrong_ref' else ref,'99',{'pending':'01','reversal':'04'}.get(mode,'02'))
        if mode=='signature':params['vnp_SecureHash']='bad'
        if mode in ('pending','reversal'):assert c.complete_vnpay_payment(code,params,send_email=False)['state']=='submitted'
        else:
            with pytest.raises(ValueError):c.complete_vnpay_payment(code,params,send_email=False)
    assert c.booking_payment_status(code)['state']=='submitted'
    with pytest.raises(ValueError):c.start_vnpay_payment(code,URL)
    with f() as db:assert not db.scalars(select(BookingDeposit)).all()

def test_retry_only_after_signed_failure(hotel,monkeypatch):
    c,f,code,bid,p=online(hotel,monkeypatch);ref=p['txn_ref']
    assert c.complete_vnpay_payment(code,signed(code,1200000,ref,'24','02'),send_email=False)['state']=='rejected'
    assert c.start_vnpay_payment(code,URL)['txn_ref']!=ref
    with pytest.raises(ValueError):c.complete_vnpay_payment(code,build_vnpay_return(code,1200000,txn_ref=ref),send_email=False)

def test_late(hotel,monkeypatch):
    c,f,code,bid,p=online(hotel,monkeypatch)
    with f.begin() as db:db.get(Booking,bid).created_at=utc_now()-timedelta(minutes=16)
    assert c.booking_payment_status(code)['state']=='submitted'
    params=build_vnpay_return(code,1200000,txn_ref=p['txn_ref']);assert c.complete_vnpay_payment(code,params,send_email=False)['state']=='late_received';assert c.complete_vnpay_payment(code,params,send_email=False)['state']=='late_received'
    with f() as db:assert db.get(Booking,bid).status=='cancelled';assert db.scalar(select(func.count(BookingDeposit.id)))==1;assert not db.scalars(select(Refund)).all()
def test_service_callback(hotel,monkeypatch):
    import test_v16_service_prepayment as prior
    clock(monkeypatch,hotel_today()+timedelta(days=1));c,f,staff,b,sid,code=prior.setup(hotel,monkeypatch)
    oid=c.request_service(b,sid,1);staff.set_service_order_status(oid,'confirmed');p=c.start_service_payment(oid,URL)
    with pytest.raises(ValueError):c.start_service_payment(oid,URL)
    with pytest.raises(ValueError):staff.collect_service_payment(oid,950000,'cash')
    with pytest.raises(ValueError):c.complete_service_payment(oid,build_vnpay_return(code,950000,txn_ref=p['txn_ref'],txn_no='VNP001'))
    params=build_vnpay_return(code,950000,txn_ref=p['txn_ref'],txn_no='DV-123');assert c.complete_service_payment(oid,params)['state']=='paid';assert c.complete_service_payment(oid,params)['state']=='paid'
    staff.set_service_order_status(oid,'completed');staff.prepare_early_checkout(b);inv=staff.make_invoice(b)
    with f() as db:assert db.get(Invoice,inv).total_amount==2150000 and business.invoice_due(db.get(Invoice,inv))==0
