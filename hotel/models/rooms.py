from __future__ import annotations
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, Table, Column
from sqlalchemy.orm import Mapped, mapped_column, relationship
from hotel.models.database import Base
from hotel.models.common import utc_now


room_type_amenities = Table(
    'room_type_amenities', Base.metadata,
    Column('room_type_id', ForeignKey('room_types.id', ondelete='CASCADE'), primary_key=True),
    Column('amenity_id', ForeignKey('amenities.id', ondelete='CASCADE'), primary_key=True),
)


class RoomType(Base):
    __tablename__ = 'room_types'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default='')
    capacity: Mapped[int] = mapped_column(Integer, default=2)
    area_sqm: Mapped[Decimal] = mapped_column(Numeric(7, 2), default=Decimal('0.00'))
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(12,2))
    rooms: Mapped[list['Room']] = relationship(back_populates='room_type')
    amenities: Mapped[list['Amenity']] = relationship(secondary=room_type_amenities, back_populates='room_types')


class Amenity(Base):
    __tablename__ = 'amenities'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(String(500), default='')
    room_types: Mapped[list['RoomType']] = relationship(secondary=room_type_amenities, back_populates='amenities')


class RoomImage(Base):
    __tablename__ = 'room_images'
    id: Mapped[int] = mapped_column(primary_key=True)
    room_type_id: Mapped[int] = mapped_column(ForeignKey('room_types.id', ondelete='CASCADE'), index=True)
    image_url: Mapped[str] = mapped_column(String(1000))
    caption: Mapped[str] = mapped_column(String(250), default='')
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class RoomRate(Base):
    __tablename__ = 'room_rates'
    id: Mapped[int] = mapped_column(primary_key=True)
    room_type_id: Mapped[int] = mapped_column(ForeignKey('room_types.id', ondelete='CASCADE'), index=True)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rate_kind: Mapped[str] = mapped_column(String(20), default='season')
    room_type: Mapped['RoomType'] = relationship()

class Room(Base):
    __tablename__ = 'rooms'
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    floor: Mapped[int] = mapped_column(Integer, default=1)
    room_type_id: Mapped[int] = mapped_column(ForeignKey('room_types.id'))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    room_type: Mapped['RoomType'] = relationship(back_populates='rooms')
