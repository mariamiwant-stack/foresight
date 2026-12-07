"""Создание схемы базы данных и базовых справочников.

Запуск: python scripts/init_db.py [--drop]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from predictbot.db.base import Base, engine, init_db, session_scope  # noqa: E402
from predictbot.db.models import Role  # noqa: E402
from predictbot.db import models  # noqa: F401,E402

ROLES = (("operator", "Оператор"), ("technologist", "Технолог"), ("admin", "Администратор"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Инициализация базы PredictBot")
    parser.add_argument("--drop", action="store_true", help="удалить существующую схему")
    args = parser.parse_args()

    if args.drop:
        Base.metadata.drop_all(engine)
        print("схема удалена")

    init_db()
    with session_scope() as session:
        existing = {code for (code,) in session.query(Role.code).all()}
        for code, name in ROLES:
            if code not in existing:
                session.add(Role(code=code, name=name))

    print(f"база готова: {engine.url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
