"""Диагностика: распределения признаков по состояниям.

Служебный скрипт для калибровки порогов и проверки разделимости классов.
Запуск: python scripts/inspect_features.py
"""

from __future__ import annotations

import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from predictbot.features.extractor import extract_features  # noqa: E402
from predictbot.ml.dataset import FAULTS, make_window  # noqa: E402

KEYS = ("rms_z", "kurtosis_z", "crest_z", "dominant_freq", "band_energy", "rms_current")


def main() -> None:
    rng = random.Random(42)
    for state in FAULTS:
        rows = []
        for _ in range(40):
            window = make_window(state, rng=rng)
            rows.append(extract_features(window, 100, "demo").values)
        print(state)
        for key in KEYS:
            values = [r[key] for r in rows]
            print(f"  {key:14s} mean={statistics.fmean(values):7.3f} sd={statistics.pstdev(values):7.3f}"
                  f" min={min(values):7.3f} max={max(values):7.3f}")
        print()


if __name__ == "__main__":
    main()
