"""Bootstrap: BS-T1 to BS-T7 (SPEC 26)."""

from __future__ import annotations

import numpy as np
import pytest

pytestmark = pytest.mark.m3_4

NAN = float("nan")
DELTA = np.array([[-1.0, 2.0, NAN], [0.5, -0.5, 1.5]])


@pytest.fixture
def bs():
    from asfiled.core import bootstrap

    return bootstrap


@pytest.mark.parametrize(
    ("origins", "companies", "expected"),
    [
        ([0, 0], [1, 1, 2], 2.0),
        ([0, 1], [0, 2, 2], 0.625),
        ([1, 1], [2, 2, 1], 0.833333),
    ],
)
def test_bs_t1_weighted_mean(bs, origins, companies, expected) -> None:
    found = bs.weighted_mean(DELTA, np.array(origins), np.array(companies))
    assert found == pytest.approx(expected, abs=5e-7)


def test_bs_t1_third_draw_is_the_first_of_seed_7() -> None:
    rng = np.random.Generator(np.random.PCG64(7))
    assert rng.integers(0, 2, size=2).tolist() == [1, 1]
    assert sorted(rng.integers(0, 3, size=3).tolist()) == [1, 2, 2]


def test_bs_t2_two_way(bs) -> None:
    r = bs.two_way(DELTA, 1000, 7)
    assert (r.point, r.lo, r.hi) == pytest.approx((0.5, -1.0, 2.0), abs=1e-12)
    assert (r.n_discarded, r.n_origins, r.n_companies, r.n_cells) == (9, 2, 3, 5)


def test_bs_3_exact_draws(bs) -> None:
    """The draws of BS-3, the statistic of SPEC 26 and the percentiles of BS-2, by plain loops."""
    rng = np.random.Generator(np.random.PCG64(11))
    draws, discarded = [], 0
    for _ in range(200):
        origins = rng.integers(0, 2, size=2)
        companies = rng.integers(0, 3, size=3)
        total = weight = 0.0
        for o in origins:
            for c in companies:
                if not np.isnan(DELTA[o, c]):
                    total += DELTA[o, c]
                    weight += 1
        if weight:
            draws.append(total / weight)
        else:
            discarded += 1
    r = bs.two_way(DELTA, 200, 11)
    assert (r.lo, r.hi) == pytest.approx(tuple(np.percentile(draws, [2.5, 97.5])), abs=1e-12)
    assert r.n_discarded == discarded


def test_bs_t3_constant(bs) -> None:
    for function in (bs.two_way, bs.one_way_companies):
        r = function(np.full((4, 5), 0.25), 200, 1)
        assert (r.point, r.lo, r.hi) == pytest.approx((0.25, 0.25, 0.25), abs=1e-12)
        assert r.n_discarded == 0


def test_bs_t4_seeds(bs) -> None:
    delta = np.random.default_rng(0).standard_normal((6, 20))
    assert bs.two_way(delta, 300, 1) == bs.two_way(delta, 300, 1)
    one, two = bs.two_way(delta, 300, 1), bs.two_way(delta, 300, 2)
    assert (one.lo, one.hi) != (two.lo, two.hi)
    assert one.point == two.point == pytest.approx(delta.mean(), abs=1e-12)


@pytest.mark.slow
def test_bs_t5_why_both_are_resampled(bs) -> None:
    """36 origins, 300 companies, quarter shock 0.3, company effect 0.1, noise 1, difference 0."""
    covered_companies = covered_both = 0
    for run in range(100):
        rng = np.random.Generator(np.random.PCG64(1000 + run))
        delta = (
            0.3 * rng.standard_normal((36, 1))
            + 0.1 * rng.standard_normal((1, 300))
            + rng.standard_normal((36, 300))
        )
        one = bs.one_way_companies(delta, 300, run)
        both = bs.two_way(delta, 300, run)
        covered_companies += one.lo <= 0 <= one.hi
        covered_both += both.lo <= 0 <= both.hi
    assert covered_companies < 60
    assert 85 <= covered_both <= 99


@pytest.mark.slow
def test_bs_t8_companies_are_drawn_again(bs) -> None:
    """12 origins, 40 companies, company effect 0.5, noise 0.5, no quarter shock, difference 0.

    The spread comes from the companies, so an interval that keeps one draw of companies is too
    narrow.
    """
    covered = 0
    for run in range(100):
        rng = np.random.Generator(np.random.PCG64(2000 + run))
        delta = 0.5 * rng.standard_normal((1, 40)) + 0.5 * rng.standard_normal((12, 40))
        both = bs.two_way(delta, 300, run)
        covered += both.lo <= 0 <= both.hi
    assert 85 <= covered <= 100


def test_bs_t6_all_nan(bs) -> None:
    with pytest.raises(ValueError, match=r".*"):
        bs.two_way(np.full((2, 3), NAN))
    with pytest.raises(ValueError, match=r".*"):
        bs.one_way_companies(np.full((2, 3), NAN))


def test_bs_t7_one_origin(bs) -> None:
    delta = np.array([[-1.0, 2.0, 0.5]])
    one = bs.one_way_companies(delta, 500, 3)
    assert (one.n_origins, one.n_companies, one.n_cells) == (1, 3, 3)
    assert one.point == pytest.approx(0.5)
    both = bs.two_way(delta, 500, 3)
    assert (both.n_origins, both.n_discarded) == (1, 0)
    rng = np.random.Generator(np.random.PCG64(3))
    draws = []
    for _ in range(500):
        assert rng.integers(0, 1, size=1).tolist() == [0]
        draws.append(delta[0, rng.integers(0, 3, size=3)].mean())
    assert (both.lo, both.hi) == pytest.approx(tuple(np.percentile(draws, [2.5, 97.5])))


def test_bs_1_point_is_the_plain_mean(bs) -> None:
    assert bs.two_way(DELTA, 10, 1).point == pytest.approx(np.nanmean(DELTA), abs=1e-12)


def test_input_is_not_changed(bs) -> None:
    before = DELTA.copy()
    bs.two_way(DELTA, 50, 1)
    bs.one_way_companies(DELTA, 50, 1)
    np.testing.assert_array_equal(DELTA, before)


def test_defaults(bs) -> None:
    import inspect

    for function in (bs.two_way, bs.one_way_companies):
        defaults = {k: p.default for k, p in inspect.signature(function).parameters.items()}
        assert defaults["n_boot"] == 2000
        assert defaults["seed"] == 20270110
