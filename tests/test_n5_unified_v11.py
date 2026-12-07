"""Regression coverage for the actual conversations reported by the group."""
import os
os.environ["GRANDSTAY_TEST_MODE"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
from datetime import timedelta
import pytest
from sqlalchemy import select, func
from hotel.models.common import hotel_today
from hotel.models.entities import Room, RoomType, User, Booking
from hotel.models.chat import ChatToolCall
from hotel.services.security import hash_password
from test_n5_natural_booking import hotel

@pytest.fixture
def seeded(hotel):
    c,f = hotel
    with f() as db:
        rt = db.scalar(select(RoomType))
        db.add(Room(number='202', room_type_id=rt.id, floor=2))
        db.add(User(username='adminx', full_name='Admin test', role='admin', password_hash=hash_password('StrongTest123')))
        db.commit()
    return c,f

@pytest.mark.parametrize('account',['customer','staff','adminx'])
def test_intent_followup_and_confirmation_survives(seeded, account):
    c,f=seeded;c.login(account,'StrongTest123')
    r=c.chat_send('Tôi muốn đặt phòng cho 2 người');sid=r['session_id']
    r=c.chat_send('Nhận phòng ngày mai, ở một đêm',sid)
    assert '201' in r['reply'] and '202' in r['reply'] and r['chart'] is None
    r=c.chat_send('phòng 201',sid);token=r['confirmation']['token']
    assert r['confirmation']['booking']['checkout']==str(hotel_today()+timedelta(days=2))
    r=c.chat_send('Cảm ơn',sid);assert r['confirmation']['token']==token
    r=c.chat_send('Giờ nhận phòng là mấy giờ?',sid);assert r['confirmation']['token']==token
    if account!='customer':
        r=c.chat_send('Khách nhận phòng ngày mai',sid)
        assert '201' not in r['reply'] and r['confirmation']['token']==token
    r=c.chat_send('Không đặt nữa',sid);assert r['confirmation'] is None
    with f() as db:
        assert db.scalar(select(ChatToolCall).where(ChatToolCall.idempotency_key==token)).status=='cancelled'
        assert db.scalar(select(func.count(Booking.id)))==0

@pytest.mark.parametrize('account',['customer','staff','adminx'])
def test_search_select_multi_and_replace_old_confirmation(seeded,account):
    c,f=seeded;c.login(account,'StrongTest123')
    r=c.chat_send('Tìm phòng trống ngày mai ở một đêm cho 2 người');sid=r['session_id']
    r=c.chat_send('phòng 201',sid);old=r['confirmation']['token']
    r=c.chat_send('Tôi muốn đặt 2 phòng cho 5 người',sid)
    assert r['confirmation'] is None and '201' in r['reply'] and '202' in r['reply']
    r=c.chat_send('201 và 202',sid);quote=r['confirmation']['booking']
    assert quote['room_number']=='201, 202' and quote['guests']==5 and quote['total']=='1200000.00'
    assert quote['checkout']==str(hotel_today()+timedelta(days=2))
    with f() as db:
        assert db.scalar(select(ChatToolCall).where(ChatToolCall.idempotency_key==old)).status=='cancelled'
        assert db.scalar(select(func.count(Booking.id)))==0

def test_guest_search_selection_requires_login(seeded):
    c,f=seeded
    r=c.chat_send('Tìm phòng trống ngày mai ở một đêm cho 2 người');sid=r['session_id']
    r=c.chat_send('phòng 201',sid)
    assert r['login_required'] and not r['confirmation']
    c.login('customer','StrongTest123');r=c.chat_resume_booking()
    assert r['confirmation']['booking']['room_number']=='201'
    with f() as db:assert db.scalar(select(func.count(Booking.id)))==0

def test_no_room_combination_still_keeps_dates(seeded):
    c,f=seeded;c.login('customer','StrongTest123')
    r=c.chat_send('Tìm 3 phòng trống ngày mai ở một đêm cho 5 người');sid=r['session_id']
    assert 'Không đủ' in r['reply']
    r=c.chat_send('2 phòng',sid)
    assert '201' in r['reply'] and '202' in r['reply']
    r=c.chat_send('201 và 202',sid)
    assert r['confirmation']['booking']['guests']==5
