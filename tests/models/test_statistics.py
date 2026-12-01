"""Vectors of SPEC 20, 21 and 24 to 26."""

from __future__ import annotations

import numpy as np
import pytest

from asfiled.core import bootstrap, ridge, rules, scorecard

SHORT = [100, 200, 300, 400, 110, 206, 304, 403, 112.5]
LONG = [*SHORT, 210, 306, 405]
DELTA = np.array([[-1.0, 2.0, np.nan], [0.5, -0.5, 1.5]])


@pytest.mark.m3_2
def test_rules_example() -> None:
    assert rules.foster_ar1(SHORT, min_pairs=4) == pytest.approx((208.25, 0.5, 1.0))
    assert rules.foster_ar1(SHORT) == (206, 0, 0)
    assert rules.last_year(SHORT) == 206
    assert rules.last_year_growth(SHORT) == pytest.approx(206 * 112.5 / 110)
    expected = pytest.approx((114.771978, 0.434066, 1.403846), abs=1e-6)
    assert rules.foster_ar1(LONG, min_pairs=5) == expected
    front = [9999, 1, 9999, 1, *LONG]
    assert rules.foster_ar1(front, window=12, min_pairs=5) == expected
    assert rules.last_year_growth(LONG) == pytest.approx(113.058313)


@pytest.mark.m3_2
def test_rules_limits_and_fallbacks() -> None:
    flat = [100, 200, 300, 400, 105, 205, 305, 405, 110]
    assert rules.foster_ar1(flat, min_pairs=4) == (205, 0, 0)
    steep = [100, 200, 300, 400, 101, 202, 304, 408, 117]
    assert rules.foster_ar1(steep, min_pairs=4) == pytest.approx((220.525, 0.9, 4.125))
    assert rules.last_year_growth([10, 20, 30, 40, 50]) == 40
    assert rules.last_year_growth([100, 20, 30, 40, 10]) == 10
    assert rules.last_year_growth([0, 20, 30, 40, 10]) == 20
    assert rules.last_year_growth([-5, 20, 30, 40, 10]) == 20
    with pytest.raises(ValueError, match="quarters"):
        rules.last_year([1, 2, 3])
    with pytest.raises(ValueError, match="quarters"):
        rules.last_year_growth([1, 2, 3, 4])


@pytest.mark.m3_3
def test_scale_and_errors() -> None:
    assert scorecard.seasonal_scale(SHORT, min_diffs=5) == pytest.approx(5.1)
    assert scorecard.seasonal_scale(LONG) == pytest.approx(4.1875)
    q = scorecard.scaled_errors([210] * 3, [206, 210.6818181818, 208.25], [5.1] * 3)
    assert q == pytest.approx([0.784314, 0.133690, 0.343137], abs=1e-6)
    assert scorecard.mase(q) == pytest.approx(0.420380, abs=1e-6)
    r = scorecard.relative_error([210] * 3, [206, 210.6818181818, 208.25], [206] * 3)
    assert r == pytest.approx([1.941748, 0.330980, 0.849515], abs=1e-6)
    assert scorecard.win_rate([1, 2, 3], [2, 2, 2]) == 0.5
    assert scorecard.coverage([5, 9, 9.01], [5] * 3, [9] * 3) == pytest.approx(2 / 3)
    for flat in (LONG[:11], [100.0] * 20):
        with pytest.raises(scorecard.InsufficientHistory):
            scorecard.seasonal_scale(flat)


@pytest.mark.m3_3
@pytest.mark.parametrize(
    ("actual", "forecast", "scale"),
    [([1, np.nan], [1, 1], [1, 1]), ([1], [1], [0]), ([1, 2], [1], [1, 1]), ([], [], [])],
)
def test_bad_columns_raise(actual: list, forecast: list, scale: list) -> None:
    with pytest.raises(ValueError, match=r"missing|zero|lengths|no rows"):
        scorecard.scaled_errors(actual, forecast, scale)


@pytest.mark.m3_3
def test_offsets_use_exact_ranks() -> None:
    residuals = np.arange(-9, 10) / 10
    assert scorecard.conformal_offsets(residuals, min_n=1) == (-0.8, 0.8)
    ranks = {9: (1, 9), 19: (2, 18), 99: (10, 90), 200: (20, 181), 299: (30, 270)}
    for n, pair in ranks.items():
        assert scorecard.conformal_offsets(np.arange(1, n + 1), min_n=1) == pair
    for bad in (np.arange(8.0), np.array([1.0] * 20 + [np.nan])):
        with pytest.raises(ValueError, match="residual"):
            scorecard.conformal_offsets(bad, min_n=1)
    with pytest.raises(ValueError, match="too few"):
        scorecard.conformal_offsets(np.arange(199.0))
    interval = scorecard.conformal_interval(208.25, 5.1, (-0.8, 0.8))
    assert interval == pytest.approx((204.17, 212.33))
    assert scorecard.conformal_interval(1.0, 5.0, (-0.8, 0.8))[0] == 0


