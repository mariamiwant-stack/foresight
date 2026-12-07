"""Приём и нормализация телеметрии.

Слой отвечает за три вещи: приведение значений к системе СИ, контроль
качества и защиту от дубликатов. Дубликаты отсекаются по паре
«тег — метка времени» на уровне базы данных.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from ..db import repository as repo
from ..domain import Quality, SampleBatch
from sqlalchemy.orm import Session

# Коэффициенты пересчёта в систему СИ для поддерживаемых единиц.
UNIT_SCALE = {
    "g": 9.80665,      # ускорение свободного падения -> м/с²
    "m/s2": 1.0,
    "A": 1.0,
    "mA": 0.001,
    "degC": 1.0,
}


@dataclass
class IngestResult:
    """Итог приёма пакета."""

    accepted: int
    rejected: int
    message_id: str


class IngestionService:
    """Нормализует пакеты и сохраняет измерения."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def accept(self, batch: SampleBatch) -> IngestResult:
        """Проверяет пакет и пишет измерения в базу."""

        if batch.quality is Quality.BAD:
            return IngestResult(accepted=0, rejected=len(batch.values), message_id=batch.message_id)

        ts = self._normalize_ts(batch.ts)
        readings: list[tuple[str, datetime, float, int]] = []
        rejected = 0

        for channel, value in batch.values.items():
            if value is None:
                rejected += 1
                continue
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                rejected += 1
                continue
            if numeric != numeric:  # NaN
                rejected += 1
                continue

            tag_code = f"{batch.equipment_code}.{channel}"
            repo.ensure_tag(self.session, batch.equipment_code, tag_code, self._kind(channel))
            readings.append((tag_code, ts, numeric, int(batch.quality)))

        saved = repo.save_batch(self.session, batch.equipment_code, readings)
        return IngestResult(accepted=saved, rejected=rejected, message_id=batch.message_id)

    @staticmethod
    def _normalize_ts(ts: datetime) -> datetime:
        if ts.tzinfo is None:
            return ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)

    @staticmethod
    def _kind(channel: str) -> str:
        if channel.startswith("vib"):
            return "vibration"
        if channel.startswith("temp"):
            return "temperature"
        if channel.startswith("current"):
            return "current"
        return "other"
