"""One-line forecasts and the Foster model (SPEC 20).

`y` holds consecutive discrete quarters, oldest first. The forecast is for the next quarter.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def _check(y: Sequence[float], least: int) -> None:
    if len(y) < least:
        raise ValueError(f"{least} quarters are needed, {len(y)} are given")


def last_year(y: Sequence[float]) -> float:
    """The same quarter one year before the target."""
    _check(y, 4)
    return float(y[-4])


def last_year_growth(y: Sequence[float], lo: float = 0.5, hi: float = 2.0) -> float:
    """The same quarter last year times the latest yearly growth, limited to [lo, hi]."""
    _check(y, 5)
    if y[-5] <= 0:
        return last_year(y)
    growth = float(y[-1]) / float(y[-5])
    return last_year(y) * min(max(growth, lo), hi)


def foster_ar1(
    y: Sequence[float], window: int = 20, min_pairs: int = 10, phi_cap: float = 0.9
) -> tuple[float, float, float]:
    """Forecast, phi and delta of an AR(1) on seasonal differences (Foster 1977)."""
    base = last_year(y)
    recent = np.array(y[-window:], dtype=float)
    d = recent[4:] - recent[:-4]
    before, after = d[:-1], d[1:]
    if len(before) < min_pairs or np.ptp(before) == 0:
        return base, 0.0, 0.0
    centred = before - before.mean()
    slope = float(centred @ (after - after.mean()) / (centred @ centred))
    phi = min(max(slope, -phi_cap), phi_cap)
    delta = float(after.mean() - phi * before.mean())
    return base + phi * float(d[-1]) + delta, phi, delta
