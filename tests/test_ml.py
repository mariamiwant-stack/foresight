"""Тесты ансамбля деревьев и регрессора ресурса."""

from __future__ import annotations

import random

from predictbot.ml.forest import RandomForestClassifier
from predictbot.ml.rul import GradientBoostingRegressor
from predictbot.ml.tree import DecisionTree


def _separable(n: int = 200, seed: int = 3):
    rng = random.Random(seed)
    X, y = [], []
    for _ in range(n):
        label = rng.random() < 0.5
        if label:
            X.append([rng.gauss(3.0, 0.4), rng.gauss(3.0, 0.4)])
        else:
            X.append([rng.gauss(0.0, 0.4), rng.gauss(0.0, 0.4)])
        y.append(1 if label else 0)
    return X, y


def test_tree_fits_separable_data():
    X, y = _separable(120)
    tree = DecisionTree(max_depth=6, min_samples_split=5, min_samples_leaf=2, rng=random.Random(1))
    tree.fit(X, y)
    accuracy = sum(1 for xi, yi in zip(X, y) if (tree.predict_one(xi) >= 0.5) == bool(yi)) / len(y)
    assert accuracy > 0.9


def test_forest_probabilities_and_serialization():
    X, y = _separable(160)
    forest = RandomForestClassifier(n_estimators=12, max_depth=6, seed=5).fit(X, y)
    probs = forest.predict_proba(X[:20])
    assert all(0.0 <= p <= 1.0 for p in probs)
    restored = RandomForestClassifier.from_dict(forest.to_dict())
    assert restored.predict_proba(X[:5]) == pytest_approx(probs[:5])


def pytest_approx(values):
    from pytest import approx

    return approx(values, abs=1e-9)


def test_gradient_boosting_regression_quality():
    rng = random.Random(11)
    X = [[rng.uniform(0, 1)] for _ in range(200)]
    y = [10 + 40 * x[0] for x in X]
    model = GradientBoostingRegressor(n_estimators=40, learning_rate=0.1).fit(X, y)
    preds = model.predict(X)
    mae = sum(abs(a - b) for a, b in zip(preds, y)) / len(y)
    assert mae < 5.0
    assert model.predict([[0.0]])[0] >= 0


def test_regressor_serialization_roundtrip():
    rng = random.Random(4)
    X = [[rng.uniform(0, 2)] for _ in range(80)]
    y = [5 * x[0] for x in X]
    model = GradientBoostingRegressor(n_estimators=10).fit(X, y)
    restored = GradientBoostingRegressor.from_dict(model.to_dict())
    assert abs(model.predict([[1.0]])[0] - restored.predict([[1.0]])[0]) < 1e-6
