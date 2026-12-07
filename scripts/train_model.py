"""Обучение модели и сохранение версии в реестр.

Запуск:
    python scripts/train_model.py --per-state 220 --trees 60
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from predictbot.config import get_settings  # noqa: E402
from predictbot.db.base import init_db, session_scope  # noqa: E402
from predictbot.db import repository as repo  # noqa: E402
from predictbot.ml import save_bundle, train_model  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Обучение модели PredictBot")
    parser.add_argument("--per-state", type=int, default=220, help="окон на каждое состояние")
    parser.add_argument("--trees", type=int, default=60, help="деревьев в ансамбле")
    parser.add_argument("--augment", type=int, default=1, help="копий аугментации")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    init_db()
    print(f"генерация выборки: {args.per_state} окон × 4 состояния…")
    bundle, metrics = train_model(
        per_state=args.per_state,
        n_estimators=args.trees,
        augment_copies=args.augment,
        seed=args.seed,
    )

    path = save_bundle(bundle, get_settings().model_path())
    with session_scope() as session:
        repo.register_model(session, bundle.version, metrics.as_dict(), str(path))

    print(f"\nмодель {bundle.version} сохранена: {path}")
    for key, value in metrics.as_dict().items():
        print(f"  {key:12s} {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
