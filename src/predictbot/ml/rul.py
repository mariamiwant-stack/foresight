"""Оценка остаточного ресурса (RUL) градиентным бустингом.

Модель надстраивается над невязками ансамбля неглубоких деревьев, что даёт
устойчивый прогноз на малых выборках и не требует внешних библиотек.
"""

from __future__ import annotations

from typing import Sequence

from .tree import DecisionTree


class GradientBoostingRegressor:
    """Градиентный бустинг над деревьями глубины 2."""

    def __init__(
        self,
        n_estimators: int = 60,
        learning_rate: float = 0.08,
        max_depth: int = 2,
        min_samples_leaf: int = 8,
        seed: int = 42,
    ) -> None:
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.seed = seed
        self.base: float = 0.0
        self.trees: list[DecisionTree] = []

    # ------------------------------------------------------------------ #
    def fit(self, X: Sequence[Sequence[float]], y: Sequence[float]) -> "GradientBoostingRegressor":
        if not y:
            raise ValueError("пустая обучающая выборка")
        self.base = sum(y) / len(y)
        prediction = [self.base] * len(y)
        self.trees = []

        for _ in range(self.n_estimators):
            residuals = [yi - pi for yi, pi in zip(y, prediction)]
            tree = DecisionTree(
                max_depth=self.max_depth,
                min_samples_split=self.min_samples_leaf * 2,
                min_samples_leaf=self.min_samples_leaf,
                task="regression",
            ).fit(X, residuals)
            step = [tree.predict_one(x) for x in X]
            prediction = [p + self.learning_rate * s for p, s in zip(prediction, step)]
            self.trees.append(tree)
        return self

    def predict(self, X: Sequence[Sequence[float]]) -> list[float]:
        out = []
        for x in X:
            value = self.base
            for tree in self.trees:
                value += self.learning_rate * tree.predict_one(x)
            out.append(max(0.0, value))
        return out

    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict:
        return {
            "n_estimators": self.n_estimators,
            "learning_rate": self.learning_rate,
            "max_depth": self.max_depth,
            "min_samples_leaf": self.min_samples_leaf,
            "seed": self.seed,
            "base": self.base,
            "trees": [t.to_dict() for t in self.trees],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "GradientBoostingRegressor":
        model = cls(
            n_estimators=payload.get("n_estimators", len(payload.get("trees", []))),
            learning_rate=payload.get("learning_rate", 0.08),
            max_depth=payload.get("max_depth", 2),
            min_samples_leaf=payload.get("min_samples_leaf", 8),
            seed=payload.get("seed", 42),
        )
        model.base = payload.get("base", 0.0)
        model.trees = [DecisionTree.from_dict(t) for t in payload.get("trees", [])]
        return model
