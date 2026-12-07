"""Конвейер обработки: телеметрия → признаки → прогноз → события → БД.

Класс ``MonitoringEngine`` — единственная точка, через которую проходят
данные в рабочем контуре. Он держит кольцевые буферы по оборудованию,
загружает модель, применяет пороговую логику и рассылает обновления
подписчикам (WebSocket).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from ..config import Settings, get_settings
from ..db import repository as repo
from ..db.base import session_scope
from ..domain import FeatureVector, MachineState, Prediction, SampleBatch, utcnow
from ..features.extractor import extract_features
from ..features.windowing import WindowBuffer
from ..ml import fallback
from ..ml.registry import ModelBundle, load_bundle
from .events import EventDetector
from .ingestion import IngestionService

log = logging.getLogger(__name__)

CHANNELS = ("vib_x", "vib_y", "vib_z", "current", "temp_motor", "temp_gear")


@dataclass
class EngineState:
    """Последнее известное состояние оборудования."""

    code: str
    state: MachineState = MachineState.NORMAL
    probability: float = 0.0
    rul_hours: float | None = None
    features: dict[str, float] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=utcnow)

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "state": int(self.state),
            "state_label": self.state.label,
            "probability": round(self.probability, 3),
            "rul_hours": self.rul_hours,
            "features": {k: round(v, 4) for k, v in self.features.items()},
            "updated_at": self.updated_at.isoformat(),
        }


class MonitoringEngine:
    """Рабочий конвейер предиктивной диагностики."""

    def __init__(
        self,
        settings: Settings | None = None,
        model: ModelBundle | None = None,
        persist: bool = True,
    ) -> None:
        self.settings = settings or get_settings()
        self.persist = persist
        self.model = model if model is not None else self._load_model()
        self.detector = EventDetector(self.settings.thresholds)
        self._buffers: dict[str, WindowBuffer] = {}
        self._states: dict[str, EngineState] = {}
        self._subscribers: list[Callable[[dict], None]] = []

    # ------------------------------------------------------------------ #
    def _load_model(self) -> ModelBundle | None:
        path = self.settings.model_path()
        if path.exists():
            try:
                model = load_bundle(path)
                log.info("модель загружена: версия %s", model.version)
                return model
            except Exception as exc:  # pragma: no cover - защита от битого файла
                log.warning("не удалось загрузить модель: %s", exc)
        log.warning("модель не найдена (%s), включён эвристический режим", path)
        return None

    def subscribe(self, callback: Callable[[dict], None]) -> None:
        self._subscribers.append(callback)

    def _notify(self, payload: dict) -> None:
        for callback in list(self._subscribers):
            try:
                callback(payload)
            except Exception:  # pragma: no cover - подписчик не должен ронять конвейер
                log.exception("ошибка подписчика")

    # ------------------------------------------------------------------ #
    def ingest(self, batch: SampleBatch) -> dict:
        """Принимает пакет отсчётов и при готовности окна считает признаки."""

        if self.persist:
            with session_scope() as session:
                IngestionService(session).accept(batch)

        buffer = self._buffer(batch.equipment_code)
        filled_before = buffer.filled
        buffer.push(batch.values)
        processed = None

        if buffer.ready():
            window = buffer.take_window()
            if window is not None:
                processed = self._process_window(batch.equipment_code, window, buffer)

        return {
            "equipment": batch.equipment_code,
            "accepted": len(batch.values),
            "window_ready": buffer.filled and not filled_before,
            "processed": processed,
        }

    def _buffer(self, code: str) -> WindowBuffer:
        if code not in self._buffers:
            self._buffers[code] = WindowBuffer(
                channels=list(CHANNELS),
                window_size=self.settings.sampling.window_size,
                step_size=self.settings.sampling.step_size,
            )
        return self._buffers[code]

    def _process_window(self, code: str, window: dict[str, list[float]], buffer: WindowBuffer) -> dict:
        fv = extract_features(window, self.settings.sampling.rate_hz, code)
        fv.missing_ratio = buffer.missing_ratio()

        probability, rul = self._infer(fv)
        state = MachineState.PREFAILURE if probability >= self.settings.thresholds.prefailure else MachineState.NORMAL
        prediction = Prediction(
            equipment_code=code,
            ts=fv.ts,
            state=state,
            probability=probability,
            rul_hours=rul,
            model_version=self.model.version if self.model else "heuristic",
        )

        events = self.detector.update(code, probability, fv.missing_ratio)

        if self.persist:
            with session_scope() as session:
                equipment = repo.upsert_equipment(session, code)
                repo.save_features(session, equipment.id, fv)
                repo.save_prediction(session, equipment.id, prediction)
                for event in events:
                    repo.save_event(session, equipment.id, event)

        engine_state = EngineState(
            code=code,
            state=state,
            probability=probability,
            rul_hours=rul,
            features=fv.values,
            updated_at=fv.ts,
        )
        self._states[code] = engine_state
        payload = {
            "type": "prediction",
            "data": engine_state.as_dict(),
            "events": [
                {"severity": e.severity.value, "message": e.message, "ts": e.ts.isoformat()} for e in events
            ],
        }
        self._notify(payload)
        return payload

    def _infer(self, fv: FeatureVector) -> tuple[float, float | None]:
        if self.model is not None:
            vector = fv.as_list()
            probability = self.model.classifier.predict_proba([vector])[0]
            rul = self.model.rul_model.predict([vector])[0]
            return round(float(probability), 4), round(float(rul), 1)

        probability = fallback.score(fv.values)
        return probability, fallback.rul_hours(fv.values)

    # ------------------------------------------------------------------ #
    def state(self, code: str) -> dict | None:
        state = self._states.get(code)
        return state.as_dict() if state else None

    def all_states(self) -> list[dict]:
        return [s.as_dict() for s in self._states.values()]

    def feed_window(self, code: str, window: dict[str, list[float]]) -> dict:
        """Прямая обработка готового окна (используется симулятором и тестами)."""

        return self._process_window(code, window, self._buffer(code))


_engine: MonitoringEngine | None = None


def get_engine() -> MonitoringEngine:
    """Единственный экземпляр конвейера на процесс."""

    global _engine
    if _engine is None:
        _engine = MonitoringEngine()
    return _engine


def reset_engine(engine: MonitoringEngine | None = None) -> None:
    global _engine
    _engine = engine
