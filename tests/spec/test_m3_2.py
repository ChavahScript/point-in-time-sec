"""One-line rules and the Foster model: RU-T1 to RU-T10 (SPEC 20)."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.m3_2

EXAMPLE = [100, 200, 300, 400, 110, 206, 304, 403, 112.5]
LONGER = [100, 200, 300, 400, 110, 206, 304, 403, 112.5, 210, 306, 405]


@pytest.fixture
def rules():
    from asfiled.core import rules

    return rules


def test_ru_t1_worked_example(rules) -> None:
    assert rules.last_year(EXAMPLE) == 206
    assert rules.last_year_growth(EXAMPLE) == pytest.approx(210.681818181818, abs=1e-9)
    forecast, phi, delta = rules.foster_ar1(EXAMPLE, min_pairs=4)
    assert phi == pytest.approx(0.5, abs=1e-12)
    assert delta == pytest.approx(1.0, abs=1e-12)
    assert forecast == pytest.approx(208.25, abs=1e-9)


def test_ru_t2_fallback_with_the_default(rules) -> None:
    assert rules.foster_ar1(EXAMPLE) == (206, 0, 0)


def test_ru_t3_longer_series(rules) -> None:
    assert rules.last_year(LONGER) == 112.5
    assert rules.last_year_growth(LONGER) == pytest.approx(113.058313, abs=5e-7)
    forecast, phi, delta = rules.foster_ar1(LONGER, min_pairs=5)
    assert phi == pytest.approx(0.434066, abs=5e-7)
    assert delta == pytest.approx(1.403846, abs=5e-7)
    assert forecast == pytest.approx(114.771978, abs=5e-7)


def test_ru_t4_no_variance(rules) -> None:
    y = [100, 200, 300, 400, 105, 205, 305, 405, 110]
    assert rules.foster_ar1(y, min_pairs=4) == (205, 0, 0)


@pytest.mark.parametrize(("y1", "factor"), [(500, 2.0), (10, 0.5), (150, 1.5)])
def test_ru_t5_growth_is_limited(rules, y1: float, factor: float) -> None:
    y = [100, 200, 300, 400, y1]
    assert rules.last_year_growth(y) == pytest.approx(200 * factor, abs=1e-9)


def test_ru_t5_own_limits(rules) -> None:
    assert rules.last_year_growth([100, 200, 300, 400, 500], hi=3.0) == pytest.approx(600)
    assert rules.last_year_growth([100, 200, 300, 400, 10], lo=0.25) == pytest.approx(50)


@pytest.mark.parametrize("y5", [0, -1, -100])
def test_ru_t6_growth_without_a_base(rules, y5: float) -> None:
    assert rules.last_year_growth([y5, 200, 300, 400, 110]) == 200


def test_ru_t7_phi_is_limited(rules) -> None:
    y = [100, 200, 300, 400, 101, 202, 304, 408, 117]
    forecast, phi, delta = rules.foster_ar1(y, min_pairs=4)
    assert phi == pytest.approx(0.9, abs=1e-12)
    assert delta == pytest.approx(4.125, abs=1e-9)
    assert forecast == pytest.approx(220.525, abs=1e-9)


def test_ru_2_negative_limit(rules) -> None:
    """Differences 1, -2, 4, -8, 16: slope -2, limited to -0.9; delta = 2.5 + 0.9 * (-1.25)."""
    y = [100, 200, 300, 400, 101, 198, 304, 392, 117]
    forecast, phi, delta = rules.foster_ar1(y, min_pairs=4)
    assert phi == pytest.approx(-0.9, abs=1e-12)
    assert delta == pytest.approx(1.375, abs=1e-9)
    assert forecast == pytest.approx(198 - 0.9 * 16 + 1.375, abs=1e-9)


def test_ru_t8_too_few_quarters(rules) -> None:
    with pytest.raises(ValueError, match=r".*"):
        rules.last_year([1, 2, 3])
    with pytest.raises(ValueError, match=r".*"):
        rules.last_year_growth([1, 2, 3, 4])
    assert rules.last_year([1, 2, 3, 4]) == 1


@pytest.mark.parametrize("name", ["last_year", "last_year_growth", "foster_ar1"])
def test_ru_t9_input_is_not_changed(rules, name: str) -> None:
    y = list(LONGER)
    getattr(rules, name)(y)
    assert y == LONGER
    assert getattr(rules, name)(tuple(LONGER)) == getattr(rules, name)(y)


def test_ru_t10_older_values_are_ignored(rules) -> None:
    y = [9999, 1, 9999, 1, *LONGER]
    assert rules.foster_ar1(y, window=12, min_pairs=5) == rules.foster_ar1(LONGER, min_pairs=5)


def test_min_pairs_counts_consecutive_pairs(rules) -> None:
    """20 values give 16 differences and 15 pairs; 15 values give 10 pairs, 14 give 9."""
    y = [100 + (i * 7) % 13 + i for i in range(20)]
    assert rules.foster_ar1(y, min_pairs=15)[1] != 0
    assert rules.foster_ar1(y, min_pairs=16)[1:] == (0, 0)
    assert rules.foster_ar1(y[-15:])[1] != 0
    assert rules.foster_ar1(y[-14:])[1:] == (0, 0)


def test_ru_5_no_floor_here(rules) -> None:
    assert rules.last_year([-5, 1, 1, 1]) == -5
