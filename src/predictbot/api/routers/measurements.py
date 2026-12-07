"""Исторические измерения по тегам."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...db import repository as repo
from ..deps import db_session
from ..schemas import MeasurementItem

router = APIRouter(prefix="/measurements", tags=["measurements"])


@router.get("", response_model=list[MeasurementItem], summary="Временной ряд измерений")
def get_series(
    tag: str = Query(description="Код тега, например robot-01.vib_z"),
    start: datetime | None = Query(default=None, description="Начало интервала (ISO 8601)"),
    end: datetime | None = Query(default=None, description="Конец интервала (ISO 8601)"),
    limit: int = Query(default=500, ge=1, le=5000),
    session: Session = Depends(db_session),
) -> list[MeasurementItem]:
    rows = repo.measurements_series(session, tag, start=start, end=end, limit=limit)
    return [MeasurementItem(**row) for row in rows]
