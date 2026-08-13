from sqlalchemy import Column, String, DateTime, Float, ForeignKey, Index
from sqlalchemy.sql import func
from app.core.database import Base

class Loan(Base):
    __tablename__ = "loans"

    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    book_id = Column(String(36), ForeignKey("books.id"), nullable=False, index=True)
    checkout_date = Column(DateTime, server_default=func.now())
    due_date = Column(DateTime, nullable=False)
    return_date = Column(DateTime, nullable=True)
    status = Column(String(20), default="ACTIVE")  # ACTIVE, RETURNED
    fine_amount = Column(Float, default=0.0)

    __table_args__ = (
        Index("idx_loans_user_status", "user_id", "status"),
        Index("idx_loans_book_status", "book_id", "status"),
    )