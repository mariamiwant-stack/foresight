"""Кольцевой буфер отсчётов и нарезка сигнала на окна.

Буфер хранит последние ``capacity`` отсчётов по каждому каналу и позволяет
получать окна длительностью ``window`` с шагом ``step`` (в отсчётах).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class ChannelBuffer:
    """Буфер одного канала."""

    capacity: int
    values: deque[float] = field(init=False)

    def __post_init__(self) -> None:
        self.values = deque(maxlen=self.capacity)

    def push(self, value: float) -> None:
        self.values.append(float(value))

    def snapshot(self) -> list[float]:
        return list(self.values)

    def __len__(self) -> int:  # pragma: no cover - тривиально
        return len(self.values)


class WindowBuffer:
    """Набор каналов с контролем заполненности окон."""

    def __init__(self, channels: list[str], window_size: int, step_size: int) -> None:
        if window_size <= 0 or step_size <= 0:
            raise ValueError("window_size и step_size должны быть положительными")
        self.channels = list(channels)
        self.window_size = window_size
        self.step_size = step_size
        self._buffers = {ch: ChannelBuffer(capacity=window_size * 4) for ch in channels}
        self._since_last = 0
        self._pushed = 0

    def push(self, values: dict[str, float]) -> None:
        """Добавляет один синхронный отсчёт по всем каналам."""

        for ch in self.channels:
            if ch in values:
                self._buffers[ch].push(values[ch])
        self._pushed += 1
        self._since_last += 1

    @property
    def filled(self) -> bool:
        """Достаточно ли данных для первого окна."""

        return self._pushed >= self.window_size and all(
            len(b) >= self.window_size for b in self._buffers.values()
        )

    def ready(self) -> bool:
        """Пора ли формировать очередное окно (прошёл полный шаг)."""

        return self.filled and self._since_last >= self.step_size

    def take_window(self) -> dict[str, list[float]] | None:
        """Возвращает срез окна и сдвигает счётчик шага."""

        if not self.ready():
            return None
        window = {}
        for ch, buf in self._buffers.items():
            data = buf.snapshot()
            window[ch] = data[-self.window_size:]
        self._since_last = 0
        return window

    def missing_ratio(self) -> float:
        """Доля незаполненных отсчётов в текущем окне."""

        if self.window_size == 0:
            return 1.0
        filled = min(len(b) for b in self._buffers.values()) if self._buffers else 0
        return max(0.0, 1.0 - min(1.0, filled / self.window_size))

    def reset(self) -> None:
        for buf in self._buffers.values():
            buf.values.clear()
        self._since_pushed_reset()

    def _since_pushed_reset(self) -> None:
        self._since_last = 0
        self._pushed = 0
