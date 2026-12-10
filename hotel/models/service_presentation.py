"""Additive service presentation: photos are stored in the shared database."""
from sqlalchemy import ForeignKey, LargeBinary, String, Text, Integer
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import Mapped, mapped_column
from hotel.models.database import Base


class ServicePresentation(Base):
    __tablename__ = 'service_presentations'
    service_id: Mapped[int] = mapped_column(ForeignKey('hotel_services.id', ondelete='CASCADE'), primary_key=True)
    content: Mapped[str] = mapped_column(Text, default='')
    location: Mapped[str] = mapped_column(String(250), default='')
    hours: Mapped[str] = mapped_column(String(250), default='')
    conditions: Mapped[str] = mapped_column(Text, default='')


class ServicePhoto(Base):
    __tablename__ = 'service_photos'
    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey('hotel_services.id', ondelete='CASCADE'), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[bytes] = mapped_column(LargeBinary().with_variant(MEDIUMBLOB(), 'mysql').with_variant(MEDIUMBLOB(), 'mariadb'))
