"""Пороговая логика и подавление дребезга при формировании событий."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import ThresholdsConfig
from ..domain import EventKind, EventRecord, MachineState, Severity, utcnow


@dataclass
class _State:
    """Накопитель состояния по одному оборудованию."""

    streak: int = 0
    last_state: MachineState | None = None
    degraded_reported: bool = False
    warning_active: bool = False


class EventDetector:
    """Превращает поток вероятностей в события журнала.

    Событие предотказа фиксируется, только если условие выполнено
    ``debounce_windows`` окон подряд — это исключает ложные срабатывания
    при одиночных выбросах. Предупреждение выдаётся один раз на вход
    в зону предупреждения, а не на каждом окне.
    """

    def __init__(self, thresholds: ThresholdsConfig | None = None) -> None:
        self.thresholds = thresholds or ThresholdsConfig()
        self._states: dict[str, _State] = {}

    def update(
        self,
        equipment_code: str,
        probability: float,
        missing_ratio: float = 0.0,
    ) -> list[EventRecord]:
        """Обновляет счётчики и возвращает события, которые пора записать."""

        state = self._states.setdefault(equipment_code, _State())
        events: list[EventRecord] = []
        now = utcnow()

        # 1. Деградация канала: сообщаем один раз на вход в состояние.
        if missing_ratio > 0.2 and not state.degraded_reported:
            state.degraded_reported = True
            events.append(
                EventRecord(
                    equipment_code=equipment_code,
                    ts=now,
                    kind=EventKind.CHANNEL_DEGRADED,
                    severity=Severity.WARNING,
                    message="Деградация канала: более 20 % отсчётов потеряно",
                    payload={"missing_ratio": round(missing_ratio, 3)},
                )
            )
        elif missing_ratio <= 0.2:
            state.degraded_reported = False

        # 2. Счётчик подтверждений для предотказа.
        if probability >= self.thresholds.prefailure:
            state.streak += 1
        else:
            state.streak = 0

        current = (
            MachineState.PREFAILURE
            if probability >= self.thresholds.prefailure and state.streak >= self.thresholds.debounce_windows
            else MachineState.NORMAL
        )

        # 3. Предупреждение — один раз на вход в зону.
        if probability >= self.thresholds.warning and not state.warning_active:
            state.warning_active = True
            events.append(
                EventRecord(
                    equipment_code=equipment_code,
                    ts=now,
                    kind=EventKind.THRESHOLD,
                    severity=Severity.WARNING,
                    message="Превышен порог предупреждения",
                    payload={"probability": round(probability, 3)},
                )
            )
        elif probability < self.thresholds.warning:
            state.warning_active = False

        # 4. Смена состояния — по факту подтверждённого предотказа.
        if current is MachineState.PREFAILURE and state.last_state is not MachineState.PREFAILURE:
            events.append(
                EventRecord(
                    equipment_code=equipment_code,
                    ts=now,
                    kind=EventKind.STATE_CHANGE,
                    severity=Severity.PREFAILURE,
                    message="Зафиксировано предотказное состояние",
                    payload={"probability": round(probability, 3)},
                )
            )
        elif current is MachineState.NORMAL and state.last_state is MachineState.PREFAILURE:
            events.append(
                EventRecord(
                    equipment_code=equipment_code,
                    ts=now,
                    kind=EventKind.STATE_CHANGE,
                    severity=Severity.INFO,
                    message="Оборудование вернулось в штатный режим",
                    payload={"probability": round(probability, 3)},
                )
            )

        state.last_state = current
        return events

    def reset(self, equipment_code: str | None = None) -> None:
        if equipment_code is None:
            self._states.clear()
        else:
            self._states.pop(equipment_code, None)
