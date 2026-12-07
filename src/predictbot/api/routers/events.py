"""Журнал событий."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...db import repository as repo
from ..deps import db_session
from ..schemas import EventItem

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[EventItem], summary="Журнал событий")
def list_events(
    since: datetime | None = Query(default=None, description="С какого момента (ISO 8601)"),
    equipment: str | None = Query(default=None, description="Код оборудования"),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(db_session),
) -> list[EventItem]:
    rows = repo.events_since(session, since=since, equipment_code=equipment, limit=limit)
    return [EventItem(**row) for row in rows]
