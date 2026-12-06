"""Actual guest stays and append-only room assignment history."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from hotel.models.database import Base
from hotel.models.common import utc_now


class Stay(Base):
    __tablename__ = 'stays'
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey('bookings.id'), unique=True, index=True)
    checked_in_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='in_house')
    notes: Mapped[str] = mapped_column(Text, default='')
    booking: Mapped['Booking'] = relationship()
    room_history: Mapped[list['StayRoom']] = relationship(back_populates='stay', order_by='StayRoom.started_at')


class StayRoom(Base):
    __tablename__ = 'stay_rooms'
    id: Mapped[int] = mapped_column(primary_key=True)
    stay_id: Mapped[int] = mapped_column(ForeignKey('stays.id'), index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey('rooms.id'), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    reason: Mapped[str] = mapped_column(String(250), default='Check-in')
    room: Mapped['Room'] = relationship()
    stay: Mapped['Stay'] = relationship(back_populates='room_history')
