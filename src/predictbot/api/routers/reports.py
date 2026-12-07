"""Отчёты и проект регламента обслуживания."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...services.reports import build_daily_report, maintenance_plan
from ..deps import db_session
from ..schemas import ReportRequest, ReportResponse

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("", response_model=ReportResponse, summary="Сформировать отчёт")
def create_report(payload: ReportRequest, session: Session = Depends(db_session)) -> ReportResponse:
    result = build_daily_report(
        session,
        equipment_code=payload.equipment,
        hours=payload.hours,
        fmt=payload.fmt,
    )
    if not result.path.exists():
        raise HTTPException(status_code=500, detail="не удалось сформировать отчёт")
    return ReportResponse(path=str(result.path), rows=result.rows)


@router.get("/plan", summary="Проект регламента обслуживания")
def get_plan(horizon_hours: float = 72.0, session: Session = Depends(db_session)) -> list[dict]:
    return maintenance_plan(session, horizon_hours=horizon_hours)
