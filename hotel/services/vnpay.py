"""VNPay Sandbox v2.1.0 integration (HMAC-SHA512 signing + local HTTP callback)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import threading
import urllib.parse
from uuid import uuid4

from hotel.models.common import hotel_local_time, utc_now

DEFAULT_PAYMENT_URL = 'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html'

RESPONSE_CODES = {
    '00': 'Giao dịch thành công.',
    '07': 'Trừ tiền thành công nhưng giao dịch bị nghi ngờ gian lận.',
    '09': 'Thẻ/Tài khoản chưa đăng ký dịch vụ InternetBanking.',
    '10': 'Xác thực thông tin thẻ/tài khoản sai quá 3 lần.',
    '11': 'Đã hết hạn chờ thanh toán trên cổng VNPay.',
    '12': 'Thẻ/Tài khoản của khách hàng bị khóa.',
    '13': 'Nhập sai mật khẩu xác thực giao dịch (OTP).',
    '24': 'Khách hàng đã hủy giao dịch trên cổng VNPay.',
    '51': 'Tài khoản không đủ số dư để thực hiện giao dịch.',
    '65': 'Tài khoản đã vượt quá hạn mức giao dịch trong ngày.',
    '75': 'Ngân hàng thanh toán đang bảo trì.',
    '79': 'Nhập sai mật khẩu thanh toán quá số lần quy định.',
    '99': 'Lỗi không xác định từ cổng thanh toán VNPay.',
}


def config() -> dict:
    raw_port = os.getenv('VNPAY_RETURN_PORT', '8765').strip()
    try:
        port = max(0, int(raw_port))
    except ValueError:
        port = 0
    return {
        'tmn_code': os.getenv('VNPAY_TMN_CODE', '').strip(),
        'hash_secret': os.getenv('VNPAY_HASH_SECRET', '').strip(),
        'payment_url': os.getenv('VNPAY_PAYMENT_URL', DEFAULT_PAYMENT_URL).strip() or DEFAULT_PAYMENT_URL,
        'return_port': port,
    }


def is_configured() -> bool:
    cfg = config()
    return bool(cfg['tmn_code'] and cfg['hash_secret'])


def response_message(code: str) -> str:
    code = str(code or '').strip()
    return RESPONSE_CODES.get(code, f'Giao dịch không thành công (mã {code or "?"}).')


def sign_params(params: dict, hash_secret: str) -> tuple[str, str]:
    items = [
        (str(k), str(v))
        for k, v in sorted(params.items())
        if k not in ('vnp_SecureHash', 'vnp_SecureHashType') and v is not None and str(v) != ''
    ]
    query = '&'.join(f'{k}={urllib.parse.quote_plus(v)}' for k, v in items)
    sig = hmac.new(hash_secret.encode('utf-8'), query.encode('utf-8'), hashlib.sha512).hexdigest()
    return query, sig


def build_payment_url(
    booking_code: str,
    amount: Decimal | str | float | int,
    return_url: str,
    *,
    expire_at_utc=None,
    txn_ref: str | None = None,
    ip_addr: str = '127.0.0.1',
    order_info: str | None = None,
) -> tuple[str, str]:
    cfg = config()
    if not (cfg['tmn_code'] and cfg['hash_secret']):
        raise ValueError('Cổng thanh toán VNPay chưa được cấu hình (VNPAY_TMN_CODE / VNPAY_HASH_SECRET trong .env).')
    amt = Decimal(str(amount))
    if not amt.is_finite() or amt <= 0:
        raise ValueError('Số tiền thanh toán VNPay phải lớn hơn 0.')
    vnp_amount = str(int((amt * 100).quantize(Decimal('1'))))
    now_vn = hotel_local_time(utc_now())
    if expire_at_utc is not None:
        exp_vn = hotel_local_time(expire_at_utc)
        if exp_vn <= now_vn:
            raise ValueError('Đơn giữ phòng đã hết hạn thanh toán.')
        if (exp_vn - now_vn).total_seconds() < 60:
            raise ValueError('Thời gian giữ phòng còn dưới một phút. Vui lòng không mở giao dịch mới.')
    else:
        exp_vn = now_vn + timedelta(minutes=15)

    ref = str(txn_ref or f'{booking_code}-{now_vn:%Y%m%d%H%M%S}-{uuid4().hex[:12].upper()}').strip()
    params = {
        'vnp_Version': '2.1.0',
        'vnp_Command': 'pay',
        'vnp_TmnCode': cfg['tmn_code'],
        'vnp_Amount': vnp_amount,
        'vnp_CurrCode': 'VND',
        'vnp_BankCode': 'VNBANK',
        'vnp_TxnRef': ref,
        'vnp_OrderInfo': order_info or f'Thanh toan dat phong {booking_code}',
        'vnp_OrderType': 'other',
        'vnp_Locale': 'vn',
        'vnp_ReturnUrl': return_url,
        'vnp_IpAddr': ip_addr,
        'vnp_CreateDate': now_vn.strftime('%Y%m%d%H%M%S'),
        'vnp_ExpireDate': exp_vn.strftime('%Y%m%d%H%M%S'),
    }
    query, sig = sign_params(params, cfg['hash_secret'])
    sep = '&' if '?' in cfg['payment_url'] else '?'
    return f"{cfg['payment_url']}{sep}{query}&vnp_SecureHash={sig}", ref


def verify_return_params(params: dict) -> dict:
    cfg = config()
    if not (cfg['tmn_code'] and cfg['hash_secret']):
        raise ValueError('Cổng thanh toán VNPay chưa được cấu hình (VNPAY_TMN_CODE / VNPAY_HASH_SECRET trong .env).')
    flat = {
        str(k): (str(v[0]) if isinstance(v, (list, tuple)) and v else ('' if v is None else str(v)))
        for k, v in params.items()
    }
    received = flat.get('vnp_SecureHash', '').strip()
    signed_fields = {
        k: v for k, v in flat.items()
        if k.startswith('vnp_') and k not in ('vnp_SecureHash', 'vnp_SecureHashType')
    }
    _, expected = sign_params(signed_fields, cfg['hash_secret'])
    if not received or not hmac.compare_digest(expected.lower(), received.lower()):
        raise ValueError('Chữ ký bảo mật VNPay không hợp lệ.')
    if flat.get('vnp_TmnCode', '').strip() != cfg['tmn_code']:
        raise ValueError('Mã đơn vị VNPay (TmnCode) không khớp.')

    resp = flat.get('vnp_ResponseCode', '').strip()
    txn_status = flat.get('vnp_TransactionStatus', '').strip()
    raw_amount = flat.get('vnp_Amount', '0').strip() or '0'
    try:
        amount = (Decimal(int(raw_amount)) / Decimal('100')).quantize(Decimal('0.01'))
    except (ValueError, ArithmeticError) as exc:
        raise ValueError('Số tiền phản hồi từ VNPay không hợp lệ.') from exc
    return {
        'valid': True,
        'success': (resp == '00' and txn_status == '00'),
        'response_code': resp,
        # Retry only on an authenticated, explicitly failed transaction.
        'definitive_failure': txn_status == '02' and resp in ('09','10','11','12','13','24','51','65','75','79'),
        'transaction_status': txn_status,
        'message': response_message(resp),
        'txn_ref': flat.get('vnp_TxnRef', '').strip(),
        'transaction_no': flat.get('vnp_TransactionNo', '').strip(),
        'amount': amount,
        'bank_code': flat.get('vnp_BankCode', '').strip(),
    }


def _render_result_html(ok: bool, title: str, detail: str) -> bytes:
    color = '#147b55' if ok else '#b45532'
    icon = '&#10004;' if ok else '&#9888;'
    body = (
        '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
        '<title>GrandStay · Kết quả thanh toán VNPay</title>'
        '<style>body{font-family:Segoe UI,Arial,sans-serif;background:#f4f6f9;margin:0;padding:40px 16px;}'
        '.card{max-width:520px;margin:0 auto;background:#fff;border-radius:10px;padding:28px 32px;'
        'box-shadow:0 4px 18px rgba(24,53,78,.10);border-top:5px solid ' + color + ';}'
        'h1{margin:0 0 10px;font-size:20px;color:' + color + ';}'
        'p{color:#273b4e;line-height:1.6;margin:8px 0;font-size:15px;}'
        '.hint{color:#526b80;font-size:13px;margin-top:16px;}</style></head><body>'
        f'<div class="card"><h1>{icon} {html.escape(title)}</h1>'
        f'<p>{html.escape(detail)}</p>'
        '<p class="hint">Bạn có thể đóng tab trình duyệt này và quay lại ứng dụng GrandStay.</p>'
        '</div></body></html>'
    )
    return body.encode('utf-8')


class VNPayCallbackServer:
    """Ephemeral 127.0.0.1 HTTP server capturing VNPay ReturnUrl redirects."""

    def __init__(self, on_return):
        self._on_return = on_return
        self._server = None
        self._thread = None
        self.port = 0

    @property
    def return_url(self) -> str:
        return f'http://127.0.0.1:{self.port}/vnpay_return'

    def start(self) -> str:
        if self._server is not None:
            return self.return_url
        callback = self._on_return

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != '/vnpay_return':
                    self.send_response(404)
                    self.end_headers()
                    return
                params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
                try:
                    ok, title, detail = callback(params)
                except Exception as exc:
                    ok, title, detail = False, 'Không thể xác nhận thanh toán', str(exc)
                payload = _render_result_html(ok, title, detail)
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format, *args):
                return

        preferred = config()['return_port']
        try:
            server = ThreadingHTTPServer(('127.0.0.1', preferred), _Handler)
        except OSError:
            server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        self._server = server
        self.port = server.server_address[1]
        self._thread = threading.Thread(target=server.serve_forever, daemon=True)
        self._thread.start()
        return self.return_url

    def close(self) -> None:
        server = self._server
        self._server = None
        if server is None:
            return
        try:
            server.shutdown()
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass


def claim_transaction(db, key, reference):
    """Reserve gateway transaction atomically in the same transaction as its receipt."""
    from sqlalchemy.exc import IntegrityError
    from hotel.models.gateway_receipt import GatewayReceipt
    db.add(GatewayReceipt(key=key,reference=reference))
    try: db.flush()
    except IntegrityError as exc: raise ValueError('Giao dịch VNPay đã được ghi nhận.') from exc
