"""Демонстрационные данные: два робота, теги, пороги и настройки.

Запуск: python scripts/seed_demo.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from predictbot.db.base import init_db, session_scope  # noqa: E402
from predictbot.db import repository as repo  # noqa: E402
from predictbot.db.models import Setting, Threshold  # noqa: E402

EQUIPMENT = (
    ("robot-01", "Робот-01 (сборка)", "KR 6 R900", "Цех 1"),
    ("robot-02", "Робот-02 (сварка)", "FANUC M-10iD", "Цех 2"),
)

CHANNELS = (
    ("vib_x", "vibration", "x", "g"),
    ("vib_y", "vibration", "y", "g"),
    ("vib_z", "vibration", "z", "g"),
    ("current", "current", "", "A"),
    ("temp_motor", "temperature", "", "degC"),
    ("temp_gear", "temperature", "", "degC"),
)


def main() -> int:
    init_db()
    with session_scope() as session:
        for code, name, model, workshop in EQUIPMENT:
            equipment = repo.upsert_equipment(session, code, name=name, robot_model=model, workshop=workshop)
            equipment.commissioned = datetime(2024, 6, 1, tzinfo=timezone.utc)
            for channel, kind, axis, unit in CHANNELS:
                repo.ensure_tag(session, code, f"{code}.{channel}", kind=kind, axis=axis, unit=unit)
            session.add(Threshold(equipment_id=equipment.id, metric="probability", warning=0.65, prefailure=0.85))

        session.merge(Setting(key="retention_months", value="36"))
        session.merge(Setting(key="window_seconds", value="1.0"))

    print("демо-данные загружены: robot-01, robot-02")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
