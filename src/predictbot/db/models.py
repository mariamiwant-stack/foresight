"""ORM-модели базы данных PredictBot (14 таблиц)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


def utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


class Equipment(Base):
    """Оборудование (робот или иной агрегат)."""

    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    robot_model: Mapped[str] = mapped_column(String(128), default="")
    workshop: Mapped[str] = mapped_column(String(128), default="")
    commissioned: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sensors: Mapped[list["Sensor"]] = relationship(back_populates="equipment", cascade="all, delete-orphan")


class Sensor(Base):
    """Датчик, установленный на оборудовании."""

    __tablename__ = "sensor"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # vibration | temperature | current
    axis: Mapped[str] = mapped_column(String(8), default="")
    serial: Mapped[str] = mapped_column(String(64), default="")
    equipment: Mapped[Equipment] = relationship(back_populates="sensors")
    tags: Mapped[list["Tag"]] = relationship(back_populates="sensor", cascade="all, delete-orphan")


class Tag(Base):
    """Тег телеметрии (единая модель данных)."""

    __tablename__ = "tag"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    unit: Mapped[str] = mapped_column(String(16), default="")
    scale: Mapped[float] = mapped_column(Float, default=1.0)
    offset: Mapped[float] = mapped_column(Float, default=0.0)
    deadband: Mapped[float] = mapped_column(Float, default=0.0)
    poll_ms: Mapped[int] = mapped_column(Integer, default=100)
    sensor: Mapped[Sensor] = relationship(back_populates="tags")


class Measurement(Base):
    """Измерение тега (в PostgreSQL — секционированная таблица)."""

    __tablename__ = "measurement"
    __table_args__ = (
        UniqueConstraint("tag_id", "ts", name="uq_measurement_tag_ts"),
        Index("ix_measurement_tag_ts", "tag_id", "ts"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    value: Mapped[float] = mapped_column(Float)
    quality: Mapped[int] = mapped_column(Integer, default=2)


class FeatureVectorRecord(Base):
    """Вектор из 19 диагностических признаков."""

    __tablename__ = "feature_vector"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    features: Mapped[dict] = mapped_column(JSON)
    quality: Mapped[int] = mapped_column(Integer, default=2)
    missing_ratio: Mapped[float] = mapped_column(Float, default=0.0)


class PredictionRecord(Base):
    """Результат классификации и оценки ресурса."""

    __tablename__ = "prediction"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    state: Mapped[int] = mapped_column(Integer)
    probability: Mapped[float] = mapped_column(Float)
    rul_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_version: Mapped[str] = mapped_column(String(32), default="dev")


class Event(Base):
    """Событие журнала: предупреждение, предотказ, деградация канала."""

    __tablename__ = "event"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class MlModel(Base):
    """Версия модели машинного обучения."""

    __tablename__ = "ml_model"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    path: Mapped[str] = mapped_column(String(255), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Role(Base):
    """Роль пользователя (оператор, технолог, администратор)."""

    __tablename__ = "role"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))


class AppUser(Base):
    """Учётная запись."""

    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    role_id: Mapped[int | None] = mapped_column(ForeignKey("role.id"), nullable=True)


class UserRole(Base):
    """Связь пользователь — роль (для многоролевой модели)."""

    __tablename__ = "user_role"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"))
    role_id: Mapped[int] = mapped_column(ForeignKey("role.id", ondelete="CASCADE"))


class Threshold(Base):
    """Пороги срабатывания по конкретному показателю."""

    __tablename__ = "threshold"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id"), nullable=True)
    metric: Mapped[str] = mapped_column(String(64))
    warning: Mapped[float] = mapped_column(Float, default=0.65)
    prefailure: Mapped[float] = mapped_column(Float, default=0.85)


class AuditLog(Base):
    """Журнал действий пользователей и изменений конфигурации."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    action: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class Setting(Base):
    """Параметры системы в формате ключ — значение."""

    __tablename__ = "setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


__all__ = [
    "Equipment",
    "Sensor",
    "Tag",
    "Measurement",
    "FeatureVectorRecord",
    "PredictionRecord",
    "Event",
    "MlModel",
    "Role",
    "AppUser",
    "UserRole",
    "Threshold",
    "AuditLog",
    "Setting",
]
