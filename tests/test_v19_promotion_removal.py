"""No new promotion features; historical invoice snapshots stay valid."""
import os
os.environ['GRANDSTAY_TEST_MODE']='1'
os.environ['DATABASE_URL']='sqlite:///:memory:'
from datetime import timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from hotel.models.common import hotel_today
from hotel.models.entities import Booking, BookingPromotion, Promotion, Invoice
from hotel.services import business
from hotel.controllers.desktop_controller import DesktopController
from hotel.views.pages import TAB_NAMES, TABLE_COLUMNS, PAGE_DESCRIPTIONS
from test_payment_policy_reconciled import hotel, values
from test_n5_online_payment import enable_vnpay
from test_n5_natural_booking import draft


def test_no_promotion_entrypoints():
    for page in (TAB_NAMES,TABLE_COLUMNS,PAGE_DESCRIPTIONS):
        assert 'promotions' not in page
    for name in ('promotions','save_promotion','apply_promotion'):
        assert not hasattr(DesktopController,name)


def test_chat_rejects_old_code(hotel,monkeypatch):
    enable_vnpay(monkeypatch)
    c,f=hotel;c.login('customer','StrongTest123');r=draft(c)
    with pytest.raises(ValueError,match='khuyến mãi'):
        c.chat_confirm(r['session_id'],r['confirmation']['token'],None,{'promotion_code':'OLD10'})
    with f() as db:assert not db.scalars(select(Booking)).all()


def test_historical_price_unchanged(hotel,monkeypatch):
    c,f=hotel;c.login('staff','StrongTest123');code=c.book(values());bid=c.lookup(code,'0912345678')['id']
    with f.begin() as db:
        p=Promotion(code='HIST20',name='Historical',discount_type='percent',value=20,minimum_amount=0,starts_on=hotel_today(),ends_on=hotel_today()+timedelta(days=10),usage_limit=10,active=False)
        db.add(p);db.flush();db.add(BookingPromotion(booking_id=bid,promotion_id=p.id,code='HIST20',discount_amount=240000))
    assert c.suggested_deposit(bid)==960000
    from datetime import datetime,time
    monkeypatch.setattr(business,'local_now',lambda:datetime.combine(hotel_today()+timedelta(days=1),time(15)))
    c.record_deposit(bid,960000,'cash',send_email=False);c.set_booking_status(bid,'checked_in');inv=c.make_invoice(bid)
    with f() as db:
        invoice=db.get(Invoice,inv)
        assert invoice.discount_amount==Decimal('240000') and invoice.total_amount==Decimal('960000') and business.invoice_due(invoice)==0
        assert db.get(BookingPromotion,bid).code=='HIST20'
