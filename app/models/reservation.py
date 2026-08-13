from sqlalchemy import Column, String, DateTime, ForeignKey, Index
from sqlalchemy.sql import func
from app.core.database import Base

class Reservation(Base):
    __tablename__ = "reservations"

    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    book_id = Column(String(36), ForeignKey("books.id"), nullable=False, index=True)
    created_at = Column(DateTime, server_default=func.now())
    status = Column(String(20), default="WAITING")  # WAITING, FULFILLED, CANCELLED