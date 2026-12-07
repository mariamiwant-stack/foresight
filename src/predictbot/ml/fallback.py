"""Эвристический оценщик состояния.

Работает, пока не обучена модель (демо-режим, первый запуск, откат версии).
Пороги откалиброваны по фактическим распределениям признаков, полученным
на синтетической выборке и на стенде первого этапа НИР:

* норма: RMS вибрации ≈ 0,18 g, эксцесс ≈ 1,6, пик-фактор ≈ 1,7;
* дисбаланс: RMS ≈ 0,26 g, эксцесс ≈ 2,1;
* ослабление крепления: RMS ≈ 0,59 g, эксцесс ≈ 15;
* дефект подшипника: RMS ≈ 0,34 g, доминирующая частота ≈ 20 Гц.
"""

from __future__ import annotations

import math


def _sigmoid(x: float) -> float:
    if x < -60:
        return 0.0
    if x > 60:
        return 1.0
    return 1.0 / (1.0 + math.exp(-x))


def score(features: dict[str, float]) -> float:
    """Возвращает вероятность предотказного состояния в диапазоне 0..1."""

    rms = max(features.get("rms_z") or 0.0, features.get("rms_y") or 0.0)
    kurt = max(features.get("kurtosis_z") or 0.0, features.get("kurtosis_y") or 0.0)
    crest = max(features.get("crest_z") or 0.0, features.get("crest_y") or 0.0)
    energy = features.get("band_energy") or 0.0
    current = features.get("rms_current") or 0.0

    z = (
        3.0 * (rms - 0.22) / 0.12
        + 1.2 * (kurt - 3.0) / 3.0
        + 1.0 * (crest - 2.5)
        + 2.0 * (energy - 0.12) / 0.2
        + 1.5 * (current - 3.0)
    )
    return round(_sigmoid(z), 4)


def rul_hours(features: dict[str, float]) -> float:
    """Грубая оценка остаточного ресурса по выраженности дефекта."""

    rms = max(features.get("rms_z") or 0.0, features.get("rms_y") or 0.0)
    kurt = max(features.get("kurtosis_z") or 0.0, 1.6)
    excess_rms = max(0.0, rms - 0.20)
    excess_kurt = max(0.0, kurt - 2.0)
    penalty = 1.0 + 20.0 * excess_rms + 0.4 * excess_kurt
    return round(max(2.0, min(800.0, 700.0 / penalty)), 1)
