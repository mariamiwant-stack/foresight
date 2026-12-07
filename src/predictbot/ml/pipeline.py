"""Обучение и оценка моделей диагностики."""

from __future__ import annotations

import random
from dataclasses import dataclass

from .dataset import Dataset, augment, build_dataset
from .forest import RandomForestClassifier
from .registry import ModelBundle, new_version
from .rul import GradientBoostingRegressor


@dataclass
class Metrics:
    """Метрики качества классификации и регрессии."""

    accuracy: float
    precision: float
    recall: float
    f1: float
    rul_mae: float
    support: int

    def as_dict(self) -> dict[str, float]:
        return {
            "accuracy": round(self.accuracy, 4),
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "rul_mae": round(self.rul_mae, 3),
            "support": float(self.support),
        }


def split(dataset: Dataset, test_ratio: float = 0.3, seed: int = 13) -> tuple[Dataset, Dataset]:
    """Делит выборку стратифицированно по классам."""

    rng = random.Random(seed)
    by_class: dict[int, list[int]] = {}
    for i, label in enumerate(dataset.y):
        by_class.setdefault(label, []).append(i)

    train_idx: list[int] = []
    test_idx: list[int] = []
    for _, indices in by_class.items():
        rng.shuffle(indices)
        cut = max(1, int(len(indices) * (1 - test_ratio)))
        train_idx.extend(indices[:cut])
        test_idx.extend(indices[cut:])

    def subset(idx: list[int]) -> Dataset:
        return Dataset(
            X=[dataset.X[i] for i in idx],
            y=[dataset.y[i] for i in idx],
            rul=[dataset.rul[i] for i in idx],
            states=[dataset.states[i] for i in idx],
        )

    return subset(train_idx), subset(test_idx)


def evaluate(bundle: ModelBundle, dataset: Dataset, threshold: float = 0.5) -> Metrics:
    """Считает accuracy/precision/recall/F1 и MAE прогноза ресурса."""

    probs = bundle.classifier.predict_proba(dataset.X)
    preds = [1 if p >= threshold else 0 for p in probs]
    tp = sum(1 for p, t in zip(preds, dataset.y) if p == 1 and t == 1)
    fp = sum(1 for p, t in zip(preds, dataset.y) if p == 1 and t == 0)
    fn = sum(1 for p, t in zip(preds, dataset.y) if p == 0 and t == 1)
    tn = sum(1 for p, t in zip(preds, dataset.y) if p == 0 and t == 0)
    total = len(dataset)

    accuracy = (tp + tn) / total if total else 0.0
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    rul_pred = bundle.rul_model.predict(dataset.X)
    mae = sum(abs(a - b) for a, b in zip(rul_pred, dataset.rul)) / total if total else 0.0

    return Metrics(accuracy, precision, recall, f1, mae, total)


def train_model(
    per_state: int = 220,
    n_estimators: int = 60,
    seed: int = 42,
    augment_copies: int = 1,
) -> tuple[ModelBundle, Metrics]:
    """Обучает ансамбль и регрессор ресурса на синтетической выборке."""

    dataset = build_dataset(per_state=per_state, seed=seed)
    if augment_copies:
        dataset = augment(dataset, copies=augment_copies, seed=seed + 1)
    train, test = split(dataset, test_ratio=0.3, seed=seed)

    classifier = RandomForestClassifier(n_estimators=n_estimators, seed=seed)
    classifier.fit(train.X, train.y)

    rul_model = GradientBoostingRegressor(seed=seed)
    rul_model.fit(train.X, train.rul)

    bundle = ModelBundle(
        version=new_version(),
        trained_at=__import__("datetime").datetime.now(tz=__import__("datetime").timezone.utc).isoformat(),
        classifier=classifier,
        rul_model=rul_model,
    )
    metrics = evaluate(bundle, test)
    bundle.metrics = metrics.as_dict()
    return bundle, metrics
