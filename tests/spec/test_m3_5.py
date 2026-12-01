"""Ridge: RG-T1 to RG-T7 (SPEC 21)."""

from __future__ import annotations

import math

import numpy as np
import pytest

pytestmark = pytest.mark.m3_5

LINE = (np.array([[0.0], [1.0], [2.0], [3.0]]), np.array([1.0, 3.0, 5.0, 7.0]))
PLANE = (
    np.array([[1.0, 2.0], [2.0, 0.0], [3.0, 4.0], [4.0, 2.0]]),
    np.array([1.0, 2.0, 3.0, 4.0]),
)


@pytest.fixture
def ridge():
    from asfiled.core import ridge

    return ridge


@pytest.mark.parametrize(
    ("data", "alpha", "w", "b"),
    [
        (LINE, 5, [1], 2.5),
        (LINE, 20, [0.4], 3.4),
        (PLANE, 1, [0.82, 0.04], 0.37),
        (PLANE, 2, [0.696970, 0.060606], 0.636364),
    ],
)
def test_rg_t1_hand_examples(ridge, data, alpha, w, b) -> None:
    x, y = data
    fit = ridge.fit_ridge(x, y, alpha, standardize=False)
    assert fit.coef == pytest.approx(w, abs=1e-6)
    assert fit.intercept == pytest.approx(b, abs=1e-6)
    assert ridge.predict_ridge(fit, x) == pytest.approx(b + x @ np.array(w), abs=1e-5)


@pytest.mark.parametrize("standardize", [True, False])
def test_rg_t2_against_scikit_learn(ridge, standardize: bool) -> None:
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rng = np.random.default_rng(20261201)
    for _ in range(100):
        n, k = int(rng.integers(20, 201)), int(rng.integers(1, 26))
        alpha = float(10 ** rng.uniform(-1, 3))
        x = rng.standard_normal((n, k)) * 10 ** rng.uniform(-2, 2, size=k) + rng.normal(size=k)
        y = x @ rng.standard_normal(k) + rng.standard_normal(n)
        new = x[:5] + 0.5
        model = Ridge(alpha=alpha, solver="cholesky")
        reference = make_pipeline(StandardScaler(), model) if standardize else model
        reference.fit(x, y)
        fit = ridge.fit_ridge(x, y, alpha, standardize=standardize)
        expected = reference.predict(new)
        found = ridge.predict_ridge(fit, new)
        np.testing.assert_allclose(found, expected, rtol=1e-8, atol=0)


@pytest.mark.filterwarnings("error")
def test_rg_t3_constant_column(ridge) -> None:
    rng = np.random.default_rng(1)
    x = np.column_stack([rng.standard_normal(30), np.full(30, 4.0)])
    fit = ridge.fit_ridge(x, x[:, 0] * 2, 1)
    assert fit.coef[1] == 0
    assert np.isfinite(ridge.predict_ridge(fit, x)).all()


def test_rg_1_population_standard_deviation(ridge) -> None:
    x, y = PLANE
    fit = ridge.fit_ridge(x, y, 1)
    assert fit.mean == pytest.approx(x.mean(axis=0))
    assert fit.std == pytest.approx(x.std(axis=0, ddof=0))


def test_rg_t4_bad_input(ridge) -> None:
    x, y = PLANE
    with pytest.raises(ValueError, match=r".*"):
        ridge.fit_ridge(x, y, -1)
    for bad in (math.nan, math.inf):
        broken = x.copy()
        broken[0, 0] = bad
        with pytest.raises(ValueError, match=r".*"):
            ridge.fit_ridge(broken, y, 1)
        target = y.copy()
        target[1] = bad
        with pytest.raises(ValueError, match=r".*"):
            ridge.fit_ridge(x, target, 1)
    with pytest.raises(ValueError, match=r".*"):
        ridge.fit_ridge(x[:1], y[:1], 1)


@pytest.mark.parametrize("standardize", [True, False])
@pytest.mark.parametrize("columns", [2, 3])
def test_rg_t5_dependent_columns(ridge, columns: int, standardize: bool) -> None:
    for seed in range(50):
        rng = np.random.default_rng(seed)
        x = rng.standard_normal((40, columns))
        x[:, -1] = x[:, 0]
        y = rng.standard_normal(40)
        with pytest.raises(np.linalg.LinAlgError):
            ridge.fit_ridge(x, y, 0, standardize=standardize)


def test_rg_3_independent_columns_at_alpha_0(ridge) -> None:
    x, y = LINE
    fit = ridge.fit_ridge(x, y, 0, standardize=False)
    assert fit.coef == pytest.approx([2.0])
    assert fit.intercept == pytest.approx(1.0)


def test_rg_t6_huge_alpha(ridge) -> None:
    x, y = PLANE
    for standardize in (True, False):
        fit = ridge.fit_ridge(x, y, 1e12, standardize=standardize)
        assert ridge.predict_ridge(fit, x) == pytest.approx(np.full(4, y.mean()), abs=1e-6)


def test_rg_t7_shift_of_y(ridge) -> None:
    x, y = PLANE
    one = ridge.fit_ridge(x, y, 1)
    two = ridge.fit_ridge(x, y + 1000, 1)
    assert two.coef == pytest.approx(one.coef, abs=1e-9)
    assert two.intercept - one.intercept == pytest.approx(1000, abs=1e-9)


def test_input_is_not_changed(ridge) -> None:
    x, y = PLANE[0].copy(), PLANE[1].copy()
    ridge.predict_ridge(ridge.fit_ridge(x, y, 1), x)
    np.testing.assert_array_equal(x, PLANE[0])
    np.testing.assert_array_equal(y, PLANE[1])
