"""Request a service on behalf of a guest at reception."""
import re
from uuid import uuid4

from hotel.models.common import hotel_today
from hotel.views.components.service_picker import pick_service
from hotel.views.components.widget_helpers import form_dialog


def _validate_appointment(values):
    if not values['scheduled_date'] or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', values['scheduled_time']):
        raise ValueError('Hãy chọn ngày hẹn và nhập giờ theo dạng HH:MM, ví dụ 14:30.')


def request_service_dialog(parent, controller):
    bookings = controller.service_bookings()
    if not bookings:
        raise ValueError('Cần có phòng đang lưu trú và chưa chốt hóa đơn để tạo yêu cầu dịch vụ.')
    services = controller.service_catalog(public=True)
    if not services:
        raise ValueError('Chưa có dịch vụ đang cung cấp.')
    selected = pick_service(parent, bookings, services)
    if selected is None:
        return None
    booking, service = selected
    values = form_dialog(parent, 'Xác nhận yêu cầu dịch vụ', [
        ('room', 'Phòng đã chọn', f"{booking['room']} · {booking['code']}"),
        ('service', 'Dịch vụ đã chọn', f"{service['name']} ({service['price_label']}/{service['unit']})"),
        ('quantity', 'Số lượng', '1'),
        ('scheduled_date', 'Ngày hẹn', hotel_today().isoformat()),
        ('scheduled_time', 'Giờ hẹn (HH:MM, giờ VN)', ''),
        ('notes', 'Yêu cầu thêm', ''),
    ], locked_fields=('room', 'service'), validate_fields=_validate_appointment, submit_label='Xác nhận')
    if values is None:
        return None
    scheduled_at = f"{values['scheduled_date']} {values['scheduled_time']}"
    return controller.request_service(booking['id'], service['id'], values['quantity'],
        room_number=booking['room'], scheduled_at=scheduled_at, notes=values['notes'],
        request_token=uuid4().hex)
