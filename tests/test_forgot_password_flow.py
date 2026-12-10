"""Headless regression tests of the two-step recovery workflow."""
from types import SimpleNamespace
from unittest.mock import MagicMock

from hotel.views.auth import login_view as ui


def make_view(monkeypatch):
    class View:
        _switch = ui.LoginView._switch
        _send_reset_otp = ui.LoginView._send_reset_otp
        _resend_reset_otp = ui.LoginView._resend_reset_otp
        _reset_password = ui.LoginView._reset_password
        _value = ui.LoginView._value

    view = View()
    view.mode = 'forgot'
    view.pending_registration = None
    view.pending_reset_email = None
    view._render = MagicMock()
    view.winfo_toplevel = lambda: None
    view.fields = {k: MagicMock() for k in ('email', 'otp', 'password', 'confirmation')}
    values = {'email': ' Guest@Gmail.com ', 'otp': '012345',
              'password': 'NewPassword123', 'confirmation': 'NewPassword123'}
    for k, field in view.fields.items():
        field.get.return_value = values[k]
    view.c = SimpleNamespace(request_password_reset=MagicMock(return_value='Nếu email đã xác minh...'),
                             reset_password_with_otp=MagicMock())
    monkeypatch.setattr(ui, 'error', MagicMock())
    monkeypatch.setattr(ui.messagebox, 'showinfo', MagicMock())
    return view


def test_send_then_reset_same_email(monkeypatch):
    v = make_view(monkeypatch)
    v._reset_password()
    v.c.reset_password_with_otp.assert_not_called()
    v._send_reset_otp()
    assert v.mode == 'forgot_otp'
    assert v.pending_reset_email == 'guest@gmail.com'
    v.c.request_password_reset.assert_called_once_with('guest@gmail.com')
    v.fields['email'].get.return_value = 'different@gmail.com'
    v._reset_password()
    v.c.reset_password_with_otp.assert_called_once_with('guest@gmail.com', '012345',
                                                        'NewPassword123', 'NewPassword123')
    assert v.mode == 'login'
    assert v.pending_reset_email is None


def test_smtp_error_does_not_advance(monkeypatch):
    v = make_view(monkeypatch)
    v.c.request_password_reset.side_effect = RuntimeError('SMTP error')
    v._send_reset_otp()
    assert v.mode == 'forgot'
    assert v.pending_reset_email is None
    v._render.assert_not_called()
    ui.error.assert_called_once()


def test_resend_and_change_email(monkeypatch):
    v = make_view(monkeypatch)
    v._send_reset_otp()
    v._resend_reset_otp()
    assert v.c.request_password_reset.call_count == 2
    v.fields['otp'].delete.assert_called_once_with(0, 'end')
    v._switch('forgot')
    assert v.pending_reset_email == 'guest@gmail.com'
    v._switch('register')
    assert v.pending_reset_email is None


def test_invalid_otp_stays_on_second_step(monkeypatch):
    v = make_view(monkeypatch)
    v._send_reset_otp()
    v.c.reset_password_with_otp.side_effect = ValueError('OTP incorrect')
    v._reset_password()
    assert v.mode == 'forgot_otp'
    assert v.pending_reset_email == 'guest@gmail.com'
    ui.error.assert_called_once()
