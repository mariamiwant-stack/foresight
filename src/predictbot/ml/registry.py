"""Реестр моделей: сериализация ансамбля в JSON и загрузка обратно."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..domain import FEATURE_NAMES
from .forest import RandomForestClassifier
from .rul import GradientBoostingRegressor


@dataclass
class ModelBundle:
    """Классификатор, регрессор ресурса и метаданные одной версии."""

    version: str
    trained_at: str
    classifier: RandomForestClassifier
    rul_model: GradientBoostingRegressor
    metrics: dict[str, float] = field(default_factory=dict)
    feature_names: tuple[str, ...] = FEATURE_NAMES

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "trained_at": self.trained_at,
            "feature_names": list(self.feature_names),
            "metrics": self.metrics,
            "classifier": self.classifier.to_dict(),
            "rul_model": self.rul_model.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ModelBundle":
        return cls(
            version=payload.get("version", "unknown"),
            trained_at=payload.get("trained_at", ""),
            classifier=RandomForestClassifier.from_dict(payload["classifier"]),
            rul_model=GradientBoostingRegressor.from_dict(payload["rul_model"]),
            metrics=payload.get("metrics", {}),
            feature_names=tuple(payload.get("feature_names", FEATURE_NAMES)),
        )


def save_bundle(bundle: ModelBundle, path: str | Path) -> Path:
    """Сохраняет модель и рядом — карточку версии."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(bundle.to_dict(), ensure_ascii=False), encoding="utf-8")

    card = target.with_suffix(".json.card.md")
    lines = [
        f"# Карточка модели {bundle.version}",
        "",
        f"- обучена: {bundle.trained_at}",
        f"- признаков: {len(bundle.feature_names)}",
        f"- деревьев в ансамбле: {bundle.classifier.n_estimators}",
        "",
        "## Метрики",
        "",
    ]
    for key, value in bundle.metrics.items():
        lines.append(f"- {key}: {value}")
    card.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def load_bundle(path: str | Path) -> ModelBundle:
    """Загружает модель из JSON."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return ModelBundle.from_dict(payload)


def new_version() -> str:
    """Формирует метку версии по времени обучения."""

    return datetime.now(tz=timezone.utc).strftime("%Y.%m.%d-%H%M")
