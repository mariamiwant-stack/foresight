"""Тесты слоя хранения."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from predictbot.db import base, repository as repo
from predictbot.domain import EventKind, EventRecord, FeatureVector, MachineState, Prediction, Severity


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def test_equipment_and_tags_upsert(db):
    with base.session_scope() as session:
        equipment = repo.upsert_equipment(session, "robot-01", name="Робот-1", robot_model="KR 6 R900")
        repo.upsert_equipment(session, "robot-01")
        tag = repo.ensure_tag(session, "robot-01", "robot-01.vib_z", kind="vibration", axis="z")

    with base.session_scope() as session:
        items = repo.equipment_list(session)
        assert len(items) == 1
        assert items[0]["code"] == "robot-01"
        assert tag.code == "robot-01.vib_z"
        assert equipment.name == "Робот-1"


def test_measurements_deduplicate(db):
    ts = _now()
    readings = [("robot-01.vib_z", ts, 0.25, 2), ("robot-01.current", ts, 4.1, 2)]
    with base.session_scope() as session:
        repo.ensure_tag(session, "robot-01", "robot-01.vib_z", kind="vibration", axis="z")
        repo.ensure_tag(session, "robot-01", "robot-01.current", kind="current")
        first = repo.save_batch(session, "robot-01", readings)
        second = repo.save_batch(session, "robot-01", readings)

    assert first == 2
    assert second == 0

    with base.session_scope() as session:
        series = repo.measurements_series(session, "robot-01.vib_z")
    assert len(series) == 1 and series[0]["value"] == 0.25


def test_features_prediction_and_events(db):
    ts = _now()
    with base.session_scope() as session:
        equipment = repo.upsert_equipment(session, "robot-01")
        repo.save_features(session, equipment.id, FeatureVector("robot-01", ts, {"rms_z": 0.5, "kurtosis_z": 9.0}))
        repo.save_prediction(session, equipment.id, Prediction("robot-01", ts, MachineState.PREFAILURE, 0.93, 14.0, "test"))
        repo.save_event(
            session,
            equipment.id,
            EventRecord("robot-01", ts, EventKind.STATE_CHANGE, Severity.PREFAILURE, "Предотказ", {"p": 0.93}),
        )

    with base.session_scope() as session:
        state = repo.equipment_state(session, "robot-01")
        history = repo.feature_history(session, "robot-01")
        events = repo.events_since(session)
        plan_events = repo.events_since(session, since=ts - timedelta(minutes=1))

    assert state["state"] == 1
    assert state["probability"] == 0.93
    assert history[0]["features"]["kurtosis_z"] == 9.0
    assert len(events) == 1 and len(plan_events) == 1
    assert events[0]["severity"] == "prefailure"


def test_delete_older_than(db):
    old = datetime.now(tz=timezone.utc) - timedelta(days=400)
    with base.session_scope() as session:
        repo.ensure_tag(session, "robot-01", "robot-01.vib_z", kind="vibration", axis="z")
        repo.save_batch(session, "robot-01", [("robot-01.vib_z", old, 0.3, 2)])
        repo.save_batch(session, "robot-01", [("robot-01.vib_z", _now(), 0.3, 2)])

    with base.session_scope() as session:
        removed = repo.delete_older_than(session, months=1)
        remaining = repo.measurements_series(session, "robot-01.vib_z")

    assert removed == 1
    assert len(remaining) == 1


def test_model_registration(db):
    with base.session_scope() as session:
        repo.register_model(session, "2026.01.01-0000", {"accuracy": 0.94}, "models/a.json")
        repo.register_model(session, "2026.02.01-0000", {"accuracy": 0.95}, "models/b.json")

    from sqlalchemy import select

    from predictbot.db.models import MlModel

    with base.session_scope() as session:
        versions = session.scalars(select(MlModel.version)).all()
    assert versions == ["2026.02.01-0000"]
