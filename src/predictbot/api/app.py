"""Сборка FastAPI-приложения PredictBot."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import repository as repo
from ..db.base import init_db, session_scope
from ..db.models import Role
from ..logging_setup import setup_logging
from ..services.pipeline import get_engine
from .deps import db_session
from .routers import equipment, events, ingest, measurements, models, reports, stream
from .schemas import HealthResponse, TokenRequest, TokenResponse
from .security import create_token, expires_at

log = logging.getLogger(__name__)
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def _seed_reference() -> None:
    """Создаёт базовые роли и настройки, если их ещё нет."""

    with session_scope() as session:
        existing = {code for (code,) in session.execute(select(Role.code)).all()}
        for code, name in (("operator", "Оператор"), ("technologist", "Технолог"), ("admin", "Администратор")):
            if code not in existing:
                session.add(Role(code=code, name=name))


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings.log_level)
    init_db()
    _seed_reference()
    engine = get_engine()
    app.state.engine = engine
    log.info("PredictBot запущен: модель %s", engine.model.version if engine.model else "эвристика")
    yield
    log.info("PredictBot остановлен")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Фабрика приложения (удобна для тестов)."""

    cfg = settings or get_settings()
    app = FastAPI(
        title="PredictBot API",
        version="1.0.0",
        description="Предиктивное обслуживание промышленных роботов: телеметрия, признаки, прогноз, события.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = "/api/v1"
    app.include_router(equipment.router, prefix=prefix)
    app.include_router(ingest.router, prefix=prefix)
    app.include_router(measurements.router, prefix=prefix)
    app.include_router(events.router, prefix=prefix)
    app.include_router(reports.router, prefix=prefix)
    app.include_router(models.router, prefix=prefix)
    app.include_router(stream.router, prefix=prefix)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        engine = get_engine()
        return HealthResponse(
            status="ok",
            engine="running",
            model=engine.model.version if engine.model else None,
            equipment=len(engine.all_states()),
        )

    @app.post("/api/v1/auth/token", response_model=TokenResponse, tags=["auth"])
    def issue_token(payload: TokenRequest) -> TokenResponse:
        token = create_token(payload.username, payload.role)
        return TokenResponse(access_token=token, expires_at=expires_at())

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    if (WEB_DIR / "app.js").exists():
        from fastapi.staticfiles import StaticFiles

        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.exception_handler(ValueError)
    async def value_error_handler(request, exc: ValueError):  # pragma: no cover - общий перехват
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    return app


app = create_app()
