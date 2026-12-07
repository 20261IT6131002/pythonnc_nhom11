from __future__ import annotations
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from hotel.models.database import Base
from hotel.models.common import utc_now


class Booking(Base):
    __tablename__ = 'bookings'
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey('customers.id'))
    room_id: Mapped[int] = mapped_column(ForeignKey('rooms.id'))
    checkin_date: Mapped[date] = mapped_column(Date)
    checkout_date: Mapped[date] = mapped_column(Date)
    guests: Mapped[int] = mapped_column(Integer, default=1)
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(12,2))
    status: Mapped[str] = mapped_column(String(20), default='pending')
    notes: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    customer: Mapped['Customer'] = relationship()
    room: Mapped['Room'] = relationship()
    room_assignments: Mapped[list['BookingRoom']] = relationship(
        back_populates='booking', cascade='all, delete-orphan')
    nightly_charges: Mapped[list['BookingNight']] = relationship(back_populates='booking', cascade='all, delete-orphan', order_by='BookingNight.day')
    usages: Mapped[list['ServiceUsage']] = relationship(back_populates='booking')
    invoice: Mapped['Invoice | None'] = relationship(back_populates='booking', uselist=False)
    deposits: Mapped[list['BookingDeposit']] = relationship('BookingDeposit', back_populates='booking')
    refunds: Mapped[list['Refund']] = relationship('Refund', back_populates='booking')


class BookingRoom(Base):
    """Per-room reservation snapshot for single- and multi-room bookings."""
    __tablename__ = 'booking_rooms'
    __table_args__ = (UniqueConstraint('booking_id', 'room_id', name='uq_booking_room'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey('bookings.id', ondelete='CASCADE'), index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey('rooms.id'), index=True)
    guests: Mapped[int] = mapped_column(Integer, default=1)
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    booking: Mapped['Booking'] = relationship(back_populates='room_assignments')
    room: Mapped['Room'] = relationship()


class BookingNight(Base):
    """Exact nightly total for the entire booking (all rooms), independent of future price changes."""
    __tablename__ = 'booking_nights'
    __table_args__ = (UniqueConstraint('booking_id', 'day', name='uq_booking_night'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey('bookings.id', ondelete='CASCADE'), index=True)
    day: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    booking: Mapped['Booking'] = relationship(back_populates='nightly_charges')


class BookingFee(Base):
    """Snapshot of optional early/late charges; one charge per kind per booking."""
    __tablename__ = 'booking_fees'
    __table_args__ = (UniqueConstraint('booking_id','kind',name='uq_booking_fee_kind'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey('bookings.id'), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    amount: Mapped[Decimal] = mapped_column(Numeric(12,2))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class BookingCancellation(Base):
    """Freeze the cancellation decision at the time the room is released."""
    __tablename__ = 'booking_cancellations'
    booking_id: Mapped[int] = mapped_column(ForeignKey('bookings.id'), primary_key=True)
    refundable: Mapped[Decimal] = mapped_column(Numeric(12,2))
    refunds_before: Mapped[Decimal] = mapped_column(Numeric(12,2))
    policy: Mapped[str] = mapped_column(Text)
    days_ahead: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
