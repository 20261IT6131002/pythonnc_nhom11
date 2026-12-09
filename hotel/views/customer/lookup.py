import tkinter as tk
from tkinter import filedialog, ttk

from hotel.views.components.booking_detail import detail_content, display_date
from hotel.views.customer.theme import WHITE, MUTED, solid_button, text
from hotel.views.components.widget_helpers import add_tree, error, success


class CustomerLookupMixin:
    def show_lookup(self, booking_code="", phone=""):
        from hotel.views.customer.travel_ui import history
        return history(self, booking_code, phone)
