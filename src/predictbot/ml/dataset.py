"""Генерация обучающей выборки.

Сырые окна вибрации, тока и температур синтезируются по физической модели
узла робота: норма, дисбаланс, ослабление крепления, дефект подшипника.
Признаки считаются тем же экстрактором, что и в рабочем контуре, поэтому
распределения обучающей и рабочей выборок совпадают.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Iterable

from ..domain import FEATURE_NAMES, FeatureVector, MachineState, utcnow
from ..features.extractor import extract_features

FAULTS = ("normal", "imbalance", "loosening", "bearing")


@dataclass
class Dataset:
    """Матрица признаков и целевые переменные."""

    X: list[list[float]]
    y: list[int]
    rul: list[float]
    states: list[str]

    def __len__(self) -> int:
        return len(self.X)


def _signal(
    n: int,
    fs: int,
    base_freq: float,
    amplitude: float,
    rng: random.Random,
    harmonics: Iterable[tuple[float, float]] = (),
    impulses: float = 0.0,
    noise: float = 0.02,
) -> list[float]:
    """Сумма гармоник, импульсных составляющих и шума."""

    data = []
    for i in range(n):
        t = i / fs
        value = amplitude * math.sin(2 * math.pi * base_freq * t)
        for freq, amp in harmonics:
            value += amp * math.sin(2 * math.pi * freq * t + rng.random())
        if impulses > 0 and rng.random() < 0.05:
            value += impulses * rng.choice((-1.0, 1.0))
        value += rng.gauss(0.0, noise)
        data.append(value)
    return data


def make_window(state: str, fs: int = 100, seconds: float = 1.0, rng: random.Random | None = None) -> dict[str, list[float]]:
    """Синтезирует одно окно телеметрии заданного состояния."""

    rng = rng or random.Random()
    n = int(fs * seconds)
    speed = 12.0  # рабочая частота вращения, Гц

    if state == "normal":
        vib = [_signal(n, fs, f, 0.25, rng, noise=0.03) for f in (speed, speed, speed)]
        current = _signal(n, fs, 1.0, 4.0, rng, noise=0.05)
        temp_motor, temp_gear, rul = 55.0, 48.0, rng.uniform(400, 800)
    elif state == "imbalance":
        vib = [
            _signal(n, fs, speed, 0.30, rng, harmonics=[(2 * speed, 0.20)], noise=0.04),
            _signal(n, fs, speed, 0.45, rng, harmonics=[(2 * speed, 0.25)], noise=0.04),
            _signal(n, fs, speed, 0.32, rng, harmonics=[(2 * speed, 0.18)], noise=0.04),
        ]
        current = _signal(n, fs, 1.0, 4.3, rng, noise=0.06)
        temp_motor, temp_gear, rul = 58.0, 51.0, rng.uniform(120, 260)
    elif state == "loosening":
        vib = [
            _signal(n, fs, speed, 0.30, rng, impulses=2.0, noise=0.05),
            _signal(n, fs, speed, 0.28, rng, impulses=2.2, noise=0.05),
            _signal(n, fs, speed, 0.34, rng, impulses=2.4, noise=0.05),
        ]
        current = _signal(n, fs, 1.0, 4.4, rng, impulses=0.4, noise=0.07)
        temp_motor, temp_gear, rul = 60.0, 54.0, rng.uniform(60, 160)
    elif state == "bearing":
        vib = [
            _signal(n, fs, speed, 0.30, rng, harmonics=[(2.7 * speed, 0.22), (3.9 * speed, 0.15)], noise=0.05),
            _signal(n, fs, speed, 0.30, rng, harmonics=[(2.7 * speed, 0.20)], noise=0.05),
            _signal(n, fs, speed, 0.36, rng, harmonics=[(2.7 * speed, 0.25), (3.9 * speed, 0.18)], noise=0.05),
        ]
        current = _signal(n, fs, 1.0, 4.6, rng, noise=0.08)
        temp_motor, temp_gear, rul = 63.0, 57.0, rng.uniform(20, 90)
    else:
        raise ValueError(f"неизвестное состояние: {state}")

    return {
        "vib_x": vib[0],
        "vib_y": vib[1],
        "vib_z": vib[2],
        "current": current,
        "temp_motor": [temp_motor + rng.gauss(0, 0.3) for _ in range(n)],
        "temp_gear": [temp_gear + rng.gauss(0, 0.3) for _ in range(n)],
    }


def window_to_features(window: dict[str, list[float]], fs: int, state: str, rul: float) -> tuple[list[float], int, float]:
    fv: FeatureVector = extract_features(window, fs, equipment_code="synthetic")
    label = 0 if state == "normal" else 1
    return fv.as_list(), label, rul


def build_dataset(
    per_state: int = 260,
    fs: int = 100,
    seed: int = 42,
    states: tuple[str, ...] = FAULTS,
) -> Dataset:
    """Формирует выборку из окон всех состояний."""

    rng = random.Random(seed)
    X: list[list[float]] = []
    y: list[int] = []
    rul: list[float] = []
    names: list[str] = []

    for state in states:
        for _ in range(per_state):
            window = make_window(state, fs=fs, rng=rng)
            # грубая оценка ресурса по выраженности дефекта
            temp = sum(window["temp_motor"]) / len(window["temp_motor"])
            if state == "normal":
                target = rng.uniform(400, 800)
            elif state == "imbalance":
                target = rng.uniform(120, 260)
            elif state == "loosening":
                target = rng.uniform(60, 160)
            else:
                target = rng.uniform(20, 90)
            target = max(5.0, target - (temp - 55.0) * 2.0)
            fv = extract_features(window, fs, equipment_code="synthetic")
            X.append(fv.as_list())
            y.append(0 if state == "normal" else 1)
            rul.append(round(target, 1))
            names.append(state)

    return Dataset(X=X, y=y, rul=rul, states=names)


def augment(dataset: Dataset, copies: int = 2, noise: float = 0.03, seed: int = 7) -> Dataset:
    """Расширяет выборку зашумлёнными копиями (аугментация)."""

    rng = random.Random(seed)
    X = list(dataset.X)
    y = list(dataset.y)
    rul = list(dataset.rul)
    states = list(dataset.states)
    scale = [max(1e-6, abs(v)) for v in X[0]] if X else []

    for _ in range(copies):
        for row, label, r, state in zip(dataset.X, dataset.y, dataset.rul, dataset.states):
            noisy = [v + rng.gauss(0.0, noise * s) for v, s in zip(row, scale)]
            X.append(noisy)
            y.append(label)
            rul.append(max(1.0, r + rng.gauss(0.0, 3.0)))
            states.append(state)

    return Dataset(X=X, y=y, rul=rul, states=states)


def feature_names() -> tuple[str, ...]:
    return FEATURE_NAMES
