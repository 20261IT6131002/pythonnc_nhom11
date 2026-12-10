"""Additive receipt table: one service order, at most one recorded payment."""
from datetime import datetime
from decimal import Decimal
from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from hotel.models.database import Base

class ServicePayment(Base):
    __tablename__ = 'service_payments'
    order_id: Mapped[int] = mapped_column(ForeignKey('service_orders.id'), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12,2))
    method: Mapped[str] = mapped_column(String(32), default='vnpay')
    state: Mapped[str] = mapped_column(String(20), default='awaiting')
    txn_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gateway_key: Mapped[str | None] = mapped_column(String(110), unique=True, nullable=True)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    invoice_payment_id: Mapped[int | None] = mapped_column(ForeignKey('payments.id'), unique=True, nullable=True)
