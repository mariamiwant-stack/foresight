"""Командная строка PredictBot.

Примеры:
    python -m predictbot.cli serve
    python -m predictbot.cli init-db
    python -m predictbot.cli train --per-state 200 --trees 60
    python -m predictbot.cli simulate --seconds 60 --code robot-01
    python -m predictbot.cli report --hours 24
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def cmd_init_db(_: argparse.Namespace) -> int:
    from .db.base import init_db

    init_db()
    print("схема базы данных создана")
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    from .db.base import init_db, session_scope
    from .db import repository as repo
    from .ml import save_bundle, train_model
    from .config import get_settings

    init_db()
    bundle, metrics = train_model(per_state=args.per_state, n_estimators=args.trees)
    path = save_bundle(bundle, get_settings().model_path())
    with session_scope() as session:
        repo.register_model(session, bundle.version, metrics.as_dict(), str(path))
    print(f"модель {bundle.version} сохранена в {path}")
    for key, value in metrics.as_dict().items():
        print(f"  {key}: {value}")
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    from .db.base import init_db
    from .services.pipeline import get_engine
    from .simulator.robot import RobotSimulator

    init_db()
    engine = get_engine()
    simulator = RobotSimulator(equipment_code=args.code, rate_hz=args.rate)

    deadline = time.time() + args.seconds
    processed = 0
    while time.time() < deadline and not simulator.finished:
        result = engine.ingest(simulator.next_batch())
        if result["processed"]:
            processed += 1
            data = result["processed"]["data"]
            print(
                f"{datetime.now():%H:%M:%S} p={data['probability']:.3f} "
                f"state={data['state_label']} rul={data['rul_hours']}"
            )
    print(f"обработано окон: {processed}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from .db.base import init_db, session_scope
    from .services.reports import build_daily_report

    init_db()
    with session_scope() as session:
        result = build_daily_report(session, equipment_code=args.code, hours=args.hours, fmt=args.fmt)
    print(f"отчёт: {result.path} (строк: {result.rows})")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .config import get_settings

    settings = get_settings()
    uvicorn.run(
        "predictbot.api.app:app",
        host=args.host or settings.api.host,
        port=args.port or settings.api.port,
        reload=args.reload,
        log_level=settings.log_level.lower(),
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="predictbot", description="PredictBot CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="создать схему базы данных").set_defaults(func=cmd_init_db)

    train = sub.add_parser("train", help="обучить модель")
    train.add_argument("--per-state", type=int, default=200)
    train.add_argument("--trees", type=int, default=60)
    train.set_defaults(func=cmd_train)

    simulate = sub.add_parser("simulate", help="прогнать симулятор робота")
    simulate.add_argument("--seconds", type=int, default=60)
    simulate.add_argument("--code", default="robot-01")
    simulate.add_argument("--rate", type=int, default=100)
    simulate.set_defaults(func=cmd_simulate)

    report = sub.add_parser("report", help="сформировать отчёт")
    report.add_argument("--hours", type=int, default=24)
    report.add_argument("--code", default=None)
    report.add_argument("--fmt", choices=["html", "csv"], default="html")
    report.set_defaults(func=cmd_report)

    serve = sub.add_parser("serve", help="запустить API и дашборд")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
