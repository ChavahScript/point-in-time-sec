"""Pigeonhole bootstrap over origins and companies (SPEC 26)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

COMPANIES_ONLY = "company sampling only; a shared shock of that quarter is not covered"


@dataclass(frozen=True)
class BootResult:
    """Plain mean, 95% interval, and what went into it."""

    point: float
    lo: float
    hi: float
    n_origins: int
    n_companies: int
    n_cells: int
    n_discarded: int


def weighted_mean(delta: np.ndarray, origins: np.ndarray, companies: np.ndarray) -> float:
    """Mean over known cells; weight = draws of the origin times draws of the company.

    NaN if no known cell was drawn.
    """
    known = ~np.isnan(delta)
    return _mean(known.astype(float), np.where(known, delta, 0.0), origins, companies)


def _mean(
    known: np.ndarray, filled: np.ndarray, origins: np.ndarray, companies: np.ndarray
) -> float:
    by_origin = np.bincount(origins, minlength=known.shape[0]).astype(float)
    by_company = np.bincount(companies, minlength=known.shape[1]).astype(float)
    total = by_origin @ known @ by_company
    return float(by_origin @ filled @ by_company / total) if total else float("nan")


def resample(
    delta: np.ndarray,
    n_boot: int,
    seed: int,
    draw_origins: Callable[[np.random.Generator], np.ndarray],
) -> BootResult:
    """n_boot draws; in each one origins first, then companies (BS-3)."""
    cells = np.asarray(delta, dtype=float)
    if cells.ndim != 2 or np.isinf(cells).any() or np.isnan(cells).all():
        raise ValueError("delta must be a table with at least one known, finite cell")
    known = ~np.isnan(cells)
    weights, filled = known.astype(float), np.where(known, cells, 0.0)
    rng = np.random.Generator(np.random.PCG64(seed))
    n_companies = cells.shape[1]
    draws = []
    for _ in range(n_boot):
        origins = draw_origins(rng)
        companies = rng.integers(0, n_companies, size=n_companies)
        draws.append(_mean(weights, filled, origins, companies))
    kept = np.array([value for value in draws if not np.isnan(value)])
    if not len(kept):
        raise ValueError("every draw had total weight zero")
    lo, hi = np.percentile(kept, [2.5, 97.5])
    return BootResult(
        point=float(cells[known].mean()),
        lo=float(lo),
        hi=float(hi),
        n_origins=cells.shape[0],
        n_companies=n_companies,
        n_cells=int(known.sum()),
        n_discarded=n_boot - len(kept),
    )


def two_way(delta: np.ndarray, n_boot: int = 2000, seed: int = 20270110) -> BootResult:
    """Origins and companies are both drawn with replacement."""
    n = np.shape(delta)[0]
    return resample(delta, n_boot, seed, lambda rng: rng.integers(0, n, size=n))


def one_way_companies(delta: np.ndarray, n_boot: int = 2000, seed: int = 20270110) -> BootResult:
    """Only companies are drawn (BS-6); label the result with COMPANIES_ONLY."""
    every = np.arange(np.shape(delta)[0])
    return resample(delta, n_boot, seed, lambda rng: every)
