"""Scorecard and intervals: SC-T1 to SC-T7, IV-T1 to IV-T5 (SPEC 24 and 25)."""

from __future__ import annotations

import math

import numpy as np
import pytest

pytestmark = pytest.mark.m3_3

EXAMPLE = [100, 200, 300, 400, 110, 206, 304, 403, 112.5]
LONGER = [100, 200, 300, 400, 110, 206, 304, 403, 112.5, 210, 306, 405]


@pytest.fixture
def sc():
    from asfiled.core import scorecard

    return scorecard


def test_sc_t1_worked_example(sc) -> None:
    scale = sc.seasonal_scale(EXAMPLE, min_diffs=5)
    assert scale == pytest.approx(5.1, abs=1e-12)
    actual = np.array([210.0, 210.0, 210.0])
    forecast = np.array([206.0, 206 * 112.5 / 110, 208.25])
    scaled = sc.scaled_errors(actual, forecast, np.full(3, scale))
    assert scaled == pytest.approx([0.784314, 0.133690, 0.343137], abs=5e-7)
    assert sc.mase(scaled) == pytest.approx(0.420380, abs=5e-7)
    relative = sc.relative_error(actual, forecast, np.full(3, 206.0))
    assert relative == pytest.approx([1.941748, 0.330980, 0.849515], abs=5e-7)
    assert sc.win_rate(scaled[2:], scaled[:1]) == 1.0


def test_sc_t2_scale_of_the_longer_series(sc) -> None:
    assert sc.seasonal_scale(LONGER) == pytest.approx(4.1875, abs=1e-12)


def test_scale_uses_the_last_16_differences(sc) -> None:
    y = [0.0] * 4 + [1000.0] * 4 + [1000.0 + i for i in range(16)]
    diffs = [y[i] - y[i - 4] for i in range(4, 24)][-16:]
    assert len(diffs) == 16
    assert sc.seasonal_scale(y) == pytest.approx(np.mean(np.abs(diffs)), rel=1e-12)


def test_sc_t3_insufficient_history(sc) -> None:
    assert issubclass(sc.InsufficientHistory, ValueError)
    with pytest.raises(sc.InsufficientHistory):
        sc.seasonal_scale(LONGER[:11])  # 7 differences
    assert sc.seasonal_scale(LONGER) > 0  # 8 differences
    with pytest.raises(sc.InsufficientHistory):
        sc.seasonal_scale([100.0] * 20)


