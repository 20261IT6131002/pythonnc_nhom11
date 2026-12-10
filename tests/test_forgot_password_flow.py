"""Regression tests for independent OTP verification and password reset."""
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select
from test_n1_auth import accounts, outbox, otp_from
from hotel.controllers.desktop_controller import DesktopController
from hotel.models.common import utc_now
from hotel.models.entities import EmailOtp, User
from hotel.services.auth import PasswordResetExpired
from hotel.views.auth import login_view as ui


def make_view(monkeypatch):
    class View:
        _switch = ui.LoginView._switch
        _send_reset_otp = ui.LoginView._send_reset_otp
        _resend_reset_otp = ui.LoginView._resend_reset_otp
        _verify_reset_otp = ui.LoginView._verify_reset_otp
        _reset_password = ui.LoginView._reset_password
        _value = ui.LoginView._value
    v = View()
    v.mode = 'forgot'
    v.pending_registration = v.pending_reset_email = None
    v._render = MagicMock()
    v.winfo_toplevel = lambda: None
    values = {'email': ' Guest@Gmail.com ', 'otp': '012345',
              'password': 'NewPassword123', 'confirmation': 'NewPassword123'}
    v.fields = {k: MagicMock() for k in values}
    for k, field in v.fields.items():
        field.get.return_value = values[k]
    v.c = SimpleNamespace(request_password_reset=MagicMock(return_value='Email sent'),
                          verify_password_reset_otp=MagicMock(), complete_password_reset=MagicMock(),
                          cancel_password_reset=MagicMock())
    monkeypatch.setattr(ui, 'error', MagicMock())
    monkeypatch.setattr(ui.messagebox, 'showinfo', MagicMock())
    return v


def test_ui_requires_verification_before_password(monkeypatch):
    v = make_view(monkeypatch)
    v._send_reset_otp()
    assert v.mode == 'forgot_otp'
    v._reset_password()
    v.c.complete_password_reset.assert_not_called()
    v._verify_reset_otp()
    v.c.verify_password_reset_otp.assert_called_once_with('guest@gmail.com', '012345')
    assert v.mode == 'forgot_password'
    v._reset_password()
    v.c.complete_password_reset.assert_called_once_with('NewPassword123', 'NewPassword123')
    assert v.mode == 'forgot_done' and v.pending_reset_email is None


def test_ui_bad_code_stays_on_otp(monkeypatch):
    v = make_view(monkeypatch)
    v._send_reset_otp()
    v.c.verify_password_reset_otp.side_effect = ValueError('Wrong OTP')
    v._verify_reset_otp()
    assert v.mode == 'forgot_otp'
    ui.error.assert_called_once()


def test_ui_smtp_failure(monkeypatch):
    v = make_view(monkeypatch)
    v.c.request_password_reset.side_effect = RuntimeError('SMTP error')
    v._send_reset_otp()
    assert v.mode == 'forgot' and v.pending_reset_email is None


def test_ui_resend_and_change_email(monkeypatch):
    v = make_view(monkeypatch)
    v._send_reset_otp()
    v._resend_reset_otp()
    assert v.c.request_password_reset.call_count == 2
    v.fields['otp'].delete.assert_called_once_with(0, 'end')
    v._verify_reset_otp()
    v.c.cancel_password_reset.reset_mock()
    v._switch('forgot')
    v.c.cancel_password_reset.assert_called_once()


def test_ui_expired_grant_returns_to_email(monkeypatch):
    v = make_view(monkeypatch)
    v._send_reset_otp()
    v._verify_reset_otp()
    v.c.complete_password_reset.side_effect = PasswordResetExpired('Expired')
    v._reset_password()
    assert v.mode == 'forgot'


@pytest.fixture
def registered(accounts, outbox):
    c, factory = accounts
    email = 'reset@example.com'
    c.request_registration_otp(email)
    c.register_customer('reset_user', 'Khách', email, 'OldPassword123', 'OldPassword123',
                        otp_from(outbox), '0912345690')
    c.request_password_reset(email)
    return c, factory, email, otp_from(outbox)


def test_backend_no_grant_no_reset(registered):
    c, _, _, _ = registered
    with pytest.raises(PasswordResetExpired):
        c.complete_password_reset('NewPassword123', 'NewPassword123')


def test_backend_bad_otp_attempt_limit(registered):
    c, factory, email, code = registered
    for _ in range(5):
        with pytest.raises(ValueError):
            c.verify_password_reset_otp(email, '000000' if code != '000000' else '111111')
    with factory() as db:
        token = db.scalar(select(EmailOtp).where(EmailOtp.email == email, EmailOtp.purpose == 'reset'))
        assert token.attempts == 5 and token.used_at is None
    with pytest.raises(ValueError):
        c.verify_password_reset_otp(email, code)


def test_backend_single_use_and_password_retry(registered):
    c, factory, email, code = registered
    c.verify_password_reset_otp(email, code)
    other = DesktopController(factory)
    with pytest.raises(ValueError):
        other.verify_password_reset_otp(email, code)
    with pytest.raises(ValueError):
        c.complete_password_reset('short', 'short')
    with pytest.raises(ValueError):
        c.complete_password_reset('NewPassword123', 'Mismatch123')
    c.complete_password_reset('NewPassword123', 'NewPassword123')
    with pytest.raises(PasswordResetExpired):
        c.complete_password_reset('Another123', 'Another123')
    assert c.login(email, 'NewPassword123')['role'] == 'customer'


def test_backend_otp_expiration(registered):
    c, factory, email, code = registered
    with factory() as db:
        token = db.scalar(select(EmailOtp).where(EmailOtp.email == email, EmailOtp.purpose == 'reset'))
        token.expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    with pytest.raises(ValueError):
        c.verify_password_reset_otp(email, code)


def test_backend_grant_expiration(registered):
    c, _, email, code = registered
    c.verify_password_reset_otp(email, code)
    c._password_reset_grant = replace(c._password_reset_grant, expires_at=utc_now()-timedelta(seconds=1))
    with pytest.raises(PasswordResetExpired):
        c.complete_password_reset('NewPassword123', 'NewPassword123')


def test_backend_resend_invalidates_grant(registered):
    c, factory, email, code = registered
    c.verify_password_reset_otp(email, code)
    with factory() as db:
        token = db.scalar(select(EmailOtp).where(EmailOtp.email == email, EmailOtp.purpose == 'reset'))
        token.issued_at -= timedelta(seconds=61)
        db.commit()
    DesktopController(factory).request_password_reset(email)
    with pytest.raises(PasswordResetExpired):
        c.complete_password_reset('NewPassword123', 'NewPassword123')


def test_backend_cancel_invalidates_grant(registered):
    c, _, email, code = registered
    c.verify_password_reset_otp(email, code)
    c.cancel_password_reset()
    with pytest.raises(PasswordResetExpired):
        c.complete_password_reset('NewPassword123', 'NewPassword123')


def test_backend_changed_password_invalidates_grant(registered):
    c, factory, email, code = registered
    c.verify_password_reset_otp(email, code)
    other = DesktopController(factory)
    other.login(email, 'OldPassword123')
    other.change_password('OldPassword123', 'Another123', 'Another123')
    with pytest.raises(PasswordResetExpired):
        c.complete_password_reset('NewPassword123', 'NewPassword123')
