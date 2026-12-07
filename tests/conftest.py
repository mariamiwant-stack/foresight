"""Общие фикстуры тестов.

База данных подменяется временным файлом SQLite до импорта пакета,
поэтому тесты не затрагивают рабочие данные.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TMP_DIR = Path(tempfile.mkdtemp(prefix="predictbot-tests-"))
os.environ["PREDICTBOT_DB_URL"] = f"sqlite:///{(TMP_DIR / 'core.db').as_posix()}"
os.environ["PREDICTBOT_LOG_LEVEL"] = "WARNING"
os.environ["PREDICTBOT_MODEL_PATH"] = str(TMP_DIR / "model.json")

from predictbot.config import Settings, reset_settings  # noqa: E402
from predictbot.db import base  # noqa: E402
from predictbot.services.pipeline import reset_engine  # noqa: E402


def _fresh_settings(db_file: Path) -> Settings:
    settings = Settings.load()
    return Settings(
        app_name=settings.app_name,
        debug=False,
        log_level="WARNING",
        sampling=settings.sampling,
        thresholds=settings.thresholds,
        model=type(settings.model)(path=str(TMP_DIR / "model.json"), trained_at="", version="test"),
        storage=type(settings.storage)(url=f"sqlite:///{db_file.as_posix()}", echo=False, retention_months=36),
        api=settings.api,
        integrations=settings.integrations,
    )


@pytest.fixture()
def db(tmp_path):
    """Изолированная схема БД на каждый тест."""

    settings = _fresh_settings(tmp_path / "test.db")
    reset_settings(settings)
    base.reset_engine(settings.storage.url)
    base.init_db()
    reset_engine(None)
    yield settings
    reset_engine(None)


@pytest.fixture()
def api_client(db):
    """Тестовый клиент FastAPI с изолированной базой."""

    from fastapi.testclient import TestClient

    from predictbot.api.app import create_app

    app = create_app(db)
    with TestClient(app) as client:
        yield client
