"""Stable imports for services and existing integrations."""
from hotel.models.room_presentation import RoomPresentation
from hotel.models.common import utc_now
from hotel.models.users import User
from hotel.models.rooms import RoomType, Room, Amenity, RoomImage, RoomRate
from hotel.models.customers import Customer
from hotel.models.bookings import Booking, BookingRoom, BookingNight, BookingFee, BookingCancellation
from hotel.models.services import HotelService, ServiceCategory, ServiceCategoryAssignment, ServiceUsage
from hotel.models.billing import Invoice, Payment, BookingDeposit, Refund
from hotel.models.audit import AuditLog
from hotel.models.n1_core import Role, UserRole, Employee, SystemSetting, EmailOtp, CustomerLinkRequest
from hotel.models.customer_services import (BookingGuest, BookingPromotion, CustomerProfile,
                                           InvoiceCustomerSnapshot, Promotion, ServiceDetails, ServiceOrder)
from hotel.models.billing import BookingPaymentRequest
from hotel.models.stays import Stay, StayRoom
from hotel.models.notifications import Notification, NotificationRead, EmailQueue
from hotel.models.service_presentation import ServicePresentation, ServicePhoto
from hotel.models.service_payment import ServicePayment

from hotel.models.gateway_receipt import GatewayReceipt
from hotel.models.operations_p1 import RoomTurnover, ServiceDeadline
