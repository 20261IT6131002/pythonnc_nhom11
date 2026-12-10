from __future__ import annotations
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from sqlalchemy import select
from hotel.models.common import hotel_local_time
from hotel.models.entities import (AuditLog, Booking, BookingDeposit, Customer,
                                   HotelService, Invoice, Payment, Refund, Room,
                                   RoomType, User)
from hotel.repositories.catalog import HotelRepository
from hotel.services import business, catalog, chatbot, finance, finance_mailer, pdf_service
from hotel.services.security import verify_password
from hotel.controllers.utils import vnd
from hotel.models.customer_services import InvoiceCustomerSnapshot


class BillingControllerMixin:
    def _mail_failed(self, db, actor, code, exc):
        # The money transaction is already committed; do not report it as failed.
        import logging
        logging.getLogger(__name__).warning('Không thể đưa email tài chính vào hàng đợi (%s).',type(exc).__name__)
        try:
            db.rollback()
            business.log_event(db,actor,'finance.email_queue_failed',str(code)+': '+type(exc).__name__)
            db.commit()
        except Exception:
            db.rollback()

    def _email_delivery(self, db):
        from hotel.services.notifications import enqueue
        return lambda recipient, subject, body, attachment=None, filename=None: enqueue(db, recipient, subject, body, attachment, filename)

    def _online_payment_access(self, db, code):
        from hotel.models.entities import BookingPaymentRequest
        booking = db.scalar(select(Booking).where(Booking.code == str(code).strip().upper()))
        if booking is None:
            raise ValueError('Không tìm thấy đơn thanh toán.')
        if self.user:
            user = self._require_user(db)
            if user.role == 'customer':
                if booking.customer.user_id != user.id:
                    raise PermissionError('Chỉ được thanh toán đơn của chính bạn.')
            else:
                self._require_staff(db)
        elif booking.code not in getattr(self, '_guest_payment_codes', set()) or booking.customer.user_id is not None:
            raise PermissionError('Khách vãng lai cần xác minh email của đơn để tiếp tục thanh toán.')
        row = db.get(BookingPaymentRequest, booking.id)
        if row is None:
            raise ValueError('Đơn này không thuộc luồng thanh toán online.')
        return booking, row

    def request_guest_payment_otp(self, code, phone):
        from hotel.services import email_otp
        from hotel.services.phone import phones_match
        from hotel.models.entities import BookingPaymentRequest
        if self.user:
            raise PermissionError('Vui lòng dùng tài khoản của bạn.')
        with self._session() as db:
            b = db.scalar(select(Booking).where(Booking.code == str(code).strip().upper()))
            if not b or b.customer.user_id or not (phones_match(b.customer.phone, phone) or b.customer.phone == str(phone).strip()) or not db.get(BookingPaymentRequest,b.id):
                raise ValueError('Không tìm thấy đơn vãng lai đúng thông tin.')
            email_otp.issue_otp(db,b.customer.email,'guest_payment')

    def verify_guest_payment_otp(self, code, phone, otp):
        from hotel.services import email_otp
        from hotel.services.phone import phones_match
        from hotel.models.entities import BookingPaymentRequest
        if self.user:
            raise PermissionError('Vui lòng dùng tài khoản của bạn.')
        with self._session() as db:
            b = db.scalar(select(Booking).where(Booking.code == str(code).strip().upper()))
            if not b or b.customer.user_id or not (phones_match(b.customer.phone, phone) or b.customer.phone == str(phone).strip()) or not db.get(BookingPaymentRequest,b.id):
                raise ValueError('Không tìm thấy đơn vãng lai đúng thông tin.')
            email_otp.consume_otp(db,b.customer.email,'guest_payment',otp)
            db.commit()
            codes = getattr(self, '_guest_payment_codes', set())
            codes.add(b.code)
            self._guest_payment_codes = codes

    def booking_payment_status(self, code):
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            b, row = self._online_payment_access(db, code)
            return booking_payment.snapshot(b,row)

    def export_booking_payment_receipt(self, code, path):
        from hotel.services import booking_payment
        with self._session() as db:
            b,row = self._online_payment_access(db,code)
            if booking_payment.state(b,row) != 'verified' or not row.deposit_id:
                raise ValueError('Chưa có phiếu thu đã xác minh.')
            binary = pdf_service.deposit_receipt_pdf(db.get(BookingDeposit,row.deposit_id),b)
        Path(path).write_bytes(binary)

    def submit_booking_payment(self, code, method, reference=''):
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            b, row = self._online_payment_access(db, code)
            b, row = booking_payment.lock(db,b.id)
            return booking_payment.submit(db,b,row,method,reference,self.user['id'] if self.user else None)

    def start_vnpay_payment(self, code, return_url):
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            b, row = self._online_payment_access(db, code)
            b, row = booking_payment.lock(db, b.id)
            return booking_payment.prepare_vnpay(db, b, row, return_url, self.user['id'] if self.user else None)

    def complete_vnpay_payment(self, code, params, *, send_email=True):
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            b, row = self._online_payment_access(db, code)
            b, row = booking_payment.lock(db, b.id)
            was_verified = row.status in ('verified', 'late_received', 'late_refunded')
            actor = self.user['id'] if self.user else None
            result = booking_payment.confirm_vnpay(db, b, row, params, actor)
            if not was_verified and result.get('state') == 'verified' and send_email:
                try:
                    from hotel.models.entities import User
                    from hotel.services.business import assigned_room_numbers
                    account = db.get(User, b.customer.user_id) if b.customer.user_id else None
                    if account and account.active and account.email_verified_at and account.email and account.role == 'customer':
                        body = (f'Đơn {b.code} đã được xác nhận thanh toán VNPay.\n'
                                f'Phòng: {assigned_room_numbers(b)}\n'
                                f'Lưu trú: {b.checkin_date:%d/%m/%Y} – {b.checkout_date:%d/%m/%Y}\n'
                                f'Số tiền: {result["amount"]} VND.\n'
                                'Vui lòng xem lịch sử đặt phòng trong GrandStay.')
                        self._email_delivery(db)(account.email, f'[GrandStay] Xác nhận đặt phòng thành công · {b.code}', body)
                except Exception as exc:
                    self._mail_failed(db, actor, b.code, exc)
            return result

    def online_payment_queue(self):
        from hotel.models.entities import BookingPaymentRequest
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            self._require_staff(db)
            pairs = db.execute(select(Booking,BookingPaymentRequest).join(BookingPaymentRequest,Booking.id == BookingPaymentRequest.booking_id).order_by(Booking.id.desc())).all()
            rows = []
            for b,row in pairs:
                item = booking_payment.snapshot(b,row)
                if item['state'] == 'submitted' or (row.method=='vnpay' and row.reference and row.status=='rejected' and not row.review_note.startswith('VNPay xác nhận giao dịch lỗi.')) or item['state']=='late_received':
                    item['customer'] = b.customer.full_name
                    rows.append(item)
            return rows

    def review_booking_payment(self, booking_id, approve, amount=None, reference='', note='', send_email=True):
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db)
            b,row = booking_payment.lock(db,int(booking_id))
            was_verified = row.status in ('verified','late_received','late_refunded')
            result = booking_payment.review(db,b,row,actor,approve,amount,reference,note)
            if approve and not was_verified and result.get('deposit_id') and send_email:
                try:
                    deposit = db.get(BookingDeposit,result['deposit_id'])
                    finance_mailer.send_deposit_confirmation(b,deposit,pdf_service.deposit_receipt_pdf(deposit,b), delivery=self._email_delivery(db))
                except Exception as exc:
                    self._mail_failed(db,actor,b.code,exc)
            return result

    def checkout_preview(self, booking_id):
        with self._session() as db:
            self._require_staff(db)
            b=self._must(db,Booking,booking_id)
            result=business.room_balance(db,b)
            now=business.local_now()
            late=now.date()>b.checkout_date or (now.date()==b.checkout_date and now.time()>business._configured_time(db,'checkout_time','12:00'))
            if late and not b.invoice and not any(f.kind=='late_checkout_fee' for f in business.stay_fees(db,b)):
                result['late_fee']=business.fee_amount(db,'late_checkout_fee')
            else: result['late_fee']=Decimal('0')
            return result

    def make_invoice(self, booking_id):
        self.expire_services()
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db)
            return business.ensure_invoice(db, self._must(db, Booking, booking_id), actor).id

    def pay(self, invoice_id, amount, method, reference=''):
        with self._session() as db:
            actor = self._require_staff(db)
            invoice = self._must(db, Invoice, invoice_id)
            payment = business.record_payment(db, invoice, amount, method, reference, actor)
            # Tự động gửi biên nhận thanh toán nếu có email khách
            try:
                finance_mailer.send_payment_receipt(invoice, payment, delivery=self._email_delivery(db))
            except Exception as exc:
                self._mail_failed(db,actor,invoice.booking_id,exc)

    def export_invoice(self, invoice_id, path, code=None, phone=None):
        with self._session() as db:
            user = self.user
            invoice = self._must(db, Invoice, invoice_id)
            if user:
                current = self._require_user(db)
                if current.role not in ('admin', 'receptionist') and invoice.booking.customer.user_id != current.id:
                    raise PermissionError('Không có quyền xuất hóa đơn của khách hàng khác.')
            else:
                from hotel.services.phone import phones_match
                if not (code and phone and invoice.booking and invoice.booking.code == str(code).strip().upper() and phones_match(invoice.booking.customer.phone, phone)):
                    raise PermissionError('Cần mã đặt phòng và số điện thoại để tải hóa đơn.')
            binary = pdf_service.invoice_pdf(invoice, db.get(InvoiceCustomerSnapshot, invoice.id))
        Path(path).write_bytes(binary)

    def send_invoice_email(self, invoice_id, recipient_email=None):
        """Gửi email hóa đơn kèm tệp PDF cho khách hàng."""
        with self._session() as db:
            self._require_staff(db)
            invoice = self._must(db, Invoice, invoice_id)
            snapshot = db.get(InvoiceCustomerSnapshot, invoice.id)
            target = finance_mailer.resolve_customer_email(
                invoice.booking,
                recipient_email or (snapshot.email if snapshot and snapshot.email else None),
            )
            if not target:
                raise ValueError('Không tìm thấy địa chỉ email hợp lệ của khách hàng để gửi hóa đơn.')
            binary = pdf_service.invoice_pdf(invoice, snapshot)
            finance_mailer.send_invoice_notification(invoice, binary, snapshot, target, delivery=self._email_delivery(db))
            return target

    def suggested_deposit(self, booking_id):
        """Tính số tiền đặt cọc gợi ý cho đơn đặt phòng."""
        with self._session() as db:
            self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            return finance.calculate_suggested_deposit(booking)

    def record_deposit(self, booking_id, amount, method, reference='', notes='', send_email=True):
        """Ghi nhận tiền đặt cọc cho đơn đặt phòng."""
        with self._session(read_committed=True) as db:
            actor = self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            deposit = finance.record_deposit(db, booking, amount, method, reference, actor, notes)
            deposit_id = deposit.id
            if send_email:
                try:
                    pdf_bytes = pdf_service.deposit_receipt_pdf(deposit, booking)
                    finance_mailer.send_deposit_confirmation(booking, deposit, pdf_bytes, delivery=self._email_delivery(db))
                except Exception as exc:
                    self._mail_failed(db,actor,booking_id,exc)
            return deposit_id

    def export_deposit_receipt(self, deposit_id, path):
        """Xuất phiếu thu tiền đặt cọc ra tệp PDF."""
        with self._session() as db:
            self._require_staff(db)
            deposit = self._must(db, BookingDeposit, deposit_id)
            binary = pdf_service.deposit_receipt_pdf(deposit, deposit.booking)
        Path(path).write_bytes(binary)

    def send_deposit_email(self, deposit_id, recipient_email=None):
        """Gửi email phiếu thu tiền đặt cọc kèm file PDF."""
        with self._session() as db:
            self._require_staff(db)
            deposit = self._must(db, BookingDeposit, deposit_id)
            target = finance_mailer.resolve_customer_email(deposit.booking, recipient_email)
            if not target:
                raise ValueError('Đơn đặt phòng chưa có thông tin email để gửi phiếu cọc.')
            binary = pdf_service.deposit_receipt_pdf(deposit, deposit.booking)
            finance_mailer.send_deposit_confirmation(deposit.booking, deposit, binary, target, delivery=self._email_delivery(db))
            return target

    def suggest_refund(self, booking_id):
        """Chính sách hiện tại: không áp dụng hoàn tiền trong hệ thống."""
        with self._session() as db:
            self._require_staff(db)
            booking = self._must(db, Booking, booking_id)
            from hotel.models.entities import BookingPaymentRequest
            request = db.get(BookingPaymentRequest, booking.id)
            if request and request.status == 'late_received':
                return {'suggested_amount': Decimal('0'), 'refundable_limit': Decimal('0'),
                        'policy': 'Khoản thanh toán đến muộn sau khi hết hạn giữ chỗ. Liên hệ lễ tân để xử lý ngoài hệ thống.',
                        'days_ahead': 0}
            return finance.suggest_cancellation_refund(booking)

    def record_refund(self, booking_id, amount, method, reason='', send_email=True, deposit_id=None):
        """Chức năng hoàn tiền trong ứng dụng đã được tắt."""
        with self._session() as db:
            self._require_staff(db)
            raise ValueError('Hệ thống hiện không áp dụng chức năng hoàn tiền.')

    def export_refund_receipt(self, refund_id, path):
        """Xuất phiếu chi hoàn tiền ra tệp PDF."""
        with self._session() as db:
            self._require_staff(db)
            refund = self._must(db, Refund, refund_id)
            binary = pdf_service.refund_receipt_pdf(refund, refund.booking)
        Path(path).write_bytes(binary)

    def send_refund_email(self, refund_id, recipient_email=None):
        """Gửi email thông báo hoàn tiền kèm tệp PDF."""
        with self._session() as db:
            self._require_staff(db)
            refund = self._must(db, Refund, refund_id)
            target = finance_mailer.resolve_customer_email(refund.booking, recipient_email)
            if not target:
                raise ValueError('Đơn đặt phòng chưa có thông tin email để gửi phiếu hoàn tiền.')
            binary = pdf_service.refund_receipt_pdf(refund, refund.booking)
            finance_mailer.send_refund_notification(refund.booking, refund, binary, target, delivery=self._email_delivery(db))
            return target

    def get_invoice_details(self, invoice_id):
        """Xem chi tiết cơ cấu một hóa đơn: tiền phòng, dịch vụ, cọc, các đợt thanh toán, hoàn tiền."""
        with self._session() as db:
            self._require_staff(db)
            inv = self._must(db, Invoice, invoice_id)
            b = inv.booking
            snapshot = db.get(InvoiceCustomerSnapshot, inv.id)
            deposits = [{'id': d.id, 'amount': vnd(d.amount), 'method': d.method,
                         'reference': d.reference, 'status': d.status,
                         'date': hotel_local_time(d.created_at).strftime('%Y-%m-%d %H:%M')}
                        for d in (b.deposits if b else [])]
            payments = [{'id': p.id, 'amount': vnd(p.amount), 'method': p.method,
                         'reference': p.reference,
                         'date': hotel_local_time(p.created_at).strftime('%Y-%m-%d %H:%M')}
                        for p in inv.payments]
            refunds = [{'id': r.id, 'amount': vnd(r.amount), 'method': r.method,
                        'reason': r.reason,
                        'date': hotel_local_time(r.created_at).strftime('%Y-%m-%d %H:%M')}
                       for r in (b.refunds if b else [])]
            deposit_total = sum((d.amount for d in b.deposits if d.status in ('paid', 'applied', 'refunded', 'forfeited')), Decimal('0')) if b else Decimal('0')
            payment_total = sum((p.amount for p in inv.payments), Decimal('0'))
            refund_total = sum((r.amount for r in b.refunds if r.status == 'completed'), Decimal('0')) if b else Decimal('0')
            net_paid = max(Decimal('0'), deposit_total + payment_total - refund_total)
            due = business.invoice_due(inv)

            return {
                'id': inv.id,
                'code': b.code if b else '',
                'customer': (snapshot.full_name if snapshot else (b.customer.full_name if b and b.customer else '')),
                'room': business.assigned_room_numbers(b) if b else '',
                'room_amount': vnd(inv.room_amount),
                'stay_fees': [{'kind': fee.kind,'amount':vnd(fee.amount)} for fee in business.stay_fees(db,b)] if b else [],
                'services_amount': vnd(inv.services_amount),
                'discount_amount': vnd(inv.discount_amount),
                'total_amount': vnd(inv.total_amount),
                'deposit_total': vnd(deposit_total),
                'payment_total': vnd(payment_total),
                'refund_total': vnd(refund_total),
                'net_paid': vnd(net_paid),
                'due': vnd(due),
                'due_raw': str(due),
                'is_paid': due == 0,
                'status': 'Đã thanh toán đủ' if due == 0 else f'Còn thiếu {vnd(due)}',
                'deposits': deposits,
                'payments': payments,
                'refunds': refunds,
            }

    def own_invoices(self):
        """Danh sách hóa đơn thuộc tài khoản khách hàng đang đăng nhập."""
        with self._session() as db:
            user = self._require_user(db)
            if user.role != 'customer':
                raise PermissionError('Chức năng chỉ dành cho tài khoản khách hàng.')
            rows = db.scalars(
                select(Invoice)
                .join(Booking, Invoice.booking_id == Booking.id)
                .join(Customer, Booking.customer_id == Customer.id)
                .where(Customer.user_id == user.id)
                .order_by(Invoice.id.desc())
            ).all()
            result = []
            for inv in rows:
                b = inv.booking
                due = business.invoice_due(inv)
                paid = max(Decimal('0'), inv.total_amount - due)
                result.append({
                    'id': inv.id,
                    'created_at': hotel_local_time(inv.created_at).strftime('%Y-%m-%d %H:%M'),
                    'code': b.code,
                    'room': business.assigned_room_numbers(b),
                    'checkin': str(b.checkin_date),
                    'checkout': str(b.checkout_date),
                    'total': vnd(inv.total_amount),
                    'paid': vnd(paid),
                    'due': vnd(due),
                    'is_paid': due == 0,
                    'status': 'Đã thanh toán đủ' if due == 0 else f'Còn thiếu {vnd(due)}',
                })
            return result

    def _customer_invoice(self, db, invoice_id):
        user = self._require_user(db)
        if user.role != 'customer':
            raise PermissionError('Chức năng chỉ dành cho khách hàng.')
        inv = db.scalar(select(Invoice).join(Booking, Invoice.booking_id == Booking.id)
            .join(Customer, Booking.customer_id == Customer.id)
            .where(Invoice.id == int(invoice_id), Customer.user_id == user.id))
        if inv is None:
            raise PermissionError('Không tìm thấy hóa đơn thuộc tài khoản của bạn.')
        return inv

    def own_invoice_detail(self, invoice_id):
        """Read-only, customer-scoped invoice and original recorded charges."""
        with self._session() as db:
            inv = self._customer_invoice(db, invoice_id)
            b = inv.booking
            customer = db.get(InvoiceCustomerSnapshot, inv.id) or b.customer
            fees = business.stay_fees(db, b)
            fee_total = sum((f.amount for f in fees), Decimal('0'))
            # Invoice.room_amount already includes stay fees: never add them twice.
            room_base = inv.room_amount - fee_total
            rows = [{'name': u.service.name, 'quantity': u.quantity,
                     'unit_price': vnd(u.unit_price), 'amount': vnd(u.unit_price * u.quantity)}
                    for u in b.usages]
            net_paid = finance.booking_net_paid(b)
            due = business.invoice_due(inv)
            return {'id': inv.id, 'code': b.code, 'room': business.assigned_room_numbers(b),
                    'customer': customer.full_name, 'email': customer.email, 'phone': customer.phone,
                    'created_at': hotel_local_time(inv.created_at).strftime('%Y-%m-%d %H:%M'),
                    'checkin': str(b.checkin_date), 'checkout': str(b.checkout_date),
                    'nights': (b.checkout_date - b.checkin_date).days,
                    'room_amount': vnd(inv.room_amount), 'base_room': vnd(room_base),
                    'fees': [{'kind': f.kind, 'amount': vnd(f.amount)} for f in fees],
                    'services': rows, 'services_amount': vnd(inv.services_amount),
                    'discount': vnd(inv.discount_amount), 'total': vnd(inv.total_amount),
                    'paid': vnd(max(Decimal('0'), inv.total_amount - due)),
                    'net_paid': vnd(net_paid), 'due': vnd(due), 'is_paid': due == 0,
                    'deposit_total': vnd(sum((d.amount for d in b.deposits if d.status in ('paid','applied','refunded','forfeited')), Decimal('0'))),
                    'payment_total': vnd(sum((p.amount for p in inv.payments), Decimal('0'))),
                    'refund_total': vnd(sum((r.amount for r in b.refunds if r.status == 'completed'), Decimal('0')))}

    def own_transactions(self):
        """Actual deposits, payments, refunds and outstanding online requests. No writes."""
        from hotel.models.entities import BookingPaymentRequest
        from hotel.services import booking_payment
        with self._session() as db:
            user = self._require_user(db)
            if user.role != 'customer':
                raise PermissionError('Chức năng chỉ dành cho khách hàng.')
            bookings = db.scalars(select(Booking).join(Customer, Booking.customer_id == Customer.id)
                                  .where(Customer.user_id == user.id)).all()
            rows = []
            for b in bookings:
                inv_id = b.invoice.id if b.invoice else None
                request = db.get(BookingPaymentRequest, b.id)
                def add(kind, rid, amount, method, status, timestamp, reference=''):
                    rows.append(dict(kind=kind, id=rid, code=b.code, invoice_id=inv_id,
                        room=business.assigned_room_numbers(b), amount=vnd(amount), method=method,
                        status=status, reference=reference or '',
                        date=hotel_local_time(timestamp).strftime('%Y-%m-%d %H:%M') if timestamp else ''))
                for d in b.deposits:
                    add('deposit', d.id, d.amount, d.method, d.status, d.created_at, d.reference)
                from hotel.models.entities import ServicePayment, ServiceOrder
                receipts=db.execute(select(ServicePayment,ServiceOrder).join(ServiceOrder,ServiceOrder.id==ServicePayment.order_id).where(ServiceOrder.booking_id==b.id,ServicePayment.state=='paid')).all()
                posted={r.invoice_payment_id for r,_ in receipts if r.invoice_payment_id is not None}
                if b.invoice:
                    for p in b.invoice.payments:
                        if p.id not in posted:add('payment', p.id, p.amount, p.method, 'recorded', p.created_at, p.reference)
                for receipt, order in receipts:
                    add('service', order.id, receipt.amount, receipt.method, 'recorded', receipt.paid_at, receipt.reference or f'DV-{order.id}')
                for r in b.refunds:
                    add('refund', r.id, r.amount, r.method, r.status, r.created_at)
                # A verified request with linked receipt is already represented by the deposit.
                if request and request.deposit_id is None:
                    add('request', b.id, request.amount, request.method, booking_payment.state(b, request),
                        request.verified_at or request.submitted_at or b.created_at, request.verified_reference or request.reference)
            return sorted(rows, key=lambda r: (r['date'], r['id']), reverse=True)

    def report(self, start, end):
        d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
        with self._session() as db:
            self._require_staff(db, admin=True)
            payments, total = business.revenue_summary(db, d1, d2)
            return {'total': vnd(total), 'count': len(payments), 'rows': [
                {'id': p.id, 'date': str(hotel_local_time(p.created_at).date()), 'code': p.invoice.booking.code,
                 'amount': vnd(p.amount)} for p in payments]}

    def export_report(self, start, end, path):
        d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
        with self._session() as db:
            self._require_staff(db, admin=True)
            payments, total = business.revenue_summary(db, d1, d2)
            binary = pdf_service.report_pdf(d1, d2, payments, total)
        Path(path).write_bytes(binary)

    def comprehensive_financial_report(self, start, end):
        """Báo cáo tài chính toàn diện có cơ cấu và danh sách chi tiết."""
        d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
        with self._session() as db:
            self._require_staff(db, admin=True)
            rep = finance.comprehensive_financial_report(db, d1, d2)
            # Định dạng VND cho giao diện
            return {
                'chart_data': {'payments': float(rep['payments_total']), 'deposits': float(rep['deposits_total']),
                               'refunds': float(rep['refunds_total']), 'net': float(rep['net_revenue']),
                               'daily_net': {day: float(amount) for day, amount in rep['daily_net'].items()},
                               'methods': [(m['name'], float(m['net'])) for m in rep['methods'].values()]},
                'date_from': str(d1),
                'date_to': str(d2),
                'payments_count': rep['payments_count'],
                'payments_total': vnd(rep['payments_total']),
                'deposits_count': rep['deposits_count'],
                'deposits_total': vnd(rep['deposits_total']),
                'refunds_count': rep['refunds_count'],
                'refunds_total': vnd(rep['refunds_total']),
                'gross_revenue': vnd(rep['gross_revenue']),
                'net_revenue': vnd(rep['net_revenue']),
                'invoices_count': rep['invoices_count'],
                'total_invoice_amount': vnd(rep['total_invoice_amount']),
                'total_due': vnd(rep['total_due']),
                'methods': [
                    {'name': m['name'],
                     'payment': vnd(m['payment']),
                     'deposit': vnd(m['deposit']),
                     'refund': vnd(m['refund']),
                     'net': vnd(m['net'])}
                    for m in rep['methods'].values()
                ],
                'room_types': [
                    {'name': name, 'count': info['count'],
                     'room_amount': vnd(info['room_amount']),
                     'services_amount': vnd(info['services_amount']),
                     'total': vnd(info['total'])}
                    for name, info in rep['room_types'].items()
                ],
                'transactions': [
                    {'id': t['id'], 'type': t['type'], 'code': t['code'],
                     'customer': t['customer'], 'amount': vnd(t['amount']),
                     'method': t['method'], 'date': t['date'], 'reference': t['reference']}
                    for t in rep['transactions']
                ],
                'operations': rep['operations'],
                'top_services': [
                    {'name': s['name'], 'quantity': s['quantity'], 'amount': vnd(s['amount'])}
                    for s in rep['top_services']
                ],
            }

    def export_comprehensive_financial_report(self, start, end, path):
        """Xuất PDF báo cáo tài chính toàn diện."""
        d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
        with self._session() as db:
            self._require_staff(db, admin=True)
            rep = finance.comprehensive_financial_report(db, d1, d2)
            binary = pdf_service.comprehensive_report_pdf(d1, d2, rep)
        Path(path).write_bytes(binary)

    def export_financial_excel(self, start, end, path):
        from hotel.services.report_excel import export_report
        d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
        with self._session() as db:
            self._require_staff(db, admin=True)
            rep = finance.comprehensive_financial_report(db,d1,d2)
        export_report(rep,path)
