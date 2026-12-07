"""Подключение к базе данных и управление сессиями."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ..config import get_settings


class Base(DeclarativeBase):
    """Базовый класс декларативных моделей."""


def _prepare_sqlite(url: str) -> str:
    """Создаёт каталог для файла SQLite, если он задан относительным путём."""

    if not url.startswith("sqlite"):
        return url
    tail = url.split("///", 1)[-1]
    if tail and tail != ":memory:":
        Path(tail).parent.mkdir(parents=True, exist_ok=True)
    return url


settings = get_settings()
engine = create_engine(
    _prepare_sqlite(settings.storage.url),
    echo=settings.storage.echo,
    future=True,
    connect_args={"check_same_thread": False} if settings.storage.url.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False, class_=Session)


def init_db() -> None:
    """Создаёт схему (для SQLite и тестовых баз)."""

    from . import models  # noqa: F401  — регистрация моделей в метаданных

    Base.metadata.create_all(engine)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Транзакционная сессия для сервисного слоя."""

    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def reset_engine(url: str | None = None) -> None:
    """Пересоздаёт подключение (используется в тестах)."""

    global engine, SessionLocal
    target = _prepare_sqlite(url or settings.storage.url)
    engine = create_engine(
        target,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False} if target.startswith("sqlite") else {},
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False, class_=Session)
