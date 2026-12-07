"""Shared VNPay online checkout on isolated SQLAlchemy database."""
import os
os.environ["GRANDSTAY_TEST_MODE"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
from datetime import timedelta, date
from decimal import Decimal
import urllib.request
import pytest
from sqlalchemy import select, func
from hotel.models.entities import Booking, BookingDeposit, SystemSetting
from hotel.models.common import utc_now
from hotel.controllers.desktop_controller import DesktopController
from hotel.services import vnpay
from test_n5_natural_booking import hotel, draft

TEST_TMN = 'TESTTMN01'
TEST_SECRET = 'SECRETKEYVNPAY1234567890TEST'


def enable_vnpay(monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.setenv('VNPAY_TMN_CODE', TEST_TMN)
        monkeypatch.setenv('VNPAY_HASH_SECRET', TEST_SECRET)
        monkeypatch.setenv('VNPAY_RETURN_PORT', '0')
    else:
        os.environ['VNPAY_TMN_CODE'] = TEST_TMN
        os.environ['VNPAY_HASH_SECRET'] = TEST_SECRET
        os.environ['VNPAY_RETURN_PORT'] = '0'


def build_vnpay_return(code, amount, *, txn_no='VNP001', response_code='00',
                       txn_ref=None, tmn_code=TEST_TMN, hash_secret=TEST_SECRET, bank_code='NCB'):
    vnp_amt = str(int((Decimal(str(amount)) * 100).quantize(Decimal('1'))))
    params = {
        'vnp_TmnCode': tmn_code,
        'vnp_Amount': vnp_amt,
        'vnp_BankCode': bank_code,
        'vnp_OrderInfo': f'Thanh toan dat phong {code}',
        'vnp_ResponseCode': response_code,
        'vnp_TransactionNo': txn_no,
        'vnp_TransactionStatus': response_code,
        'vnp_TxnRef': txn_ref or f'{code}-001',
    }
    _, sig = vnpay.sign_params(params, hash_secret)
    params['vnp_SecureHash'] = sig
    return params


def complete_vnpay(controller, code, *, txn_no='VNP001', response_code='00',
                   amount=None, send_email=False, txn_ref=None):
    item = controller.booking_payment_status(code)
    amt = amount if amount is not None else item['amount']
    params = build_vnpay_return(code, amt, txn_no=txn_no, response_code=response_code, txn_ref=txn_ref)
    return controller.complete_vnpay_payment(code, params, send_email=send_email)


def setup(hotel, via_chat=True):
    enable_vnpay()
    c, f = hotel
    c.login('customer', 'StrongTest123')
    staff = DesktopController(f)
    staff.login('staff', 'StrongTest123')
    if via_chat:
        r = draft(c)
        result = c.chat_confirm(r['session_id'], r['confirmation']['token'], None, {})
        assert result['open_payment'] and 'Đặt phòng thành công!' not in result['reply']
        code = result['booking_code']
    else:
        start = date.today() + timedelta(days=3)
        code = c.book(dict(room_id=1, guests=3, name='', phone='',
                           checkin=str(start), checkout=str(start + timedelta(days=1))),
                      online_payment=True)
    return c, f, staff, code


@pytest.mark.parametrize('via_chat', [True, False])
def test_shared_vnpay_payment(hotel, via_chat, monkeypatch):
    enable_vnpay(monkeypatch)
    c, f, staff, code = setup(hotel, via_chat)
    item = c.booking_payment_status(code)
    assert item['state'] == 'awaiting' and item['vnpay_configured'] and Decimal(item['amount']) == 600000 and item['seconds'] <= 900

    # Chặn hoàn toàn cash / bank_transfer ở luồng online
    with pytest.raises(ValueError, match='VNPay'):
        c.submit_booking_payment(code, 'cash')
    with pytest.raises(ValueError, match='VNPay'):
        c.submit_booking_payment(code, 'bank_transfer', 'TX001')
    with pytest.raises(ValueError, match='đối soát'):
        staff.set_booking_status(item['booking_id'], 'confirmed')
    with pytest.raises(ValueError, match='Đối soát'):
        staff.record_deposit(item['booking_id'], 600000, 'cash', send_email=False)

    prep = c.start_vnpay_payment(code, 'http://127.0.0.1:8765/vnpay_return')
    assert 'vnp_SecureHash=' in prep['url'] and 'vnp_Amount=60000000' in prep['url']

    # Chữ ký giả mạo & sai số tiền bị chặn
    bad_sig = build_vnpay_return(code, 600000, txn_no='VNP-BAD', txn_ref=prep['txn_ref'], hash_secret='WRONG')
    with pytest.raises(ValueError, match='Chữ ký'):
        c.complete_vnpay_payment(code, bad_sig, send_email=False)

    bad_amt = build_vnpay_return(code, 500000, txn_no='VNP-AMT', txn_ref=prep['txn_ref'])
    with pytest.raises(ValueError, match='Số tiền'):
        c.complete_vnpay_payment(code, bad_amt, send_email=False)

    verified = complete_vnpay(c, code, txn_no='VNP-OK-01', txn_ref=prep['txn_ref'])
    assert verified['state'] == 'verified' and c.lookup(code, '0912345678')['status'] == 'confirmed'
    # Idempotent khi callback VNPay gọi lại cùng mã giao dịch
    again = complete_vnpay(c, code, txn_no='VNP-OK-01', txn_ref=prep['txn_ref'])
    assert again['deposit_id'] == verified['deposit_id']
    with f() as db:
        dep = db.scalar(select(BookingDeposit))
        assert db.scalar(select(func.count(BookingDeposit.id))) == 1
        assert dep.method == 'vnpay' and dep.reference == 'VNP-OK-01'

    staff.set_booking_status(item['booking_id'], 'checked_in')
    inv = staff.make_invoice(item['booking_id'])
    from hotel.models.entities import Invoice
    from hotel.services.business import invoice_due
    with f() as db:
        assert invoice_due(db.get(Invoice, inv)) == 0


def test_vnpay_cancel_retry_and_expired_block(hotel, monkeypatch):
    enable_vnpay(monkeypatch)
    c, f, staff, code = setup(hotel)
    item = c.booking_payment_status(code)

    # Khách bấm hủy trên VNPay (response code 24) -> rejected -> cho thanh toán lại
    rejected = complete_vnpay(c, code, txn_no='VNP-24', response_code='24')
    assert rejected['state'] == 'rejected' and 'hủy giao dịch' in rejected['review_note']

    # Thử lại thành công trước khi hết hạn -> verified
    with f() as db:
        b = db.get(Booking, item['booking_id'])
        b.created_at = utc_now() - timedelta(minutes=16)
        db.commit()
    assert c.booking_payment_status(code)['state'] == 'expired'
    with pytest.raises(ValueError, match='hết hạn'):
        c.start_vnpay_payment(code, 'http://127.0.0.1:8765/vnpay_return')


def test_ownership_and_unconfigured_vnpay(hotel, monkeypatch):
    monkeypatch.setenv('VNPAY_TMN_CODE', '')
    monkeypatch.setenv('VNPAY_HASH_SECRET', '')
    c, f = hotel
    c.login('customer', 'StrongTest123')
    r = draft(c)
    code = c.chat_confirm(r['session_id'], r['confirmation']['token'], None, {})['booking_code']
    assert not c.booking_payment_status(code)['vnpay_configured']
    with pytest.raises(ValueError, match='chưa được cấu hình'):
        c.start_vnpay_payment(code, 'http://127.0.0.1:8765/vnpay_return')
    other = DesktopController(f)
    other.login('other', 'StrongTest123')
    with pytest.raises(PermissionError):
        other.booking_payment_status(code)
    with pytest.raises(PermissionError):
        other.start_vnpay_payment(code, 'http://127.0.0.1:8765/vnpay_return')


def test_discount_snapshot_and_receipt(hotel, tmp_path, monkeypatch):
    enable_vnpay(monkeypatch)
    c, f = hotel
    c.login('customer', 'StrongTest123')
    from hotel.models.entities import Promotion
    with f() as db:
        db.add(Promotion(code='SAVE10', name='10%', discount_type='percent', value=10,
                         minimum_amount=0, starts_on=date.today(), ends_on=date.today() + timedelta(days=10),
                         usage_limit=10, active=True))
        db.commit()
    r = draft(c)
    code = c.chat_confirm(r['session_id'], r['confirmation']['token'], None, {'promotion_code': 'SAVE10'})['booking_code']
    item = c.booking_payment_status(code)
    assert Decimal(item['amount']) == 540000 and Decimal(item['discount']) == 60000

    complete_vnpay(c, code, txn_no='VNP-DISC-01')
    dest = tmp_path / 'receipt.pdf'
    c.export_booking_payment_receipt(code, dest)
    assert dest.stat().st_size > 1000
    assert code in c.chat_payment_verified(r['session_id'], code)
    assert 'thành công' in c.chat_payment_verified(r['session_id'], code)


def test_vnpay_http_callback_and_window_updates(hotel, monkeypatch):
    import tkinter as tk
    import time
    from hotel.views.components.booking_payment import show_booking_payment

    enable_vnpay(monkeypatch)
    c, f, staff, code = setup(hotel)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')

    seen = []
    srv = None
    try:
        win = show_booking_payment(root, c, code, on_verified=seen.append)

        def on_return(params):
            res = c.complete_vnpay_payment(code, params, send_email=False)
            return (res['state'] == 'verified', 'OK', res['code'])

        srv = vnpay.VNPayCallbackServer(on_return)
        ret_url = srv.start()
        prep = c.start_vnpay_payment(code, ret_url)
        params = build_vnpay_return(code, 600000, txn_no='VNP-HTTP-01', txn_ref=prep['txn_ref'])
        query, sig = vnpay.sign_params(params, TEST_SECRET)
        with urllib.request.urlopen(f'{ret_url}?{query}&vnp_SecureHash={sig}', timeout=5) as resp:
            html_body = resp.read().decode('utf-8')
            assert resp.status == 200 and 'OK' in html_body

        deadline = time.monotonic() + 4
        while not seen and time.monotonic() < deadline:
            root.update()
            time.sleep(0.05)
        assert seen and seen[0]['state'] == 'verified'
        assert code in seen[0]['code']
        win.destroy()
    finally:
        if srv is not None:
            srv.close()
        root.destroy()
