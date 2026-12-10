"""Customer reservation pages; all data remains controller-authorized."""

class CustomerLookupMixin:
    def show_lookup(self, booking_code="", phone=""):
        from hotel.views.customer.account_ui import bookings
        return bookings(self, booking_code)
