"""Версии моделей и переобучение."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import repository as repo
from ...db.models import MlModel
from ...ml import load_bundle, save_bundle, train_model
from ...services.pipeline import MonitoringEngine, get_engine
from ..deps import db_session
from ..schemas import ModelInfo

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelInfo, summary="Текущая модель и метрики")
def current_model() -> ModelInfo:
    engine = get_engine()
    if engine.model is None:
        raise HTTPException(status_code=404, detail="модель не обучена, работает эвристика")
    model = engine.model
    return ModelInfo(
        version=model.version,
        trained_at=model.trained_at,
        metrics=model.metrics,
        features=list(model.feature_names),
    )


@router.post("/train", response_model=ModelInfo, summary="Обучить новую версию")
def train(
    per_state: int = 200,
    n_estimators: int = 60,
    session: Session = Depends(db_session),
) -> ModelInfo:
    bundle, metrics = train_model(per_state=per_state, n_estimators=n_estimators)
    path = save_bundle(bundle, get_engine().settings.model_path())
    repo.register_model(session, bundle.version, metrics.as_dict(), str(path))
    engine: MonitoringEngine = get_engine()
    engine.model = load_bundle(path)
    return ModelInfo(
        version=bundle.version,
        trained_at=bundle.trained_at,
        metrics=bundle.metrics,
        features=list(bundle.feature_names),
    )


@router.get("/history", summary="История версий")
def history(session: Session = Depends(db_session)) -> list[dict]:
    rows = session.scalars(select(MlModel).order_by(MlModel.trained_at.desc())).all()
    return [
        {"version": row.version, "trained_at": row.trained_at.isoformat(), "metrics": row.metrics}
        for row in rows
    ]
