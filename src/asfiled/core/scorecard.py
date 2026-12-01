"""Scale, errors, conformal offsets and grouped tables (SPEC 24 and 25)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np

MIN_GROUP = 30
"""Smaller groups show their size and no statistic (SC-4)."""


class InsufficientHistory(ValueError):
    """No usable scale: too few seasonal differences, or hardly any change."""


def seasonal_scale(
    y: Sequence[float], m: int = 4, max_diffs: int = 16, min_diffs: int = 8
) -> float:
    """Mean absolute change over m quarters, over the last max_diffs changes."""
    values = np.array(y, dtype=float)
    diffs = np.abs(values[m:] - values[:-m])[-max_diffs:]
    if len(diffs) < min_diffs:
        raise InsufficientHistory(f"{len(diffs)} seasonal differences, {min_diffs} are needed")
    scale = float(diffs.mean())
    if not scale > 0.001 * float(np.abs(values).mean()):
        raise InsufficientHistory(f"scale {scale} is too small for the values")
    return scale


def _columns(*parts: Any) -> list[np.ndarray]:
    """Equally long finite float columns; a single number fits any length."""
    columns = [np.asarray(part, dtype=float) for part in parts]
    lengths = {column.size for column in columns if column.ndim}
    if len(lengths) > 1 or any(column.ndim > 1 for column in columns):
        raise ValueError(f"columns of different lengths: {sorted(lengths)}")
    if 0 in lengths:
        raise ValueError("no rows")
    if not all(np.isfinite(column).all() for column in columns):
        raise ValueError("a value is missing or not finite")
    return list(np.broadcast_arrays(*(np.atleast_1d(column) for column in columns)))


def scaled_errors(actual: Any, forecast: Any, scale: Any) -> np.ndarray:
    """|actual - forecast| / scale."""
    a, f, s = _columns(actual, forecast, scale)
    if (s <= 0).any():
        raise ValueError("a scale is zero or negative")
    return np.abs(a - f) / s


def mase(q: Any) -> float:
    """Mean of scaled errors."""
    return float(_columns(q)[0].mean())


def relative_error(actual: Any, forecast: Any, last_year: Any) -> np.ndarray:
    """|actual - forecast| in percent of the same quarter last year."""
    a, f, base = _columns(actual, forecast, last_year)
    if (base <= 0).any():
        raise ValueError("the same quarter last year is zero or negative")
    return 100 * np.abs(a - f) / base


def win_rate(q_model: Any, q_base: Any) -> float:
    """Share of rows where the model's error is smaller; a tie counts one half."""
    model, base = _columns(q_model, q_base)
    return float(np.where(model < base, 1.0, np.where(model == base, 0.5, 0.0)).mean())


def conformal_offsets(
    residuals: np.ndarray, level: float = 0.80, min_n: int = 200
) -> tuple[float, float]:
    """Lower and upper offset of a split conformal interval, one tail at a time.

    The ranks are computed in exact fractions (IV-1).
    """
    ordered = np.sort(np.asarray(residuals, dtype=float).ravel())
    n = len(ordered)
    if np.isnan(ordered).any():
        raise ValueError("a residual is missing")
    tail = (1 - Fraction(str(level))) / 2
    lower, upper = math.floor(tail * (n + 1)), math.ceil((1 - tail) * (n + 1))
    if n < min_n or lower < 1 or upper > n:
        raise ValueError(f"{n} residuals are too few for level {level} and min_n {min_n}")
    return float(ordered[lower - 1]), float(ordered[upper - 1])


def conformal_interval(
    forecast: float, scale: float, offsets: tuple[float, float]
) -> tuple[float, float]:
    """The interval of a new forecast; revenue is not below zero."""
    return max(0.0, forecast + scale * offsets[0]), forecast + scale * offsets[1]


def coverage(actual: Any, lo: Any, hi: Any) -> float:
    """Share of actual values in [lo, hi]; both ends are inside."""
    a, low, high = _columns(actual, lo, hi)
    return float(((low <= a) & (a <= high)).mean())


def group_table(rows: Sequence[Mapping[str, Any]], by: str) -> list[dict[str, Any]]:
    """Counts and statistics per value of `by`, and per model if the rows name one.

    A row has `by`, `cik` and `scaled_error`, and may have `model` and `covered` (true or false).
    """
    groups: dict[tuple, list[Mapping[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row[by], row.get("model")), []).append(row)
    table = []
    for (value, model), members in groups.items():
        line: dict[str, Any] = {by: value, "model": model, "rows": len(members)}
        line["companies"] = len({row["cik"] for row in members})
        errors = [row["scaled_error"] for row in members]
        inside = [row["covered"] for row in members if row.get("covered") is not None]
        enough = len(members) >= MIN_GROUP
        line["mase"] = mase(errors) if enough else None
        line["median_scaled_error"] = float(np.median(errors)) if enough else None
        line["intervals"] = len(inside)
        line["coverage"] = float(np.mean(inside)) if len(inside) >= MIN_GROUP else None
        table.append(line)
    return table
