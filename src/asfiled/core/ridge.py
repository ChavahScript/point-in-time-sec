"""Ridge regression by the normal equations (SPEC 21)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RidgeFit:
    """`coef` belongs to the columns after `mean` is subtracted and `std` divided out."""

    mean: np.ndarray
    std: np.ndarray
    coef: np.ndarray
    intercept: float


def fit_ridge(X: np.ndarray, y: np.ndarray, alpha: float, standardize: bool = True) -> RidgeFit:
    """Minimise ||y - b - Xw||^2 + alpha ||w||^2; the intercept b is not penalised."""
    X, y = np.asarray(X, dtype=float), np.asarray(y, dtype=float)
    if X.ndim != 2 or y.shape != X.shape[:1] or len(y) < 2:
        raise ValueError(f"X of shape {X.shape} and y of shape {y.shape} are not a problem")
    if not (np.isfinite(X).all() and np.isfinite(y).all()):
        raise ValueError("X and y must be finite")
    if not (math.isfinite(alpha) and alpha >= 0):
        raise ValueError(f"alpha must be zero or more, not {alpha}")
    centre = X.mean(axis=0)
    constant = np.ptp(X, axis=0) == 0
    centred = np.where(constant, 0.0, X - centre)
    spread = centred.std(axis=0) if standardize else np.ones(X.shape[1])
    std = np.where(constant, 1.0, spread)
    Z = centred / std
    if alpha == 0 and np.linalg.matrix_rank(Z) < X.shape[1]:
        raise np.linalg.LinAlgError("the columns are linearly dependent and alpha is 0")
    level = float(y.mean())
    coef = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - level))
    if standardize:
        return RidgeFit(centre, std, coef, level)
    return RidgeFit(np.zeros_like(centre), std, coef, level - float(centre @ coef))


def predict_ridge(fit: RidgeFit, X: np.ndarray) -> np.ndarray:
    """Forecasts for the rows of X."""
    return fit.intercept + (np.asarray(X, dtype=float) - fit.mean) / fit.std @ fit.coef
