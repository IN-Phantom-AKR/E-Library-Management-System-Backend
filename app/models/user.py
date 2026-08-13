from sqlalchemy import Column, String, DateTime, Integer, Boolean
from sqlalchemy.sql import func
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(20), default="MEMBER")  # MEMBER, LIBRARIAN, ADMIN
    created_at = Column(DateTime, server_default=func.now())
    max_borrows = Column(Integer, default=5)
    
    # Refresh token
    refresh_token = Column(String(255), nullable=True)
    refresh_token_expires = Column(DateTime, nullable=True)
    
    # Soft delete
    deleted_at = Column(DateTime, nullable=True, default=None)
    
    # Password reset
    reset_token = Column(String(255), nullable=True)
    reset_token_expires = Column(DateTime, nullable=True)
    
    # Suspension
    suspended = Column(Boolean, default=False)
    suspension_reason = Column(String(200), nullable=True)