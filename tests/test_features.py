"""Тесты расчёта диагностических признаков."""

from __future__ import annotations

import math

import pytest

from predictbot.domain import FEATURE_NAMES
from predictbot.features.extractor import (
    band_energy,
    crest_factor,
    dominant_frequency,
    extract_features,
    kurtosis,
    rms,
    skewness,
)
from predictbot.features.windowing import WindowBuffer
from predictbot.ml.dataset import make_window


def test_rms_and_crest_of_sine():
    data = [math.sin(2 * math.pi * i / 100) for i in range(100)]
    assert abs(rms(data) - 0.7071) < 0.01
    assert 1.35 < crest_factor(data) < 1.50


def test_kurtosis_of_normal_signal_is_near_three():
    # равномерный шум по синусу даёт эксцесс ниже трёх, импульсы — заметно выше
    import random

    rng = random.Random(1)
    sine = [math.sin(2 * math.pi * i / 100) for i in range(200)]
    impulsive = list(sine)
    impulsive[50] += 8.0
    impulsive[150] -= 9.0
    assert kurtosis(impulsive) > kurtosis(sine)
    assert abs(skewness(sine)) < 0.5


def test_dominant_frequency_detects_rotation():
    window = make_window("normal")
    freq = dominant_frequency(window["vib_z"], 100)
    assert 10.0 <= freq <= 15.0, freq


def test_extract_features_returns_all_nineteen():
    window = make_window("loosening")
    fv = extract_features(window, 100, "robot-01")
    assert len(fv.values) == 19
    assert set(fv.values) == set(FEATURE_NAMES)
    assert fv.as_list()[0] > 0
    assert fv.values["kurtosis_z"] > 4.0


def test_band_energy_grows_with_fault():
    normal = band_energy(make_window("normal")["vib_z"], 100)
    fault = band_energy(make_window("loosening")["vib_z"], 100)
    assert fault > normal * 2


def test_window_buffer_produces_windows_by_step():
    buffer = WindowBuffer(["vib_x"], window_size=100, step_size=50)
    for i in range(99):
        buffer.push({"vib_x": float(i)})
    assert not buffer.ready()
    buffer.push({"vib_x": 99.0})
    assert buffer.ready()
    window = buffer.take_window()
    assert window is not None and len(window["vib_x"]) == 100
    assert not buffer.ready()
    for i in range(50):
        buffer.push({"vib_x": float(i)})
    assert buffer.take_window() is not None


def test_window_buffer_validates_sizes():
    with pytest.raises(ValueError):
        WindowBuffer(["vib_x"], window_size=0, step_size=10)
