"""Pure payment display helpers: distinguish prepayment from final invoice."""
from decimal import Decimal


def payment_label(state, balance_due=None, has_invoice=False, invoice_due=None, deposit=0, booking_status=None):
    if state in ('late_received','late_refunded'):
        return 'Tiền đến muộn · liên hệ lễ tân xử lý' if state=='late_received' else 'Đã xử lý khoản tiền đến muộn'
    if booking_status in ('cancelled','expired','no_show'):
        return 'Đơn đã hủy / hết hiệu lực · xem chi tiết giao dịch'
    if has_invoice:
        return 'Đã thanh toán đủ' if invoice_due == 0 else 'Hóa đơn còn phải thu'
    if state=='verified':
        return 'Đã thanh toán tiền phòng' if balance_due == 0 else 'Đã trả trước · còn chênh lệch tiền phòng'
    if deposit and Decimal(str(deposit))>0:
        return 'Đã đặt cọc'
    return {'awaiting':'Chờ thanh toán','submitted':'Đang chờ xác minh','rejected':'Thanh toán chưa thành công','expired':'Hết hạn thanh toán','cancelled':'Đã hủy thanh toán'}.get(state,'Chưa thanh toán')
