"""Unique gateway transaction claim shared by room and service payments."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from hotel.models.database import Base

class GatewayReceipt(Base):
    __tablename__='gateway_receipts'
    key: Mapped[str] = mapped_column(String(110),primary_key=True)
    reference: Mapped[str] = mapped_column(String(100),nullable=False,unique=True)
