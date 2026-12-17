from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String
from database import Base


class OrderModel(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    track_code = Column(String(20), unique=True, index=True, nullable=False)
    client_name = Column(String(100), nullable=False)
    phone = Column(String(25), index=True, nullable=False)
    device_type = Column(String(80), nullable=False)
    issue = Column(String(500), nullable=False)
    estimated_price = Column(String(80), default="За результатами діагностики")
    status = Column(String(50), default="Прийнято в роботу", nullable=False)
    admin_comment = Column(String(600), default="", nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class B2BRequestModel(Base):
    __tablename__ = "b2b_requests"

    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String(120), nullable=False)
    contact_person = Column(String(100), nullable=False)
    contact_info = Column(String(120), nullable=False)
    cooperation_type = Column(String(100), nullable=False)
    details = Column(String(600), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
