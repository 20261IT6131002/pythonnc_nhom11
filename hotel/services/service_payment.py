"""Service payments. A browser return is accepted only with a verified signature,
exact transaction reference and amount. Never infer payment from a UI action."""
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import select
from hotel.models.common import utc_now
from hotel.models.entities import (ServicePayment, ServiceOrder, HotelService, User,
    BookingDeposit, Payment, BookingPaymentRequest)
from hotel.services import business, vnpay, service_orders


def locked(db, order_id, actor_id):
    initial = db.get(ServiceOrder, int(order_id))
    if initial is None:
        raise ValueError('Yêu cầu dịch vụ không tồn tại.')
    booking = service_orders.locked_booking(db, initial.booking_id)
    actor = service_orders.authorize_booking(db, booking, actor_id)
    db.scalar(select(HotelService.id).where(HotelService.id == initial.service_id).with_for_update())
    order = db.scalar(select(ServiceOrder).where(ServiceOrder.id == initial.id).with_for_update().execution_options(populate_existing=True))
    row = db.scalar(select(ServicePayment).where(ServicePayment.order_id == order.id).with_for_update().execution_options(populate_existing=True))
    return booking, actor, order, row


def snapshot(order, row, db=None):
    from hotel.services.operations_p1 import deadline
    from hotel.models.common import hotel_local_time
    limit = deadline(db, order) if db is not None else None
    return dict(expires_in=max(0, int((limit-utc_now()).total_seconds())) if limit else None,
                order_id=order.id, status=order.status, state='expired' if order.status=='cancelled' else ('processing' if unresolved(row) else row.state) if row else 'awaiting',
                amount=str(order.unit_price * order.quantity), reference=(row.reference or '') if row else '')


def _payable(db, b, order, *, callback=False):
    service_orders.require_open_stay(db, b)
    if order.status != 'confirmed':
        raise ValueError('Chỉ thanh toán yêu cầu đã được lễ tân xác nhận và chưa thanh toán.')
    from hotel.services.operations_p1 import deadline
    limit = deadline(db, order)
    if not callback and limit and limit <= utc_now():
        raise ValueError('Đã hết hạn thanh toán dịch vụ. Vui lòng tạo yêu cầu mới.')


def _finish(db, b, actor, order, row, method, reference, *, _commit=True):
    row.state='paid'; row.method=method; row.reference=reference; row.recorded_by=actor.id; row.paid_at=utc_now()
    order.status='paid'
    business.log_event(db, actor.id, 'service.payment', f'{b.code} / DV-{order.id}: {row.amount}')
    if _commit: db.commit()
    return snapshot(order,row)


def counter(db, order_id, actor_id, amount, method, reference='', *, _commit=True, _same_batch=False):
    b, actor, order, row = locked(db, order_id, actor_id)
    service_orders.require_request_access(actor)
    _payable(db,b,order)
    requester=db.get(User,order.requested_by) if order.requested_by else None
    if requester and requester.role=='customer':
        raise ValueError('Yêu cầu online cần thanh toán VNPay bởi khách hàng.')
    if row and row.state not in ('awaiting','failed'):
        raise ValueError('Yêu cầu đã thu tiền hoặc đang chờ kết quả ngân hàng.')
    amount=business.money(amount)
    if amount != order.unit_price * order.quantity or amount < 0:
        raise ValueError('Phải thu đúng 100% chi phí dịch vụ.')
    if method not in ('cash','bank_transfer','card_manual'):
        raise ValueError('Phương thức không hợp lệ.')
    ref=str(reference).strip()[:100]
    if method!='cash' and not ref:
        raise ValueError('Nhập mã giao dịch thực tế.')
    if method!='cash' and not _same_batch and (db.scalar(select(ServicePayment.order_id).where(ServicePayment.method==method,ServicePayment.reference==ref,ServicePayment.state=='paid')) is not None or db.scalar(select(BookingDeposit.id).where(BookingDeposit.method==method,BookingDeposit.reference==ref)) is not None or db.scalar(select(Payment.id).where(Payment.method==method,Payment.reference==ref)) is not None):
        raise ValueError('Mã giao dịch đã được ghi nhận.')
    if row is None:
        row=ServicePayment(order_id=order.id,amount=amount);db.add(row)
    return _finish(db,b,actor,order,row,method,ref,_commit=_commit)


def unresolved(row):
    if not row:return False
    if row.state=='processing':return True
    # V16 marked browser cancellation as failed; those old attempts were never queried.
    return row.state=='failed' and bool(row.txn_ref) and len(row.txn_ref.rsplit('-',2))!=3


