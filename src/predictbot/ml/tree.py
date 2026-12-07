"""Решающее дерево классификации и регрессии (CART) на чистом Python.

Реализация намеренно свободна от numpy и scikit-learn: модель обучается
и применяется на том же одноплатном контроллере, где работает сбор данных,
а также в закрытых контурах предприятия, куда нельзя ставить тяжёлые
зависимости.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Sequence


def _gini(counts: Sequence[int], total: int) -> float:
    if total == 0:
        return 0.0
    return 1.0 - sum((c / total) ** 2 for c in counts)


def _variance(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    mu = sum(values) / len(values)
    return sum((v - mu) ** 2 for v in values) / len(values)


@dataclass
class Node:
    """Узел дерева: либо лист, либо правило разбиения."""

    feature: int | None = None
    threshold: float | None = None
    left: "Node | None" = None
    right: "Node | None" = None
    proba: float | None = None
    value: float | None = None

    @property
    def is_leaf(self) -> bool:
        return self.feature is None


class DecisionTree:
    """Дерево с поддержкой классификации и регрессии."""

    def __init__(
        self,
        max_depth: int = 10,
        min_samples_split: int = 10,
        min_samples_leaf: int = 3,
        max_features: int | None = None,
        n_thresholds: int = 12,
        task: str = "classification",
        rng: random.Random | None = None,
    ) -> None:
        if task not in {"classification", "regression"}:
            raise ValueError("task должен быть classification или regression")
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.n_thresholds = n_thresholds
        self.task = task
        self.rng = rng or random.Random(0)
        self.root: Node | None = None

    # ------------------------------------------------------------------ #
    def fit(self, X: Sequence[Sequence[float]], y: Sequence[float]) -> "DecisionTree":
        idx = list(range(len(X)))
        self.root = self._build(X, y, idx, depth=0)
        return self

    def _build(self, X, y, idx: list[int], depth: int) -> Node:
        labels = [y[i] for i in idx]
        if self.task == "classification":
            positives = sum(1 for v in labels if v >= 0.5)
            leaf = Node(proba=positives / len(labels) if labels else 0.0)
        else:
            leaf = Node(value=sum(labels) / len(labels) if labels else 0.0)

        if (
            depth >= self.max_depth
            or len(idx) < self.min_samples_split
            or len(set(labels)) <= 1
        ):
            return leaf

        split = self._best_split(X, y, idx)
        if split is None:
            return leaf
        feature, threshold = split
        left_idx = [i for i in idx if X[i][feature] <= threshold]
        right_idx = [i for i in idx if X[i][feature] > threshold]
        if len(left_idx) < self.min_samples_leaf or len(right_idx) < self.min_samples_leaf:
            return leaf
        return Node(
            feature=feature,
            threshold=threshold,
            left=self._build(X, y, left_idx, depth + 1),
            right=self._build(X, y, right_idx, depth + 1),
        )

    def _best_split(self, X, y, idx: list[int]) -> tuple[int, float] | None:
        n_features = len(X[0]) if X else 0
        if n_features == 0:
            return None
        k = self.max_features or max(1, int(n_features ** 0.5))
        features = self.rng.sample(range(n_features), min(k, n_features))

        best_gain = 0.0
        best: tuple[int, float] | None = None

        total = len(idx)
        base = self._impurity(y, idx)

        for feature in features:
            values = sorted(X[i][feature] for i in idx)
            if values[0] == values[-1]:
                continue
            step = max(1, len(values) // (self.n_thresholds + 1))
            candidates = sorted({values[j] for j in range(step, len(values), step)})
            for thr in candidates:
                left_idx = [i for i in idx if X[i][feature] <= thr]
                if len(left_idx) < self.min_samples_leaf or total - len(left_idx) < self.min_samples_leaf:
                    continue
                right_idx = [i for i in idx if X[i][feature] > thr]
                imp = (
                    len(left_idx) / total * self._impurity(y, left_idx)
                    + len(right_idx) / total * self._impurity(y, right_idx)
                )
                gain = base - imp
                if gain > best_gain:
                    best_gain = gain
                    best = (feature, thr)
        return best

    def _impurity(self, y, idx: list[int]) -> float:
        if self.task == "classification":
            positives = sum(1 for i in idx if y[i] >= 0.5)
            return _gini([len(idx) - positives, positives], len(idx))
        return _variance([y[i] for i in idx])

    # ------------------------------------------------------------------ #
    def predict_one(self, x: Sequence[float]) -> float:
        node = self.root
        if node is None:
            raise RuntimeError("дерево не обучено")
        while not node.is_leaf:
            node = node.left if x[node.feature] <= node.threshold else node.right  # type: ignore[index]
        return node.proba if self.task == "classification" else node.value  # type: ignore[return-value]

    def predict(self, X: Sequence[Sequence[float]]) -> list[float]:
        return [self.predict_one(x) for x in X]

    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict:
        return {"task": self.task, "root": self._node_to_dict(self.root)}

    def _node_to_dict(self, node: Node | None) -> dict | None:
        if node is None:
            return None
        if node.is_leaf:
            return {"proba": node.proba, "value": node.value}
        return {
            "feature": node.feature,
            "threshold": node.threshold,
            "left": self._node_to_dict(node.left),
            "right": self._node_to_dict(node.right),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "DecisionTree":
        tree = cls(task=payload.get("task", "classification"))
        tree.root = cls._node_from_dict(payload.get("root"))
        return tree

    @classmethod
    def _node_from_dict(cls, payload: dict | None) -> Node | None:
        if payload is None:
            return None
        if payload.get("feature") is None:
            return Node(proba=payload.get("proba"), value=payload.get("value"))
        return Node(
            feature=payload["feature"],
            threshold=payload["threshold"],
            left=cls._node_from_dict(payload.get("left")),
            right=cls._node_from_dict(payload.get("right")),
        )
