"""Прогон симулятора робота через рабочий конвейер.

Запуск:
    python scripts/run_simulator.py --seconds 90 --code robot-01 --realtime
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from predictbot.db.base import init_db  # noqa: E402
from predictbot.services.pipeline import get_engine  # noqa: E402
from predictbot.simulator.robot import RobotSimulator  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Симулятор робота PredictBot")
    parser.add_argument("--seconds", type=float, default=90, help="длительность модельного времени")
    parser.add_argument("--code", default="robot-01")
    parser.add_argument("--rate", type=int, default=100)
    parser.add_argument("--realtime", action="store_true", help="ждать реального времени")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    init_db()
    engine = get_engine()
    simulator = RobotSimulator(equipment_code=args.code, rate_hz=args.rate)

    windows = 0
    started = time.time()
    while simulator.t < args.seconds and not simulator.finished:
        result = engine.ingest(simulator.next_batch())
        if result["processed"]:
            windows += 1
            data = result["processed"]["data"]
            if not args.quiet and windows % 10 == 0:
                print(
                    f"t={simulator.t:6.1f} p={data['probability']:.3f} "
                    f"{data['state_label']:<9} ресурс={data['rul_hours']} ч"
                )
        if args.realtime:
            time.sleep(1.0 / args.rate)

    state = engine.state(args.code) or {}
    print(f"\nокон обработано: {windows}, за {time.time() - started:.1f} с")
    print(f"итоговое состояние: {state.get('state_label')} (p={state.get('probability')}), ресурс {state.get('rul_hours')} ч")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
