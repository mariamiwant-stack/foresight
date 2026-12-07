"""Тесты конвейера: датасет, обучение, пороги, события."""

from __future__ import annotations

from predictbot.domain import MachineState, SampleBatch
from predictbot.ml.dataset import build_dataset
from predictbot.ml.pipeline import train_model
from predictbot.ml.registry import load_bundle, save_bundle
from predictbot.services.events import EventDetector
from predictbot.services.pipeline import MonitoringEngine
from predictbot.services.ingestion import IngestionService
from predictbot.simulator.robot import RobotSimulator


def test_dataset_has_all_states_and_labels():
    dataset = build_dataset(per_state=12)
    assert len(dataset) == 48
    assert set(dataset.y) == {0, 1}
    assert len(dataset.X[0]) == 19
    assert all(r > 0 for r in dataset.rul)


def test_training_reaches_required_accuracy():
    bundle, metrics = train_model(per_state=60, n_estimators=20, augment_copies=0)
    assert metrics.accuracy >= 0.85, metrics.as_dict()
    assert metrics.recall >= 0.80
    assert bundle.metrics["accuracy"] == metrics.accuracy


def test_bundle_roundtrip(tmp_path):
    bundle, _ = train_model(per_state=15, n_estimators=5, augment_copies=0)
    path = save_bundle(bundle, tmp_path / "model.json")
    restored = load_bundle(path)
    assert restored.version == bundle.version
    assert len(restored.feature_names) == 19


def test_engine_marks_prefailure_on_simulated_degradation():
    engine = MonitoringEngine(persist=False)
    simulator = RobotSimulator(seed=7)
    probabilities = []

    for _ in range(9000):
        result = engine.ingest(simulator.next_batch())
        if result["processed"]:
            probabilities.append(result["processed"]["data"]["probability"])

    state = engine.state("robot-01")
    assert state is not None
    assert probabilities[0] < 0.6          # начало — норма
    assert max(probabilities) > 0.85       # деградация распознана
    assert state["state"] == int(MachineState.PREFAILURE)


def test_engine_returns_features_in_payload():
    engine = MonitoringEngine(persist=False)
    simulator = RobotSimulator(seed=3)
    payload = None
    for _ in range(400):
        result = engine.ingest(simulator.next_batch())
        if result["processed"]:
            payload = result["processed"]
            break
    assert payload is not None
    assert len(payload["data"]["features"]) == 19
    assert 0.0 <= payload["data"]["probability"] <= 1.0


def test_event_detector_requires_debounce():
    detector = EventDetector()

    first = detector.update("robot-01", 0.9)
    # предупреждение выдаётся сразу, но предотказ ещё не подтверждён
    assert any(e.message == "Превышен порог предупреждения" for e in first)
    assert not any(e.message.startswith("Зафиксировано") for e in first)

    second = detector.update("robot-01", 0.9)
    assert not any(e.message.startswith("Зафиксировано") for e in second)

    third = detector.update("robot-01", 0.9)
    assert any(e.message.startswith("Зафиксировано") for e in third)

    back = detector.update("robot-01", 0.1)
    assert any("штатный режим" in e.message for e in back)


def test_event_detector_reports_channel_degradation():
    detector = EventDetector()
    events = detector.update("robot-01", 0.1, missing_ratio=0.5)
    assert len(events) == 1
    assert events[0].severity.value == "warning"
    assert detector.update("robot-01", 0.1, missing_ratio=0.5) == []


def test_ingestion_accepts_valid_batch(db):
    from predictbot.db import base

    with base.session_scope() as session:
        service = IngestionService(session)
        result = service.accept(
            SampleBatch(equipment_code="robot-09", ts=__import__("datetime").datetime.now(tz=__import__("datetime").timezone.utc), values={"vib_x": 0.2, "current": 4.1})
        )
        assert result.accepted == 2
        assert result.rejected == 0


def test_ingestion_rejects_bad_quality():
    from datetime import datetime, timezone

    from predictbot.domain import Quality

    service = IngestionService.__new__(IngestionService)  # без сессии: до записи не доходит
    result = service.accept(
        SampleBatch(
            equipment_code="robot-01",
            ts=datetime.now(tz=timezone.utc),
            values={"vib_x": 0.2},
            quality=Quality.BAD,
        )
    )
    assert result.accepted == 0 and result.rejected == 1
