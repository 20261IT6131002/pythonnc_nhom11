"""Compact interactive room board, grouped by floor; no direct database writes."""
import tkinter as tk
from tkinter import ttk
from datetime import date, timedelta
from collections import Counter
from hotel.models.common import hotel_today
from hotel.views.components.widget_helpers import date_entry
from hotel.views.operations_theme import (ACCENT, BACKGROUND, EDGE, INK, MUTED, NAVY, PANEL_TINT,
                                          SEMIBOLD, SIDEBAR, SUCCESS, SUCCESS_TINT, WARNING,
                                          WARNING_TINT, WHITE, text)

STATES = {
    'available': ('Có thể đặt', SUCCESS_TINT, SUCCESS),
    'reserved': ('Đã giữ/đặt', WARNING_TINT, WARNING),
    'occupied': ('Đang có khách', PANEL_TINT, ACCENT),
    'inactive': ('Ngừng bán', SIDEBAR, MUTED),
}

def room_board(view):
    from hotel.views.receptionist.modern_frontdesk import board
    return board(view, False)
