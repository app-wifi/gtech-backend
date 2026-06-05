import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String, Boolean, Float, Integer, DateTime,
    ForeignKey, Text, Enum as SAEnum
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, ARRAY
import enum

from ..database import Base


def utcnow():
    return datetime.now(timezone.utc)


# ── Enums ─────────────────────────────────────────────────────
class LicenseType(str, enum.Enum):
    annual   = "annual"
    lifetime = "lifetime"
    trial    = "trial"


class LicenseStatus(str, enum.Enum):
    active   = "active"
    expired  = "expired"
    revoked  = "revoked"
    inactive = "inactive"


class DeviceStatus(str, enum.Enum):
    connected    = "connected"
    stealthMode  = "stealthMode"
    blocked      = "blocked"
    disconnected = "disconnected"


class SignalStrength(str, enum.Enum):
    excellent = "excellent"
    good      = "good"
    fair      = "fair"
    poor      = "poor"


# ── License ───────────────────────────────────────────────────
class License(Base):
    __tablename__ = "licenses"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True,
        default=lambda: str(uuid.uuid4()))

    code: Mapped[str] = mapped_column(String(14), unique=True, nullable=False, index=True)
    type: Mapped[LicenseType] = mapped_column(
        SAEnum(LicenseType), nullable=False, default=LicenseType.trial)
    status: Mapped[LicenseStatus] = mapped_column(
        SAEnum(LicenseStatus), nullable=False, default=LicenseStatus.inactive)

    owner_name: Mapped[str | None]  = mapped_column(String(200))
    owner_note: Mapped[str | None]  = mapped_column(Text)
    device_id:  Mapped[str | None]  = mapped_column(String(200))  # bound device

    created_at:  Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at:  Mapped[datetime | None]  = mapped_column(DateTime(timezone=True))
    revoked_at:  Mapped[datetime | None]  = mapped_column(DateTime(timezone=True))
    last_seen:   Mapped[datetime | None]  = mapped_column(DateTime(timezone=True))

    # Relationships
    devices:   Mapped[list["Device"]]   = relationship(back_populates="license")
    app_token: Mapped["AppToken | None"] = relationship(back_populates="license",
                                                        uselist=False)

    def is_valid(self) -> bool:
        if self.status != LicenseStatus.active:
            return False
        if self.type == LicenseType.lifetime:
            return True
        if self.expires_at and datetime.now(timezone.utc) > self.expires_at:
            return False
        return True

    @property
    def trial_hours_left(self) -> int:
        if self.type != LicenseType.trial or not self.expires_at:
            return -1
        delta = self.expires_at - datetime.now(timezone.utc)
        return max(0, int(delta.total_seconds() / 3600))


# ── App Token (JWT store) ─────────────────────────────────────
class AppToken(Base):
    __tablename__ = "app_tokens"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True,
        default=lambda: str(uuid.uuid4()))
    license_id: Mapped[str] = mapped_column(
        ForeignKey("licenses.id", ondelete="CASCADE"), unique=True)
    token_hash: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    license: Mapped["License"] = relationship(back_populates="app_token")


# ── Device ────────────────────────────────────────────────────
class Device(Base):
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True,
        default=lambda: str(uuid.uuid4()))

    license_id: Mapped[str] = mapped_column(
        ForeignKey("licenses.id", ondelete="CASCADE"), nullable=False)

    name:        Mapped[str]          = mapped_column(String(200), nullable=False)
    ip:          Mapped[str]          = mapped_column(String(45),  nullable=False)
    mac:         Mapped[str]          = mapped_column(String(17),  nullable=False, index=True)
    device_type: Mapped[str | None]   = mapped_column(String(50))
    status:      Mapped[DeviceStatus] = mapped_column(
        SAEnum(DeviceStatus), default=DeviceStatus.connected)
    signal:      Mapped[SignalStrength] = mapped_column(
        SAEnum(SignalStrength), default=SignalStrength.good)
    signal_dbm:   Mapped[int]     = mapped_column(Integer, default=-60)
    upload_speed: Mapped[float]   = mapped_column(Float, default=0.0)
    download_speed: Mapped[float] = mapped_column(Float, default=0.0)

    block_reason: Mapped[str | None]   = mapped_column(Text)
    blocked_at:   Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                  default=utcnow, onupdate=utcnow)

    license:   Mapped["License"]         = relationship(back_populates="devices")
    schedules: Mapped[list["Schedule"]]  = relationship(back_populates="device",
                                                         cascade="all, delete-orphan")


# ── Schedule ──────────────────────────────────────────────────
class Schedule(Base):
    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True,
        default=lambda: str(uuid.uuid4()))

    device_id:   Mapped[str] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    license_id:  Mapped[str] = mapped_column(String(36), nullable=False)

    start_time:  Mapped[str]  = mapped_column(String(5), nullable=False)   # "08:00"
    end_time:    Mapped[str]  = mapped_column(String(5), nullable=False)   # "23:00"
    auto_stealth: Mapped[bool] = mapped_column(Boolean, default=False)
    days_of_week: Mapped[str]  = mapped_column(String(20), default="1,2,3,4,5")
    is_active:   Mapped[bool]  = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    device: Mapped["Device"] = relationship(back_populates="schedules")


# ── Traffic Log ───────────────────────────────────────────────
class TrafficSnapshot(Base):
    __tablename__ = "traffic_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    license_id:    Mapped[str]   = mapped_column(String(36), nullable=False, index=True)
    upload_mbps:   Mapped[float] = mapped_column(Float, default=0.0)
    download_mbps: Mapped[float] = mapped_column(Float, default=0.0)
    recorded_at:   Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True)


# ── Admin User ────────────────────────────────────────────────
class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True,
        default=lambda: str(uuid.uuid4()))
    username:      Mapped[str]  = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str]  = mapped_column(String(256), nullable=False)
    created_at:    Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login:    Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
