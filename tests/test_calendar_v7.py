from datetime import date
import tkinter as tk
from tkinter import ttk
import pytest
from hotel.views.components import widget_helpers as w

@pytest.fixture
def root(monkeypatch):
    monkeypatch.setattr(w, 'hotel_today', lambda: date(2026, 12, 7))
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display not available')
    window.withdraw()
    yield window
    window.destroy()

def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)

def button(widget, label):
    return next(c for c in descendants(widget) if isinstance(c, ttk.Button) and c.cget('text') == label)

def open_picker(root, holder):
    button(holder, '📅').invoke()
    return next(c for c in root.winfo_children() if isinstance(c, tk.Toplevel))

def test_past_days_and_previous_month_disabled(root):
    value = tk.StringVar(value='2026-12-01')
    holder = w.date_entry(root, value, min_date=w.hotel_today)
    popup = open_picker(root, holder)
    assert button(popup, '1').instate(['disabled'])
    assert button(popup, '6').instate(['disabled'])
    assert button(popup, '‹').instate(['disabled'])
    button(popup, '1').invoke()
    assert value.get() == '2026-12-01'
    button(popup, '7').invoke()
    assert value.get() == '2026-12-07'

def test_checkout_must_follow_checkin(root):
    start = tk.StringVar(value='2026-12-07')
    end = tk.StringVar(value='2026-12-08')
    holder = w.booking_date_entry(root, start, start, end)
    popup = open_picker(root, holder)
    button(popup, '12').invoke()
    assert end.get() == '2026-12-13'
    holder = w.booking_date_entry(root, end, start, end)
    popup = open_picker(root, holder)
    assert button(popup, '12').instate(['disabled'])
    assert button(popup, 'Hôm nay').instate(['disabled'])
    button(popup, '13').invoke()
    assert end.get() == '2026-12-13'

def test_historical_report_still_selectable(root):
    value = tk.StringVar(value='2026-12-01')
    holder = w.date_entry(root, value)
    popup = open_picker(root, holder)
    assert not button(popup, '1').instate(['disabled'])
    button(popup, '‹').invoke()
    button(popup, '1').invoke()
    assert value.get() == '2026-11-01'

def test_stale_search_defaults_refreshed(root):
    start = tk.StringVar(value='2026-12-01')
    end = tk.StringVar(value='2026-12-02')
    w.refresh_booking_dates(start, end)
    assert (start.get(), end.get()) == ('2026-12-07', '2026-12-08')

def test_in_house_checkout_today_is_valid(root):
    start = tk.StringVar(value='2026-12-01')
    assert w.checkout_minimum(start) == date(2026, 12, 7)

def test_backend_rejects_past_and_same_day(monkeypatch):
    monkeypatch.setenv("GRANDSTAY_TEST_MODE", "1")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    from hotel.services import business
    monkeypatch.setattr(business, 'hotel_today', lambda: date(2026, 12, 7))
    with pytest.raises(ValueError):
        business.dates_in_order(date(2026,12,6),date(2026,12,8))
    with pytest.raises(ValueError):
        business.dates_in_order(date(2026,12,7),date(2026,12,7))
    business.dates_in_order(date(2026,12,7),date(2026,12,8))
