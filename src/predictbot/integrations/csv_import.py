"""Импорт ретроспективных данных из CSV.

Формат: первая строка — заголовки, первый столбец — метка времени в ISO 8601,
остальные столбцы — каналы (``vib_x``, ``vib_y``, ``vib_z``, ``current``,
``temp_motor``, ``temp_gear``). Разделитель определяется автоматически.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

from ..domain import Quality, SampleBatch


@dataclass
class ImportResult:
    """Итог импорта файла."""

    accepted: int
    rejected: int
    errors: list[str]

    @property
    def total(self) -> int:
        return self.accepted + self.rejected


class CsvImporter:
    """Построчный импорт телеметрии с контролем структуры."""

    TIME_COLUMNS = ("ts", "time", "timestamp", "время")

    def __init__(self, equipment_code: str) -> None:
        self.equipment_code = equipment_code

    def read(self, path: str | Path) -> Iterator[SampleBatch]:
        """Генерирует пакеты; ошибки строк пропускаются и считаются."""

        file_path = Path(path)
        with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
            sample = fh.read(2048)
            fh.seek(0)
            dialect = self._sniff(sample)
            reader = csv.DictReader(fh, dialect=dialect)
            if reader.fieldnames is None:
                raise ValueError("файл не содержит заголовка")

            time_column = next(
                (c for c in reader.fieldnames if c.strip().lower() in self.TIME_COLUMNS),
                reader.fieldnames[0],
            )

            for row in reader:
                raw_ts = (row.get(time_column) or "").strip()
                if not raw_ts:
                    continue
                try:
                    ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                except ValueError:
                    continue

                values: dict[str, float] = {}
                for name, value in row.items():
                    if name == time_column or value in (None, ""):
                        continue
                    try:
                        values[name.strip()] = float(str(value).replace(",", "."))
                    except ValueError:
                        continue

                if values:
                    yield SampleBatch(
                        equipment_code=self.equipment_code,
                        ts=ts,
                        values=values,
                        quality=Quality.GOOD,
                    )

    def import_file(self, path: str | Path, sink) -> ImportResult:
        """Передаёт пакеты в ``sink`` (функцию приёма)."""

        accepted = 0
        rejected = 0
        errors: list[str] = []
        for batch in self.read(path):
            try:
                sink(batch)
                accepted += 1
            except Exception as exc:  # pragma: no cover - защита от сбоев приёмника
                rejected += 1
                if len(errors) < 10:
                    errors.append(str(exc))
        return ImportResult(accepted=accepted, rejected=rejected, errors=errors)

    @staticmethod
    def _sniff(sample: str) -> type[csv.Dialect]:
        try:
            return csv.Sniffer().sniff(sample, delimiters=";,\t")
        except csv.Error:
            return csv.excel
