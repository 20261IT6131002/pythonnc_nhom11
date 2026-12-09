"""Optional room-specific presentation. Existing room types remain unchanged."""
from sqlalchemy import ForeignKey, Text, String
from sqlalchemy.orm import Mapped, mapped_column
from hotel.models.database import Base

class RoomPresentation(Base):
    __tablename__ = 'room_presentations'
    room_id: Mapped[int] = mapped_column(ForeignKey('rooms.id', ondelete='CASCADE'), primary_key=True)
    description: Mapped[str] = mapped_column(Text, default='')
    view_label: Mapped[str] = mapped_column(String(250), default='')
    images_json: Mapped[str] = mapped_column(Text, default='[]')
