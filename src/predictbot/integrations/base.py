"""Базовые абстракции источников телеметрии.

Единая модель тега: любой источник приводит значения к словарю
``{канал: значение}`` и отдаёт ``SampleBatch``. Благодаря этому конвейер
не зависит от протокола (OPC UA, MQTT, Modbus, файл).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator, Iterable, Protocol

from ..domain import Quality, SampleBatch


@dataclass
class TagMapping:
    """Описание тега: адрес в протоколе и правила пересчёта."""

    channel: str
    address: str
    unit: str = ""
    scale: float = 1.0
    offset: float = 0.0
    deadband: float = 0.0
    poll_ms: int = 100

    def convert(self, raw: float) -> float:
        return raw * self.scale + self.offset


@dataclass
class SourceStats:
    """Счётчики работы источника."""

    received: int = 0
    errors: int = 0
    reconnects: int = 0
    last_error: str = ""
    last_at: datetime | None = None
    extra: dict = field(default_factory=dict)


class Source(Protocol):
    """Протокол источника данных."""

    name: str

    def stream(self) -> AsyncIterator[SampleBatch]:
        """Асинхронный поток пакетов."""
        ...


class BaseSource:
    """Общая часть источников: статистика и нормализация времени."""

    name = "base"

    def __init__(self, equipment_code: str, mappings: Iterable[TagMapping]) -> None:
        self.equipment_code = equipment_code
        self.mappings = {m.channel: m for m in mappings}
        self.stats = SourceStats()

    @staticmethod
    def _ts(value: datetime | None = None) -> datetime:
        value = value or datetime.now(tz=timezone.utc)
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    def build_batch(self, values: dict[str, float], ts: datetime | None = None, quality: Quality = Quality.GOOD) -> SampleBatch:
        """Собирает пакет с применением шкал из конфигурации."""

        converted = {}
        for channel, raw in values.items():
            mapping = self.mappings.get(channel)
            converted[channel] = mapping.convert(raw) if mapping else raw
        self.stats.received += 1
        self.stats.last_at = self._ts(ts)
        return SampleBatch(
            equipment_code=self.equipment_code,
            ts=self._ts(ts),
            values=converted,
            quality=quality,
        )


def load_mappings(path: str) -> list[TagMapping]:
    """Читает сопоставление тегов из YAML."""

    import yaml

    with open(path, "r", encoding="utf-8") as fh:
        payload = yaml.safe_load(fh) or {}
    return [
        TagMapping(
            channel=item["channel"],
            address=str(item["address"]),
            unit=item.get("unit", ""),
            scale=float(item.get("scale", 1.0)),
            offset=float(item.get("offset", 0.0)),
            deadband=float(item.get("deadband", 0.0)),
            poll_ms=int(item.get("poll_ms", 100)),
        )
        for item in payload.get("tags", [])
    ]
