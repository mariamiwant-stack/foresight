"""Загрузка и валидация конфигурации системы.

Настройки берутся из YAML-файла (по умолчанию ``config/config.yaml``) и могут
переопределяться переменными окружения с префиксом ``PREDICTBOT_``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "config.yaml"


@dataclass(frozen=True)
class SamplingConfig:
    """Параметры дискретизации и оконной обработки."""

    rate_hz: int = 100
    window_seconds: float = 1.0
    step_seconds: float = 0.5
    max_missing_ratio: float = 0.2

    @property
    def window_size(self) -> int:
        return int(round(self.rate_hz * self.window_seconds))

    @property
    def step_size(self) -> int:
        return int(round(self.rate_hz * self.step_seconds))


@dataclass(frozen=True)
class ThresholdsConfig:
    """Пороги вероятности предотказного состояния."""

    warning: float = 0.65
    prefailure: float = 0.85
    debounce_windows: int = 3


@dataclass(frozen=True)
class ModelConfig:
    path: str = "models/robot_rf.json"
    trained_at: str = ""
    version: str = "dev"


@dataclass(frozen=True)
class StorageConfig:
    url: str = "sqlite:///./data/predictbot.db"
    echo: bool = False
    retention_months: int = 36


@dataclass(frozen=True)
class ApiConfig:
    host: str = "0.0.0.0"
    port: int = 8000
    api_key: str = "change-me"
    jwt_secret: str = "change-me-too"
    token_ttl_minutes: int = 15
    rate_limit_per_second: int = 60


@dataclass(frozen=True)
class IntegrationsConfig:
    mqtt_url: str = "mqtt://localhost:1883"
    mqtt_topic_prefix: str = "plant"
    opcua_endpoint: str = "opc.tcp://localhost:4840"
    opcua_policy: str = "Basic256Sha256"
    modbus_host: str = "127.0.0.1"
    modbus_port: int = 502


@dataclass(frozen=True)
class Settings:
    """Корневой объект настроек приложения."""

    app_name: str = "PredictBot"
    debug: bool = False
    log_level: str = "INFO"
    sampling: SamplingConfig = field(default_factory=SamplingConfig)
    thresholds: ThresholdsConfig = field(default_factory=ThresholdsConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    api: ApiConfig = field(default_factory=ApiConfig)
    integrations: IntegrationsConfig = field(default_factory=IntegrationsConfig)

    # ------------------------------------------------------------------ #
    @classmethod
    def load(cls, path: str | Path | None = None) -> "Settings":
        """Читает YAML-конфигурацию и накладывает переменные окружения."""

        cfg_path = Path(path) if path else DEFAULT_CONFIG
        raw: dict[str, Any] = {}
        if cfg_path.exists():
            with cfg_path.open("r", encoding="utf-8") as fh:
                raw = yaml.safe_load(fh) or {}

        sampling = SamplingConfig(**(raw.get("sampling") or {}))
        thresholds = ThresholdsConfig(**(raw.get("thresholds") or {}))
        model = ModelConfig(**(raw.get("model") or {}))
        storage = StorageConfig(**(raw.get("storage") or {}))
        api = ApiConfig(**(raw.get("api") or {}))
        integrations = IntegrationsConfig(**(raw.get("integrations") or {}))

        env = os.environ
        if env.get("PREDICTBOT_DB_URL"):
            storage = StorageConfig(
                url=env["PREDICTBOT_DB_URL"],
                echo=storage.echo,
                retention_months=storage.retention_months,
            )
        if env.get("PREDICTBOT_HOST"):
            api = ApiConfig(
                host=env["PREDICTBOT_HOST"],
                port=int(env.get("PREDICTBOT_PORT", api.port)),
                api_key=env.get("PREDICTBOT_API_KEY", api.api_key),
                jwt_secret=env.get("PREDICTBOT_JWT_SECRET", api.jwt_secret),
                token_ttl_minutes=api.token_ttl_minutes,
                rate_limit_per_second=api.rate_limit_per_second,
            )
        if env.get("PREDICTBOT_MODEL_PATH"):
            model = ModelConfig(
                path=env["PREDICTBOT_MODEL_PATH"],
                trained_at=model.trained_at,
                version=model.version,
            )

        return cls(
            app_name=raw.get("app_name", cls.app_name),
            debug=bool(raw.get("debug", False)),
            log_level=env.get("PREDICTBOT_LOG_LEVEL", raw.get("log_level", "INFO")),
            sampling=sampling,
            thresholds=thresholds,
            model=model,
            storage=storage,
            api=api,
            integrations=integrations,
        )

    def model_path(self) -> Path:
        """Абсолютный путь к файлу модели."""

        p = Path(self.model.path)
        return p if p.is_absolute() else PROJECT_ROOT / p


_settings: Settings | None = None


def get_settings() -> Settings:
    """Возвращает закэшированный объект настроек."""

    global _settings
    if _settings is None:
        _settings = Settings.load()
    return _settings


def reset_settings(settings: Settings | None = None) -> None:
    """Сбрасывает кэш настроек (используется в тестах)."""

    global _settings
    _settings = settings