def start(db, order_id, actor_id, return_url):
    b,actor,order,row=locked(db,order_id,actor_id)
    if actor.role!='customer':raise PermissionError('Chỉ khách sở hữu đơn được thanh toán online.')
    _payable(db,b,order)
    if row and (row.state not in ('awaiting','failed') or unresolved(row)):
        raise ValueError('Đã mở giao dịch VNPay. Không thanh toán lại; liên hệ lễ tân nếu chưa nhận kết quả.')
    if order.scheduled_at and order.scheduled_at<=service_orders._local_now():
        raise ValueError('Giờ hẹn đã qua. Vui lòng liên hệ lễ tân.')
    amount=order.unit_price*order.quantity
    if row is None:
        row=ServicePayment(order_id=order.id,amount=amount);db.add(row)
    if amount==0:
        return {'snapshot':_finish(db,b,actor,order,row,'free',''),'url':''}
    from hotel.services.operations_p1 import deadline
    url,ref=vnpay.build_payment_url(f'DV{order.id}',amount,return_url,expire_at_utc=deadline(db,order),order_info=f'Thanh toan dich vu DV-{order.id}')
    row.txn_ref=ref;row.state='processing';row.method='vnpay'
    db.commit()
    return {'url':url,'txn_ref':ref,'snapshot':snapshot(order,row)}


def complete(db, order_id, actor_id, params):
    b,actor,order,row=locked(db,order_id,actor_id)
    if actor.role!='customer':raise PermissionError('Không có quyền xác nhận thanh toán này.')
    verified=vnpay.verify_return_params(params)
    return _apply_verified(db,b,actor,order,row,verified)


def _apply_verified(db,b,actor,order,row,verified):
    if not row or not row.txn_ref or verified['txn_ref'] != row.txn_ref:
        raise ValueError('Mã tham chiếu VNPay không khớp yêu cầu dịch vụ.')
    txn=verified['transaction_no']; key='vnpay:'+txn
    if row.state=='paid':
        if verified['success'] and row.gateway_key==key and verified['amount']==row.amount:return snapshot(order,row)
        raise ValueError('Dịch vụ đã thanh toán.')
    if row.state not in ('processing','failed'):raise ValueError('Không có giao dịch đang chờ.')
    if verified['amount']!=row.amount:raise ValueError('Số tiền VNPay không khớp.')
    if not verified['success']:
        if row.state=='failed' and not unresolved(row) and not verified.get('definitive_failure'):
            return snapshot(order,row)
        # Keep the reservation until a definite gateway failure is known. A lost
        # callback is not proof of failure; no automatic second charge.
        row.state='failed' if verified.get('definitive_failure') else 'processing'
        db.commit();return snapshot(order,row)
    _payable(db,b,order,callback=True)
    if not txn or len(txn)>100:raise ValueError('Thiếu mã giao dịch VNPay.')
    if (db.scalar(select(ServicePayment.order_id).where(ServicePayment.gateway_key==key)) is not None
        or db.scalar(select(BookingPaymentRequest.booking_id).where(BookingPaymentRequest.verified_reference==key)) is not None
        or db.scalar(select(BookingDeposit.id).where(BookingDeposit.method=='vnpay',BookingDeposit.reference==txn)) is not None):
        raise ValueError('Giao dịch đã được ghi nhận.')
    vnpay.claim_transaction(db,key,row.txn_ref)
    row.gateway_key=key
    return _finish(db,b,actor,order,row,'vnpay',txn)


def unposted(db, booking_id=None):
    q=select(ServicePayment,ServiceOrder).join(ServiceOrder,ServicePayment.order_id==ServiceOrder.id).where(ServicePayment.state=='paid',ServicePayment.invoice_payment_id.is_(None))
    if booking_id is not None:q=q.where(ServiceOrder.booking_id==booking_id)
    return q


def counter_batch(db, order_ids, actor_id, amount, method, reference=''):
    """One actual counter collection, allocated to each order in one transaction."""
    ids = [int(i) for i in order_ids]
    if not ids or len(ids)>50 or len(set(ids))!=len(ids):
        raise ValueError('Danh sách yêu cầu dịch vụ không hợp lệ.')
    rows = [db.get(ServiceOrder, i) for i in ids]
    if any(r is None for r in rows) or len({(r.booking_id,r.room_number) for r in rows})!=1:
        raise ValueError('Chỉ thu chung dịch vụ của cùng phòng và đơn lưu trú.')
    # Parent booking first, then service locks in deterministic order.
    booking = service_orders.locked_booking(db, rows[0].booking_id)
    service_orders.require_request_access(service_orders.authorize_booking(db,booking,actor_id))
    ordered = sorted(rows,key=lambda r:(r.service_id,r.id))
    locked_rows = [locked(db,r.id,actor_id)[2] for r in ordered]
    total = sum((r.unit_price*r.quantity for r in locked_rows), Decimal('0'))
    if business.money(amount)!=total:
        raise ValueError('Phải thu đúng 100% tổng tiền các dịch vụ đã chọn.')
    result=[]
    for i,r in enumerate(locked_rows):
        result.append(counter(db,r.id,actor_id,r.unit_price*r.quantity,method,reference,
                              _commit=False,_same_batch=i>0))
        db.flush()
    db.commit()
    return result
