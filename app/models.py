import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, Enum as SAEnum
)
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


class Base(DeclarativeBase):
    pass


class MonitorType(str, enum.Enum):
    HTTP = "http"
    KEYWORD = "keyword"
    JSON_FIELD = "json_field"
    TCP = "tcp"
    SSL = "ssl"
    STATUS_CODE = "status_code"


class MonitorStatus(str, enum.Enum):
    UP = "up"
    DOWN = "down"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


class CheckInterval(int, enum.Enum):
    THIRTY_SEC = 30
    ONE_MIN = 60
    FIVE_MIN = 300


class PlanTier(str, enum.Enum):
    FREE = "free"
    STARTER = "starter"
    PRO = "pro"


PLAN_LIMITS = {
    PlanTier.FREE: {"monitors": 3, "min_interval": 300},
    PlanTier.STARTER: {"monitors": 15, "min_interval": 60},
    PlanTier.PRO: {"monitors": 50, "min_interval": 30},
}


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    plan = Column(String(20), default=PlanTier.FREE.value)
    stripe_customer_id = Column(String(255), nullable=True)
    stripe_subscription_id = Column(String(255), nullable=True)
    api_key = Column(String(64), unique=True, nullable=True, index=True)
    status_page_slug = Column(String(100), unique=True, nullable=True, index=True)
    status_page_title = Column(String(255), default="Status")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    monitors = relationship("Monitor", back_populates="user", cascade="all, delete-orphan")
    alert_channels = relationship("AlertChannel", back_populates="user", cascade="all, delete-orphan")
    incidents = relationship("Incident", back_populates="user", cascade="all, delete-orphan")
    subscribers = relationship("StatusSubscriber", back_populates="user", cascade="all, delete-orphan")


class Monitor(Base):
    __tablename__ = "monitors"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    monitor_type = Column(String(20), default=MonitorType.HTTP.value)
    url = Column(String(2048), nullable=True)
    host = Column(String(255), nullable=True)
    port = Column(Integer, nullable=True)
    method = Column(String(10), default="GET")
    headers_json = Column(Text, nullable=True)
    body = Column(Text, nullable=True)
    keyword = Column(String(500), nullable=True)
    keyword_should_contain = Column(Boolean, default=True)
    json_path = Column(String(500), nullable=True)
    json_expected = Column(String(500), nullable=True)
    expected_status_code = Column(Integer, nullable=True)
    interval_seconds = Column(Integer, default=300)
    retries = Column(Integer, default=1)
    timeout_seconds = Column(Integer, default=30)
    category = Column(String(100), default="Website")
    is_public = Column(Boolean, default=True)
    current_status = Column(String(20), default=MonitorStatus.UNKNOWN.value)
    last_checked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    user = relationship("User", back_populates="monitors")
    checks = relationship("MonitorCheck", back_populates="monitor", cascade="all, delete-orphan")


class MonitorCheck(Base):
    __tablename__ = "monitor_checks"
    id = Column(Integer, primary_key=True)
    monitor_id = Column(Integer, ForeignKey("monitors.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False)
    response_time_ms = Column(Float, nullable=True)
    status_code = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, index=True)
    monitor = relationship("Monitor", back_populates="checks")


class AlertChannel(Base):
    __tablename__ = "alert_channels"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    channel_type = Column(String(20), nullable=False)  # email, telegram, webhook
    config_json = Column(Text, nullable=False)  # JSON: {email, chat_id, url, etc.}
    alert_on_down = Column(Boolean, default=True)
    alert_on_recovery = Column(Boolean, default=True)
    alert_on_ssl_expiry = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    user = relationship("User", back_populates="alert_channels")


class Incident(Base):
    __tablename__ = "incidents"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    monitor_id = Column(Integer, ForeignKey("monitors.id"), nullable=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(20), default="investigating")  # investigating, identified, monitoring, resolved
    is_auto = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    user = relationship("User", back_populates="incidents")


class StatusSubscriber(Base):
    __tablename__ = "status_subscribers"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    email = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    user = relationship("User", back_populates="subscribers")
