"""Зависимости FastAPI: сессия БД и экземпляр конвейера."""

from __future__ import annotations

from typing import Iterator

from sqlalchemy.orm import Session

from ..db import base
from ..services.pipeline import MonitoringEngine, get_engine


def db_session() -> Iterator[Session]:
    """Сессия на время запроса.

    ``SessionLocal`` читается из модуля ``db.base`` динамически, чтобы тесты
    могли подменить подключение через ``reset_engine``.
    """

    session = base.SessionLocal()
    try:
        yield session
    finally:
        session.close()


def engine_dep() -> MonitoringEngine:
    """Текущий экземпляр конвейера."""

    return get_engine()