@pytest.mark.m3_3
def test_small_groups_show_no_statistic() -> None:
    rows = [{"sector": "a", "cik": i % 7, "scaled_error": 0.5, "covered": True} for i in range(30)]
    (whole,) = scorecard.group_table(rows, "sector")
    (part,) = scorecard.group_table(rows[:29], "sector")
    assert (whole["rows"], whole["companies"], whole["mase"], whole["coverage"]) == (30, 7, 0.5, 1)
    assert (part["rows"], part["companies"], part["mase"], part["coverage"]) == (29, 7, None, None)


@pytest.mark.m3_4
def test_bootstrap_examples() -> None:
    draws = [([0, 0], [1, 1, 2], 2.0), ([0, 1], [0, 2, 2], 0.625), ([1, 1], [2, 2, 1], 5 / 6)]
    for origins, companies, expected in draws:
        got = bootstrap.weighted_mean(DELTA, np.array(origins), np.array(companies))
        assert got == pytest.approx(expected)
    result = bootstrap.two_way(DELTA, 1000, 7)
    assert result == bootstrap.BootResult(0.5, -1.0, 2.0, 2, 3, 5, 9)
    constant = bootstrap.two_way(np.full((4, 9), 0.25), 200)
    assert (constant.point, constant.lo, constant.hi) == (0.25, 0.25, 0.25)
    with pytest.raises(ValueError, match="delta"):
        bootstrap.two_way(np.full((2, 2), np.nan))
    one = np.array([[1.0, 2.0, 4.0]])
    assert bootstrap.one_way_companies(one).n_origins == 1
    assert bootstrap.two_way(one).point == pytest.approx(7 / 3)


@pytest.mark.m3_4
@pytest.mark.slow
def test_companies_only_is_too_narrow() -> None:
    """SPEC 26: a quarter shock makes a company bootstrap miss zero far too often."""
    inside = [0, 0]
    for run in range(100):
        rng = np.random.default_rng(1000 + run)
        delta = rng.normal(0, 0.3, (36, 1)) + rng.normal(0, 0.1, (1, 300))
        delta = delta + rng.normal(0, 1.0, (36, 300))
        for i, method in enumerate((bootstrap.one_way_companies, bootstrap.two_way)):
            result = method(delta, 300, run)
            inside[i] += result.lo <= 0 <= result.hi
    assert inside[0] < 60
    assert 85 <= inside[1] <= 99


@pytest.mark.m3_5
def test_ridge_examples() -> None:
    line, target = np.array([[0.0], [1], [2], [3]]), np.array([1.0, 3, 5, 7])
    plane, steps = np.array([[1.0, 2], [2, 0], [3, 4], [4, 2]]), np.array([1.0, 2, 3, 4])
    cases = [
        (line, target, 5, [1], 2.5),
        (line, target, 20, [0.4], 3.4),
        (plane, steps, 1, [0.82, 0.04], 0.37),
        (plane, steps, 2, [0.696970, 0.060606], 0.636364),
    ]
    for X, y, alpha, w, b in cases:
        fit = ridge.fit_ridge(X, y, alpha, standardize=False)
        assert fit.coef == pytest.approx(w, abs=1e-6)
        assert fit.intercept == pytest.approx(b, abs=1e-6)


@pytest.mark.m3_5
@pytest.mark.parametrize("standardize", [True, False])
def test_ridge_equals_scikit_learn(standardize: bool) -> None:
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rng = np.random.default_rng(21)
    for _ in range(100):
        n, k = rng.integers(20, 201), rng.integers(1, 26)
        X = rng.normal(0, 10 ** rng.uniform(-2, 2, k), (n, k)) + rng.normal(0, 5, k)
        y = rng.normal(3, 2, n) + X[:, 0]
        alpha = float(10 ** rng.uniform(-1, 3))
        model = Ridge(alpha, solver="cholesky")
        other = make_pipeline(StandardScaler(), model) if standardize else model
        theirs = other.fit(X, y).predict(X)
        mine = ridge.predict_ridge(ridge.fit_ridge(X, y, alpha, standardize), X)
        assert np.abs(mine - theirs).max() <= 1e-8 * np.abs(theirs).max()


@pytest.mark.m3_5
def test_ridge_edges() -> None:
    X = np.column_stack([np.full(40, 0.1), np.linspace(-1, 1, 40) ** 3])
    y = np.linspace(0, 1, 40)
    fit = ridge.fit_ridge(X, y, 1)
    assert fit.coef[0] == 0
    assert fit.std[0] == 1
    moved = ridge.fit_ridge(X, y + 1000, 1)
    assert moved.coef == pytest.approx(fit.coef)
    assert moved.intercept == pytest.approx(fit.intercept + 1000)
    far = ridge.predict_ridge(ridge.fit_ridge(X, y, 1e12), X)
    assert far == pytest.approx(y.mean(), abs=1e-6)
    for bad in ((X, y, -1.0), (X, y, float("nan")), (X[:1], y[:1], 1.0), (X * np.nan, y, 1.0)):
        with pytest.raises(ValueError, match=r"alpha|finite|problem"):
            ridge.fit_ridge(*bad)
    for seed in range(50):
        column = np.random.default_rng(seed).normal(size=(30, 2))
        for dependent in (column[:, [0, 0]], column[:, [0, 1, 0]]):
            with pytest.raises(np.linalg.LinAlgError):
                ridge.fit_ridge(dependent, dependent[:, 0], 0)
