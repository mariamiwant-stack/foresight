"""Случайный лес на чистом Python (бэггинг над решающими деревьями)."""

from __future__ import annotations

import random
from typing import Sequence

from .tree import DecisionTree


class RandomForestClassifier:
    """Ансамбль деревьев с усреднением вероятностей.

    Параметры подобраны под задачу диагностики робота: 120 деревьев глубиной
    до 10 уровней, по пять объектов в листе (см. отчёт по НИР, раздел 1.2).
    """

    def __init__(
        self,
        n_estimators: int = 120,
        max_depth: int = 10,
        min_samples_split: int = 10,
        min_samples_leaf: int = 5,
        max_features: int | None = None,
        seed: int = 42,
    ) -> None:
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.seed = seed
        self.trees: list[DecisionTree] = []

    def fit(self, X: Sequence[Sequence[float]], y: Sequence[float]) -> "RandomForestClassifier":
        rng = random.Random(self.seed)
        n = len(X)
        self.trees = []
        for _ in range(self.n_estimators):
            indices = [rng.randrange(n) for _ in range(n)]
            Xb = [X[i] for i in indices]
            yb = [y[i] for i in indices]
            tree = DecisionTree(
                max_depth=self.max_depth,
                min_samples_split=self.min_samples_split,
                min_samples_leaf=self.min_samples_leaf,
                max_features=self.max_features,
                rng=rng,
            ).fit(Xb, yb)
            self.trees.append(tree)
        return self

    def predict_proba(self, X: Sequence[Sequence[float]]) -> list[float]:
        if not self.trees:
            raise RuntimeError("лес не обучен")
        result = []
        for x in X:
            result.append(sum(t.predict_one(x) for t in self.trees) / len(self.trees))
        return result

    def predict(self, X: Sequence[Sequence[float]], threshold: float = 0.5) -> list[int]:
        return [1 if p >= threshold else 0 for p in self.predict_proba(X)]

    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict:
        return {
            "n_estimators": self.n_estimators,
            "max_depth": self.max_depth,
            "min_samples_split": self.min_samples_split,
            "min_samples_leaf": self.min_samples_leaf,
            "seed": self.seed,
            "trees": [t.to_dict() for t in self.trees],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "RandomForestClassifier":
        forest = cls(
            n_estimators=payload.get("n_estimators", len(payload.get("trees", []))),
            max_depth=payload.get("max_depth", 10),
            min_samples_split=payload.get("min_samples_split", 10),
            min_samples_leaf=payload.get("min_samples_leaf", 5),
            seed=payload.get("seed", 42),
        )
        forest.trees = [DecisionTree.from_dict(t) for t in payload.get("trees", [])]
        return forest
