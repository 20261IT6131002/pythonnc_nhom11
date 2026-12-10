"""Additive operations records; existing room and order schemas remain unchanged."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from hotel.models.database import Base
from hotel.models.common import utc_now

class RoomTurnover(Base):
    __tablename__ = 'room_turnovers'
    room_id: Mapped[int] = mapped_column(ForeignKey('rooms.id', ondelete='CASCADE'), primary_key=True)
    dirty: Mapped[bool] = mapped_column(Boolean, default=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

class ServiceDeadline(Base):
    __tablename__ = 'service_deadlines'
    order_id: Mapped[int] = mapped_column(ForeignKey('service_orders.id', ondelete='CASCADE'), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
