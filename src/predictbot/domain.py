"""Доменные модели предметной области.

Содержат перечисления состояний и лёгкие датаклассы, которыми обмениваются
слои приложения: приём данных, расчёт признаков, прогнозирование, API.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum

FEATURE_NAMES: tuple[str, ...] = (
    "rms_x", "rms_y", "rms_z",
    "crest_x", "crest_y", "crest_z",
    "kurtosis_x", "kurtosis_y", "kurtosis_z",
    "skew_x", "skew_y", "skew_z",
    "dominant_freq", "band_energy",
    "rms_current", "mean_current",
    "temp_motor_mean", "temp_gear_mean", "temp_rise_rate",
)
assert len(FEATURE_NAMES) == 19


def utcnow() -> datetime:
    """Текущее время в UTC с явной зоной."""

    return datetime.now(tz=timezone.utc)


class MachineState(IntEnum):
    """Класс технического состояния узла."""

    NORMAL = 0
    PREFAILURE = 1

    @property
    def label(self) -> str:
        return "Норма" if self is MachineState.NORMAL else "Предотказ"


class Severity(str, Enum):
    """Уровень важности события."""

    INFO = "info"
    WARNING = "warning"
    PREFAILURE = "prefailure"
    CRITICAL = "critical"


class Quality(IntEnum):
    """Признак качества измерения (аналог OPC UA StatusCode)."""

    GOOD = 2
    UNCERTAIN = 1
    BAD = 0


class EventKind(str, Enum):
    """Типы событий журнала."""

    STATE_CHANGE = "state_change"
    THRESHOLD = "threshold"
    CHANNEL_DEGRADED = "channel_degraded"
    MODEL_UPDATED = "model_updated"


@dataclass(slots=True)
class Measurement:
    """Одиночный отсчёт телеметрии."""

    tag: str
    value: float
    ts: datetime = field(default_factory=utcnow)
    quality: Quality = Quality.GOOD


@dataclass(slots=True)
class SampleBatch:
    """Пакет отсчётов, поступивший от источника (шлюза)."""

    equipment_code: str
    ts: datetime
    values: dict[str, float]
    quality: Quality = Quality.GOOD
    message_id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(slots=True)
class FeatureVector:
    """Вектор диагностических признаков (19 значений)."""

    equipment_code: str
    ts: datetime
    values: dict[str, float]
    quality: Quality = Quality.GOOD
    missing_ratio: float = 0.0

    def as_list(self) -> list[float]:
        """Значения признаков в фиксированном порядке FEATURE_NAMES."""

        return [float(self.values.get(name, 0.0)) for name in FEATURE_NAMES]


@dataclass(slots=True)
class Prediction:
    """Результат классификации и оценки ресурса."""

    equipment_code: str
    ts: datetime
    state: MachineState
    probability: float
    rul_hours: float | None
    model_version: str

    @property
    def is_prefailure(self) -> bool:
        return self.state is MachineState.PREFAILURE


@dataclass(slots=True)
class EventRecord:
    """Событие журнала."""

    equipment_code: str
    ts: datetime
    kind: EventKind
    severity: Severity
    message: str
    payload: dict[str, float] = field(default_factory=dict)
