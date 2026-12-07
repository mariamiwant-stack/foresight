"""Приём телеметрии: пакеты от шлюзов и импорт ретроспективы."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from ...domain import Quality, SampleBatch, utcnow
from ...integrations.csv_import import CsvImporter
from ...services.pipeline import MonitoringEngine
from ..deps import engine_dep
from ..schemas import IngestRequest, IngestResponse

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("", response_model=IngestResponse, summary="Принять пакет измерений")
def ingest(
    payload: IngestRequest,
    engine: MonitoringEngine = Depends(engine_dep),
) -> IngestResponse:
    kwargs = {
        "equipment_code": payload.equipment,
        "ts": payload.ts or utcnow(),
        "values": payload.values,
        "quality": Quality(payload.quality),
    }
    if payload.message_id:
        kwargs["message_id"] = payload.message_id
    batch = SampleBatch(**kwargs)  # type: ignore[arg-type]

    result = engine.ingest(batch)
    return IngestResponse(
        accepted=result["accepted"],
        window_ready=result["window_ready"],
        processed=result["processed"],
    )


@router.post("/csv", summary="Импортировать CSV с сервера")
def import_csv(
    path: str,
    engine: MonitoringEngine = Depends(engine_dep),
) -> dict:
    file_path = Path(path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"файл {path!r} не найден")

    importer = CsvImporter(equipment_code="imported")
    result = importer.import_file(file_path, engine.ingest)
    return {"accepted": result.accepted, "rejected": result.rejected, "errors": result.errors}
