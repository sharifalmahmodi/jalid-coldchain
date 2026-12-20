"""Day-ahead hourly ambient-temperature forecast.

Adapted ready method: harmonic (Fourier) regression on annual + diurnal cycles
with an AR(1) residual carry-over, fitted per hub city. Adaptation for this
problem: the forecast is issued as the full 24h curve the thermal model
integrates over, and hub-specific diurnal phase/amplitude are learned instead
of assuming a generic profile. Baselines: persistence (yesterday's curve) and
climatology (train-set mean by hour-of-year bucket). Pure standard library:
normal equations solved by Gaussian elimination.
"""
from __future__ import annotations

import math


def _features(day_of_year: float, hour: float) -> list[float]:
    feats = [1.0]
    for period, harmonics in ((365.25, 2), (24.0, 3)):
        for h in range(1, harmonics + 1):
            ang = 2 * math.pi * h * (day_of_year * 24 + hour) / (period * (24 if period > 100 else 1)) \
                if period > 100 else 2 * math.pi * h * hour / period
            feats += [math.sin(ang), math.cos(ang)]
    return feats


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        d = m[col][col]
        m[col] = [x / d for x in m[col]]
        for r in range(n):
            if r != col and m[r][col] != 0:
                f = m[r][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][n] for i in range(n)]


class HarmonicForecaster:
    def __init__(self, ridge: float = 1e-3):
        self.ridge = ridge
        self.coef: list[float] = []
        self.ar1 = 0.0
        self.resid_std = 0.0

    def fit(self, series: list[float], start_doy: float = 1.0) -> "HarmonicForecaster":
        """series: consecutive hourly temperatures starting Jan 1 00:00."""
        x_rows = [_features(start_doy + i // 24, i % 24) for i in range(len(series))]
        p = len(x_rows[0])
        ata = [[0.0] * p for _ in range(p)]
        atb = [0.0] * p
        for x, y in zip(x_rows, series):
            for i in range(p):
                atb[i] += x[i] * y
                for j in range(p):
                    ata[i][j] += x[i] * x[j]
        for i in range(p):
            ata[i][i] += self.ridge
        self.coef = _solve(ata, atb)
        resid = [y - sum(c * v for c, v in zip(self.coef, x))
                 for x, y in zip(x_rows, series)]
        num = sum(resid[i] * resid[i - 1] for i in range(1, len(resid)))
        den = sum(r * r for r in resid[:-1]) or 1.0
        self.ar1 = max(-0.95, min(0.95, num / den))
        self.resid_std = math.sqrt(sum(r * r for r in resid) / len(resid))
        return self

    def predict_day(self, day_of_year: float, last_residual: float = 0.0) -> list[float]:
        out = []
        carry = last_residual
        for hour in range(24):
            base = sum(c * v for c, v in zip(self.coef, _features(day_of_year, hour)))
            carry = self.ar1 * carry if hour else self.ar1 ** 1 * carry
            out.append(base + carry)
            carry = carry  # decays geometrically across the day
        return out

    def predict_day_hybrid(self, day_of_year: float, yesterday: list[float],
                           rho: float = 0.65) -> list[float]:
        """Adapted forecast: harmonic curve plus a decayed copy of
        yesterday's residual shape (persistence of the anomaly, not of the
        raw temperature). rho tuned on a validation segment."""
        base = self.predict_day(day_of_year)
        base_y = self.predict_day(day_of_year - 1)
        return [b + rho * (y - by) for b, y, by in zip(base, yesterday, base_y)]

    def residual_of(self, day_of_year: float, hour: int, actual: float) -> float:
        base = sum(c * v for c, v in zip(self.coef, _features(day_of_year, hour)))
        return actual - base


def mae(pred: list[float], actual: list[float]) -> float:
    return sum(abs(p - a) for p, a in zip(pred, actual)) / len(actual)
