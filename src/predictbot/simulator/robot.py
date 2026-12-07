"""Симулятор робота: генерирует телеметрию 100 Гц с деградацией узла.

Используется для демонстрации, нагрузочных испытаний и тестов конвейера
без реального оборудования. Сценарий задаёт последовательность состояний
и длительность каждого этапа в секундах модельного времени.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..domain import Quality, SampleBatch


@dataclass
class Phase:
    """Этап сценария: состояние и длительность."""

    state: str
    seconds: float


@dataclass
class SimulationScript:
    """Сценарий деградации узла."""

    phases: list[Phase] = field(
        default_factory=lambda: [
            Phase("normal", 20),
            Phase("imbalance", 20),
            Phase("loosening", 20),
            Phase("bearing", 20),
        ]
    )

    def state_at(self, t: float) -> tuple[str, float]:
        """Возвращает состояние и прогресс этапа (0..1)."""

        acc = 0.0
        for phase in self.phases:
            if t < acc + phase.seconds:
                return phase.state, (t - acc) / phase.seconds
            acc += phase.seconds
        last = self.phases[-1]
        return last.state, 1.0

    @property
    def duration(self) -> float:
        return sum(p.seconds for p in self.phases)


class RobotSimulator:
    """Генератор отсчётов, имитирующий поведение реального узла."""

    def __init__(
        self,
        equipment_code: str = "robot-01",
        rate_hz: int = 100,
        script: SimulationScript | None = None,
        seed: int = 42,
        start_at: datetime | None = None,
    ) -> None:
        self.equipment_code = equipment_code
        self.rate_hz = rate_hz
        self.script = script or SimulationScript()
        self.rng = random.Random(seed)
        self.t = 0.0
        self.sample_index = 0
        self.started_at = start_at or datetime.now(tz=timezone.utc)

    # ------------------------------------------------------------------ #
    def next_batch(self) -> SampleBatch:
        """Возвращает один отсчёт (все каналы синхронно)."""

        state, progress = self.script.state_at(self.t)
        speed = 12.0
        t = self.t

        vib = self._vibration(state, progress, speed, t)
        current = 4.0 + 0.6 * progress if state != "normal" else 4.0
        temp_motor = 55.0 + 8.0 * progress if state != "normal" else 55.0
        temp_gear = 48.0 + 6.0 * progress if state != "normal" else 48.0

        self.t += 1.0 / self.rate_hz
        self.sample_index += 1

        ts = self.started_at + timedelta(seconds=self.sample_index / self.rate_hz)
        return SampleBatch(
            equipment_code=self.equipment_code,
            ts=ts,
            values={
                "vib_x": vib[0],
                "vib_y": vib[1],
                "vib_z": vib[2],
                "current": current + self.rng.gauss(0, 0.05),
                "temp_motor": temp_motor + self.rng.gauss(0, 0.2),
                "temp_gear": temp_gear + self.rng.gauss(0, 0.2),
            },
            quality=Quality.GOOD,
        )

    def _vibration(self, state: str, progress: float, speed: float, t: float) -> tuple[float, float, float]:
        phase = 2 * math.pi * t

        def harmonic(freq: float, amp: float) -> float:
            return amp * math.sin(freq * phase + self.rng.random())

        noise = self.rng.gauss(0, 0.03)
        if state == "normal":
            base = 0.25
            return (
                harmonic(speed, base) + noise,
                harmonic(speed, base) + noise,
                harmonic(speed, base) + noise,
            )
        if state == "imbalance":
            amplitude = 0.30 + 0.10 * progress
            return (
                harmonic(speed, amplitude) + harmonic(2 * speed, 0.20) + noise,
                harmonic(speed, amplitude * 1.4) + harmonic(2 * speed, 0.25) + noise,
                harmonic(speed, amplitude) + harmonic(2 * speed, 0.18) + noise,
            )
        if state == "loosening":
            impulse = 2.2 * progress if self.rng.random() < 0.05 else 0.0
            return (
                harmonic(speed, 0.30) + impulse + noise,
                harmonic(speed, 0.28) + impulse + noise,
                harmonic(speed, 0.34) + impulse + noise,
            )
        # bearing
        amplitude = 0.30 + 0.15 * progress
        return (
            harmonic(speed, amplitude) + harmonic(2.7 * speed, 0.22) + noise,
            harmonic(speed, amplitude) + harmonic(2.7 * speed, 0.20) + noise,
            harmonic(speed, amplitude) + harmonic(3.9 * speed, 0.18) + noise,
        )

    # ------------------------------------------------------------------ #
    @property
    def finished(self) -> bool:
        return self.t >= self.script.duration
