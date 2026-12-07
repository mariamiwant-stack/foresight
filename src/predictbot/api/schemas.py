"""Pydantic-схемы запросов и ответов API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class TokenRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    role: Literal["operator", "technologist", "admin"] = "operator"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class IngestRequest(BaseModel):
    """Пакет измерений от шлюза."""

    equipment: str = Field(min_length=1, max_length=64, examples=["robot-01"])
    ts: datetime | None = None
    values: dict[str, float] = Field(
        examples=[{"vib_x": 0.21, "vib_y": 0.19, "vib_z": 0.24, "current": 4.1, "temp_motor": 55.2, "temp_gear": 48.4}]
    )
    quality: int = Field(default=2, ge=0, le=2)
    message_id: str | None = None


class IngestResponse(BaseModel):
    accepted: int
    window_ready: bool
    processed: dict[str, Any] | None = None


class EquipmentItem(BaseModel):
    id: int
    code: str
    name: str
    robot_model: str
    workshop: str
    state: int
    probability: float
    rul_hours: float | None
    updated_at: str | None


class EquipmentState(BaseModel):
    code: str
    name: str
    robot_model: str
    state: int
    probability: float
    rul_hours: float | None
    model_version: str | None
    ts: str | None
    features: dict[str, float]


class MeasurementItem(BaseModel):
    ts: str
    value: float
    quality: int


class EventItem(BaseModel):
    id: int
    equipment: str
    ts: str
    kind: str
    severity: str
    message: str
    payload: dict[str, Any]


class ReportRequest(BaseModel):
    equipment: str | None = None
    hours: int = Field(default=24, ge=1, le=24 * 365)
    fmt: Literal["html", "csv"] = "html"


class ReportResponse(BaseModel):
    path: str
    rows: int


class ModelInfo(BaseModel):
    version: str
    trained_at: str
    metrics: dict[str, float]
    features: list[str]


class HealthResponse(BaseModel):
    status: str
    engine: str
    model: str | None
    equipment: int
