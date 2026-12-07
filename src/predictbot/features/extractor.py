"""Расчёт диагностических признаков телеметрии.

Из окна длительностью 1 с вычисляются 19 признаков:

* 4 временных характеристики (RMS, пик-фактор, эксцесс, асимметрия)
  по каждой из трёх осей вибрации — 12 значений;
* доминирующая частота и энергия в полосе — 2 значения;
* RMS и среднее значение тока — 2 значения;
* средние температуры двигателя и редуктора, скорость нарастания
  температуры — 3 значения.

Реализация не зависит от numpy: спектр считается методом Гёрцеля,
что даёт линейную сложность по длине окна и позволяет запускать расчёт
на одноплатном контроллере.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

from ..domain import FEATURE_NAMES, FeatureVector, Quality
from .windowing import WindowBuffer

EPS = 1e-9


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def rms(xs: Sequence[float]) -> float:
    """Среднеквадратичное значение сигнала."""

    if not xs:
        return 0.0
    return math.sqrt(sum(x * x for x in xs) / len(xs))


def crest_factor(xs: Sequence[float]) -> float:
    """Отношение пиковой амплитуды к RMS."""

    level = rms(xs)
    if level < EPS:
        return 0.0
    return max(abs(x) for x in xs) / level


def kurtosis(xs: Sequence[float]) -> float:
    """Эксцесс (четвёртый нормированный момент)."""

    n = len(xs)
    if n < 4:
        return 0.0
    mu = _mean(xs)
    var = sum((x - mu) ** 2 for x in xs) / n
    if var < EPS:
        return 0.0
    m4 = sum((x - mu) ** 4 for x in xs) / n
    return m4 / (var * var)


def skewness(xs: Sequence[float]) -> float:
    """Асимметрия (третий нормированный момент)."""

    n = len(xs)
    if n < 3:
        return 0.0
    mu = _mean(xs)
    var = sum((x - mu) ** 2 for x in xs) / n
    if var < EPS:
        return 0.0
    sigma = math.sqrt(var)
    m3 = sum((x - mu) ** 3 for x in xs) / n
    return m3 / (sigma ** 3)


def goertzel_magnitude(xs: Sequence[float], freq: float, rate: int) -> float:
    """Амплитуда одной частотной составляющей (алгоритм Гёрцеля)."""

    n = len(xs)
    if n == 0:
        return 0.0
    k = 2.0 * math.pi * freq / rate
    coeff = 2.0 * math.cos(k)
    s0 = s1 = s2 = 0.0
    for x in xs:
        s0 = x + coeff * s1 - s2
        s2, s1 = s1, s0
    power = s1 * s1 + s2 * s2 - coeff * s1 * s2
    return math.sqrt(max(power, 0.0)) * 2.0 / n


def spectrum_magnitude(
    xs: Sequence[float], rate: int, f_min: float = 1.0, f_max: float | None = None,
    bins: int = 48,
) -> list[tuple[float, float]]:
    """Спектр сигнала в заданной полосе: список пар (частота, амплитуда)."""

    nyquist = rate / 2.0
    f_max = min(f_max or nyquist, nyquist)
    if f_max <= f_min:
        return []
    step = (f_max - f_min) / max(1, bins - 1)
    return [(f_min + i * step, goertzel_magnitude(xs, f_min + i * step, rate)) for i in range(bins)]


def band_energy(xs: Sequence[float], rate: int, f_min: float = 1.0, f_max: float | None = None) -> float:
    """Интегральная энергия спектра в полосе."""

    spec = spectrum_magnitude(xs, rate, f_min, f_max)
    return sum(amp * amp for _, amp in spec)


def dominant_frequency(xs: Sequence[float], rate: int, f_min: float = 1.0, f_max: float | None = None) -> float:
    """Частота с максимальной амплитудой в полосе."""

    spec = spectrum_magnitude(xs, rate, f_min, f_max)
    if not spec:
        return 0.0
    return max(spec, key=lambda item: item[1])[0]


def extract_features(
    window: dict[str, list[float]],
    rate: int,
    equipment_code: str,
    previous_temp: float | None = None,
    window_seconds: float = 1.0,
) -> FeatureVector:
    """Преобразует окно отсчётов в вектор из 19 диагностических признаков.

    Ожидаемые каналы: ``vib_x``, ``vib_y``, ``vib_z``, ``current``,
    ``temp_motor``, ``temp_gear``.
    """

    from ..domain import utcnow  # локальный импорт, чтобы избежать цикла

    vib_x = window.get("vib_x", [])
    vib_y = window.get("vib_y", [])
    vib_z = window.get("vib_z", [])
    current = window.get("current", [])
    temp_motor = window.get("temp_motor", [])
    temp_gear = window.get("temp_gear", [])

    values: dict[str, float] = {}
    for axis, data in (("x", vib_x), ("y", vib_y), ("z", vib_z)):
        values[f"rms_{axis}"] = round(rms(data), 6)
        values[f"crest_{axis}"] = round(crest_factor(data), 6)
        values[f"kurtosis_{axis}"] = round(kurtosis(data), 6)
        values[f"skew_{axis}"] = round(skewness(data), 6)

    values["dominant_freq"] = round(dominant_frequency(vib_z or vib_x, rate), 3)
    values["band_energy"] = round(band_energy(vib_z or vib_x, rate), 6)

    values["rms_current"] = round(rms(current), 6)
    values["mean_current"] = round(_mean(current), 6)

    motor_mean = _mean(temp_motor)
    gear_mean = _mean(temp_gear)
    values["temp_motor_mean"] = round(motor_mean, 3)
    values["temp_gear_mean"] = round(gear_mean, 3)
    values["temp_rise_rate"] = round(motor_mean - previous_temp, 3) if previous_temp is not None else 0.0

    filled = sum(1 for name in FEATURE_NAMES if name in values)
    quality = Quality.GOOD if filled == len(FEATURE_NAMES) else Quality.UNCERTAIN

    return FeatureVector(
        equipment_code=equipment_code,
        ts=utcnow(),
        values=values,
        quality=quality,
        missing_ratio=0.0 if window_seconds <= 0 else 0.0,
    )


def features_from_windows(
    buffer: WindowBuffer, rate: int, equipment_code: str,
) -> Iterable[FeatureVector]:
    """Генератор признаков по мере готовности окон."""

    previous_temp: float | None = None
    while True:
        window = buffer.take_window()
        if window is None:
            break
        fv = extract_features(window, rate, equipment_code, previous_temp)
        previous_temp = fv.values.get("temp_motor_mean")
        yield fv
