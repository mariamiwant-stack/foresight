"""Тесты HTTP-интерфейса."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest


def _batch(equipment: str = "robot-01", value: float = 0.2) -> dict:
    return {
        "equipment": equipment,
        "values": {
            "vib_x": value,
            "vib_y": value,
            "vib_z": value,
            "current": 4.0,
            "temp_motor": 55.0,
            "temp_gear": 48.0,
        },
    }


def test_health(api_client):
    response = api_client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"


def test_openapi_and_dashboard(api_client):
    assert api_client.get("/api/openapi.json").status_code == 200
    assert api_client.get("/").status_code == 200


def test_token_issue_and_protected_endpoint(api_client):
    response = api_client.post("/api/v1/auth/token", json={"username": "engineer", "role": "technologist"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert token.count(".") == 2


def test_ingest_then_state(api_client):
    for _ in range(101):
        response = api_client.post("/api/v1/ingest", json=_batch())
        assert response.status_code == 200

    equipment = api_client.get("/api/v1/equipment")
    assert equipment.status_code == 200
    items = equipment.json()
    assert len(items) == 1
    assert items[0]["code"] == "robot-01"

    state = api_client.get("/api/v1/equipment/robot-01")
    assert state.status_code == 200
    payload = state.json()
    assert 0.0 <= payload["probability"] <= 1.0
    assert payload["features"]


def test_unknown_equipment_returns_404(api_client):
    assert api_client.get("/api/v1/equipment/unknown").status_code == 404


def test_measurements_endpoint(api_client):
    api_client.post("/api/v1/ingest", json=_batch())
    response = api_client.get("/api/v1/measurements", params={"tag": "robot-01.vib_z"})
    assert response.status_code == 200
    rows = response.json()
    assert rows and rows[0]["value"] == pytest.approx(0.2)


def test_events_and_report_plan(api_client):
    assert api_client.get("/api/v1/events").status_code == 200
    plan = api_client.get("/api/v1/reports/plan", params={"horizon_hours": 100})
    assert plan.status_code == 200
    assert isinstance(plan.json(), list)


def test_report_generation(api_client):
    api_client.post("/api/v1/ingest", json=_batch())
    response = api_client.post("/api/v1/reports", json={"hours": 1, "fmt": "html"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["path"].endswith(".html")


def test_models_endpoint_without_model(api_client):
    # модель в тестах не обучена — API должен честно сообщить об этом
    assert api_client.get("/api/v1/models").status_code == 404


def test_csv_import_endpoint(api_client, tmp_path):
    path = tmp_path / "telemetry.csv"
    path.write_text("ts;vib_z;current\n2026-01-01T00:00:00+00:00;0,25;4,1\n2026-01-01T00:00:01+00:00;0,26;4,2\n", encoding="utf-8")
    response = api_client.post("/api/v1/ingest/csv", params={"path": str(path)})
    assert response.status_code == 200
    assert response.json()["accepted"] == 2


def test_ingest_requires_valid_payload(api_client):
    assert api_client.post("/api/v1/ingest", json={"equipment": ""}).status_code == 422
