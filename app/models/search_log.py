from sqlalchemy import Column, String, DateTime, Integer, ForeignKey, Index
from sqlalchemy.sql import func
from app.core.database import Base

class SearchLog(Base):
    __tablename__ = "search_logs"

    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    query = Column(String(200), nullable=False)
    result_count = Column(Integer, default=0)
    ip_address = Column(String(45), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_search_query", "query"),
        Index("idx_search_created", "created_at"),
    )