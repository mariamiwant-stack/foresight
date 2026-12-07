"""Настройка журналирования приложения."""

from __future__ import annotations

import logging
import sys
from logging.config import dictConfig

CONFIG: dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": "DEBUG",
            "formatter": "standard",
            "stream": sys.stdout,
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}


def setup_logging(level: str = "INFO") -> None:
    """Применяет базовую конфигурацию логов к корневому регистратору."""

    CONFIG["root"]["level"] = level.upper()
    dictConfig(CONFIG)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
