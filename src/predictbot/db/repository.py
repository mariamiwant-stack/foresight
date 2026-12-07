"""Репозиторий: операции чтения и записи поверх ORM-моделей.

Все функции принимают открытую сессию SQLAlchemy и не управляют
транзакциями — это делает вызывающий слой (``session_scope``).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..domain import EventRecord, FeatureVector, Prediction
from .models import (
    AppUser,
    AuditLog,
    Equipment,
    Event,
    FeatureVectorRecord,
    Measurement,
    MlModel,
    PredictionRecord,
    Role,
    Setting,
    Tag,
    Threshold,
    UserRole,
)


# --------------------------------------------------------------------------- #
# Справочники
# --------------------------------------------------------------------------- #
def upsert_equipment(
    session: Session,
    code: str,
    name: str = "",
    robot_model: str = "",
    workshop: str = "",
) -> Equipment:
    """Возвращает оборудование по коду, создавая запись при необходимости."""

    equipment = session.scalar(select(Equipment).where(Equipment.code == code))
    if equipment is None:
        equipment = Equipment(code=code, name=name or code, robot_model=robot_model, workshop=workshop)
        session.add(equipment)
        session.flush()
    return equipment


def ensure_tag(
    session: Session,
    equipment_code: str,
    tag_code: str,
    kind: str = "vibration",
    axis: str = "",
    unit: str = "",
) -> Tag:
    """Создаёт датчик и тег, если их ещё нет."""

    tag = session.scalar(select(Tag).where(Tag.code == tag_code))
    if tag is not None:
        return tag

    equipment = upsert_equipment(session, equipment_code)
    from .models import Sensor

    sensor = Sensor(equipment_id=equipment.id, kind=kind, axis=axis, serial=f"{equipment_code}-{kind}")
    session.add(sensor)
    session.flush()

    tag = Tag(sensor_id=sensor.id, code=tag_code, unit=unit)
    session.add(tag)
    session.flush()
    return tag


# --------------------------------------------------------------------------- #
# Запись данных
# --------------------------------------------------------------------------- #
def save_batch(
    session: Session,
    equipment_code: str,
    readings: Iterable[tuple[str, datetime, float, int]],
) -> int:
    """Сохраняет пакет измерений, отбрасывая дубликаты по (tag, ts)."""

    saved = 0
    for tag_code, ts, value, quality in readings:
        tag = session.scalar(select(Tag).where(Tag.code == tag_code))
        if tag is None:
            continue
        exists = session.scalar(
            select(Measurement.id).where(Measurement.tag_id == tag.id, Measurement.ts == ts)
        )
        if exists:
            continue
        session.add(Measurement(tag_id=tag.id, ts=ts, value=float(value), quality=int(quality)))
        saved += 1
    return saved


def save_features(session: Session, equipment_id: int, fv: FeatureVector) -> FeatureVectorRecord:
    record = FeatureVectorRecord(
        equipment_id=equipment_id,
        ts=fv.ts,
        features=fv.values,
        quality=int(fv.quality),
        missing_ratio=fv.missing_ratio,
    )
    session.add(record)
    return record


def save_prediction(
    session: Session, equipment_id: int, prediction: Prediction
) -> PredictionRecord:
    record = PredictionRecord(
        equipment_id=equipment_id,
        ts=prediction.ts,
        state=int(prediction.state),
        probability=prediction.probability,
        rul_hours=prediction.rul_hours,
        model_version=prediction.model_version,
    )
    session.add(record)
    return record


def save_event(session: Session, equipment_id: int, event: EventRecord) -> Event:
    record = Event(
        equipment_id=equipment_id,
        ts=event.ts,
        kind=str(event.kind.value if hasattr(event.kind, "value") else event.kind),
        severity=str(event.severity.value if hasattr(event.severity, "value") else event.severity),
        message=event.message,
        payload=event.payload,
    )
    session.add(record)
    return record


def register_model(session: Session, version: str, metrics: dict, path: str) -> MlModel:
    model = session.scalar(select(MlModel).where(MlModel.version == version))
    if model is None:
        model = MlModel(version=version, metrics=metrics, path=path, active=True)
        session.add(model)
        session.flush()
        session.execute(delete(MlModel).where(MlModel.version != version))
    return model


# --------------------------------------------------------------------------- #
# Чтение
# --------------------------------------------------------------------------- #
def equipment_list(session: Session) -> list[dict]:
    """Перечень оборудования с последним прогнозом."""

    result = []
    for equipment in session.scalars(select(Equipment).order_by(Equipment.code)):
        last = session.scalar(
            select(PredictionRecord)
            .where(PredictionRecord.equipment_id == equipment.id)
            .order_by(PredictionRecord.ts.desc())
            .limit(1)
        )
        result.append(
            {
                "id": equipment.id,
                "code": equipment.code,
                "name": equipment.name,
                "robot_model": equipment.robot_model,
                "workshop": equipment.workshop,
                "state": int(last.state) if last else 0,
                "probability": round(last.probability, 3) if last else 0.0,
                "rul_hours": round(last.rul_hours, 1) if last and last.rul_hours is not None else None,
                "updated_at": last.ts.isoformat() if last else None,
            }
        )
    return result


def equipment_state(session: Session, code: str) -> dict | None:
    """Текущее состояние оборудования и последние признаки."""

    equipment = session.scalar(select(Equipment).where(Equipment.code == code))
    if equipment is None:
        return None
    last_prediction = session.scalar(
        select(PredictionRecord)
        .where(PredictionRecord.equipment_id == equipment.id)
        .order_by(PredictionRecord.ts.desc())
        .limit(1)
    )
    last_features = session.scalar(
        select(FeatureVectorRecord)
        .where(FeatureVectorRecord.equipment_id == equipment.id)
        .order_by(FeatureVectorRecord.ts.desc())
        .limit(1)
    )
    return {
        "code": equipment.code,
        "name": equipment.name,
        "robot_model": equipment.robot_model,
        "state": int(last_prediction.state) if last_prediction else 0,
        "probability": round(last_prediction.probability, 3) if last_prediction else 0.0,
        "rul_hours": round(last_prediction.rul_hours, 1)
        if last_prediction and last_prediction.rul_hours is not None
        else None,
        "model_version": last_prediction.model_version if last_prediction else None,
        "ts": last_prediction.ts.isoformat() if last_prediction else None,
        "features": last_features.features if last_features else {},
    }


def measurements_series(
    session: Session,
    tag_code: str,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 500,
) -> list[dict]:
    """Временной ряд измерений по тегу."""

    tag = session.scalar(select(Tag).where(Tag.code == tag_code))
    if tag is None:
        return []
    stmt = select(Measurement).where(Measurement.tag_id == tag.id)
    if start:
        stmt = stmt.where(Measurement.ts >= start)
    if end:
        stmt = stmt.where(Measurement.ts <= end)
    stmt = stmt.order_by(Measurement.ts.desc()).limit(limit)
    rows = list(session.scalars(stmt))
    return [
        {"ts": row.ts.isoformat(), "value": row.value, "quality": row.quality}
        for row in reversed(rows)
    ]


def events_since(
    session: Session,
    since: datetime | None = None,
    equipment_code: str | None = None,
    limit: int = 100,
) -> list[dict]:
    """Журнал событий за период."""

    stmt = select(Event, Equipment.code).join(Equipment, Event.equipment_id == Equipment.id)
    if since:
        stmt = stmt.where(Event.ts >= since)
    if equipment_code:
        stmt = stmt.where(Equipment.code == equipment_code)
    stmt = stmt.order_by(Event.ts.desc()).limit(limit)
    return [
        {
            "id": event.id,
            "equipment": code,
            "ts": event.ts.isoformat(),
            "kind": event.kind,
            "severity": event.severity,
            "message": event.message,
            "payload": event.payload,
        }
        for event, code in session.execute(stmt).all()
    ]


def feature_history(session: Session, equipment_code: str, limit: int = 120) -> list[dict]:
    """История признаков для трендов на дашборде."""

    equipment = session.scalar(select(Equipment).where(Equipment.code == equipment_code))
    if equipment is None:
        return []
    rows = session.scalars(
        select(FeatureVectorRecord)
        .where(FeatureVectorRecord.equipment_id == equipment.id)
        .order_by(FeatureVectorRecord.ts.desc())
        .limit(limit)
    )
    return [
        {"ts": row.ts.isoformat(), "features": row.features, "quality": row.quality}
        for row in reversed(list(rows))
    ]


def delete_older_than(session: Session, months: int = 36) -> int:
    """Удаляет измерения старше срока хранения."""

    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=30 * months)
    result = session.execute(delete(Measurement).where(Measurement.ts < cutoff))
    return int(result.rowcount or 0)


__all__ = [
    "upsert_equipment",
    "ensure_tag",
    "save_batch",
    "save_features",
    "save_prediction",
    "save_event",
    "register_model",
    "equipment_list",
    "equipment_state",
    "measurements_series",
    "events_since",
    "feature_history",
    "delete_older_than",
    "Equipment",
    "Tag",
    "Role",
    "AppUser",
    "UserRole",
    "Threshold",
    "Setting",
    "AuditLog",
]