def test_sc_1_scale_against_the_mean(sc) -> None:
    """A scale at or below 0.001 times mean |y| is refused."""
    small = [1000.0 + 0.1 * (i // 4) for i in range(20)]
    with pytest.raises(sc.InsufficientHistory):
        sc.seasonal_scale(small)
    enough = [1000.0 + 2.0 * (i // 4) for i in range(20)]
    assert sc.seasonal_scale(enough) == pytest.approx(2.0)


def test_sc_t4_bad_input(sc) -> None:
    good = np.array([1.0, 2.0])
    with pytest.raises(ValueError, match=r".*"):
        sc.scaled_errors(np.array([1.0, math.nan]), good, good)
    with pytest.raises(ValueError, match=r".*"):
        sc.scaled_errors(good, np.array([1.0, math.nan]), good)
    with pytest.raises(ValueError, match=r".*"):
        sc.scaled_errors(good, good, np.array([1.0, math.nan]))
    for bad in (0.0, -1.0):
        with pytest.raises(ValueError, match=r".*"):
            sc.scaled_errors(good, good, np.array([1.0, bad]))
    with pytest.raises(ValueError, match=r".*"):
        sc.scaled_errors(good, np.array([1.0]), good)
    with pytest.raises(ValueError, match=r".*"):
        sc.scaled_errors(good, good, np.array([1.0, 1.0, 1.0]))
    empty = np.array([])
    for call in (
        lambda: sc.scaled_errors(empty, empty, empty),
        lambda: sc.mase(empty),
        lambda: sc.relative_error(empty, empty, empty),
        lambda: sc.win_rate(empty, empty),
        lambda: sc.coverage(empty, empty, empty),
    ):
        with pytest.raises(ValueError, match=r".*"):
            call()


def test_sc_t5_win_rate_with_a_tie(sc) -> None:
    assert sc.win_rate(np.array([1.0, 2.0, 3.0]), np.array([2.0, 2.0, 2.0])) == 0.5


def test_sc_t6_coverage_includes_both_ends(sc) -> None:
    lo, hi = np.full(1, 5.0), np.full(1, 9.0)
    for actual, inside in ((5.0, 1.0), (9.0, 1.0), (9.01, 0.0), (4.99, 0.0)):
        assert sc.coverage(np.array([actual]), lo, hi) == inside
    three = sc.coverage(np.array([5.0, 9.0, 9.01]), np.full(3, 5.0), np.full(3, 9.0))
    assert three == pytest.approx(2 / 3)


@pytest.mark.parametrize("n", [29, 30])
def test_sc_t7_small_groups(sc, n: int) -> None:
    """A group below 30 rows prints its counts and no statistic."""
    rows = [
        {
            "cik": i % 7,
            "model": "ridge",
            "sector": "trade",
            "actual": 100.0 + i,
            "forecast": 101.0 + i,
            "last_year": 100.0,
            "scale": 2.0,
            "q": 0.5,
            "scaled_error": 0.5,
            "covered": True,
            "q_base": 1.0,
            "lo": 90.0,
            "hi": 200.0,
        }
        for i in range(n)
    ]
    table = sc.group_table(rows, "sector")
    assert len(table) == 1
    numbers = [v for v in table[0].values() if isinstance(v, (int, float)) and v == v]
    assert n in numbers
    assert 7 in numbers
    if n == 29:
        assert len(numbers) == 2, f"a statistic is shown: {table[0]}"
    else:
        assert len(numbers) > 2, f"no statistic is shown: {table[0]}"


def test_iv_t1_nineteen_residuals(sc) -> None:
    residuals = np.array([i / 10 for i in range(-9, 10)])
    lo, hi = sc.conformal_offsets(residuals, min_n=1)
    assert (lo, hi) == pytest.approx((-0.8, 0.8), abs=1e-12)
    assert sc.conformal_offsets(residuals[::-1].copy(), min_n=1) == (lo, hi)


@pytest.mark.parametrize(
    ("n", "expected"),
    [(9, (1, 9)), (19, (2, 18)), (99, (10, 90)), (200, (20, 181)), (299, (30, 270))],
)
def test_iv_t2_exact_ranks(sc, n: int, expected: tuple[int, int]) -> None:
    assert sc.conformal_offsets(np.arange(1.0, n + 1), min_n=1) == expected


@pytest.mark.parametrize("n", range(9, 400))
def test_iv_1_ranks_in_integers(sc, n: int) -> None:
    """floor(0.10 (n + 1)) and ceil(0.90 (n + 1)) without floating point."""
    lower, upper = (n + 1) // 10, -(-9 * (n + 1) // 10)
    assert sc.conformal_offsets(np.arange(1.0, n + 1), min_n=1) == (lower, upper)


def test_iv_t3_refusals(sc) -> None:
    with pytest.raises(ValueError, match=r".*"):
        sc.conformal_offsets(np.arange(8.0), min_n=1)
    with pytest.raises(ValueError, match=r".*"):
        sc.conformal_offsets(np.arange(199.0))
    assert len(sc.conformal_offsets(np.arange(200.0))) == 2
    with pytest.raises(ValueError, match=r".*"):
        sc.conformal_offsets(np.append(np.arange(300.0), math.nan))


def test_iv_t4_coverage_in_a_simulation(sc) -> None:
    rng = np.random.default_rng(20261201)
    shares = []
    for _ in range(400):
        lo, hi = sc.conformal_offsets(rng.standard_normal(999))
        new = rng.standard_normal(200)
        shares.append(sc.coverage(new, np.full(200, lo), np.full(200, hi)))
    assert 0.78 < np.mean(shares) < 0.82


def test_iv_t5_interval(sc) -> None:
    """[max(0, y_hat + s L), y_hat + s U] with the offsets of IV-T1."""
    lo, hi = sc.conformal_offsets(np.array([i / 10 for i in range(-9, 10)]), min_n=1)
    assert max(0.0, 208.25 + 5.1 * lo) == pytest.approx(204.17, abs=1e-9)
    assert 208.25 + 5.1 * hi == pytest.approx(212.33, abs=1e-9)
