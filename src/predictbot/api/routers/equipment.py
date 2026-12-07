"""Оборудование: перечень, состояние, история признаков."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...db import repository as repo
from ..deps import db_session
from ..schemas import EquipmentItem, EquipmentState

router = APIRouter(prefix="/equipment", tags=["equipment"])


@router.get("", response_model=list[EquipmentItem], summary="Перечень оборудования")
def list_equipment(session: Session = Depends(db_session)) -> list[EquipmentItem]:
    return [EquipmentItem(**row) for row in repo.equipment_list(session)]


@router.get("/{code}", response_model=EquipmentState, summary="Состояние оборудования")
def get_state(code: str, session: Session = Depends(db_session)) -> EquipmentState:
    row = repo.equipment_state(session, code)
    if row is None:
        raise HTTPException(status_code=404, detail=f"оборудование {code!r} не найдено")
    return EquipmentState(**row)


@router.get("/{code}/features", summary="История диагностических признаков")
def get_features(
    code: str,
    limit: int = Query(default=120, ge=1, le=1000),
    session: Session = Depends(db_session),
) -> list[dict]:
    return repo.feature_history(session, code, limit=limit)
