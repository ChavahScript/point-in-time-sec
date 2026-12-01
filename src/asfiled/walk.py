"""Walk-forward harness: five models at every origin, and their intervals (SPEC 22 to 24).

The harness reads panel rows only. A row of the extra origin is never trained on, tuned on or used
for intervals (WF-7): every set of rows is taken from grid origins.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import sys
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from asfiled import panel, report
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.core import ridge, rules
from asfiled.core.scorecard import conformal_interval, conformal_offsets
from asfiled.panel import SECTORS, PanelRow, grid_origins, is_grid
from asfiled.report import MODELS
from asfiled.report_basic import git_commit, read_csv, write_csv

REPORTS = ROOT / "reports"
BURN_IN = (dt.date(2016, 1, 10), dt.date(2017, 10, 10))
SCORED = (dt.date(2018, 1, 10), dt.date(2026, 10, 10))
GROWTH_LO, GROWTH_HI, PHI_CAP = 0.5, 2.0, 0.9

# Each grid is in the order strongest first: a tie goes to the earlier setting.
RIDGE_GRID = (1000.0, 100.0, 10.0, 1.0, 0.1)
RIDGE_DEFAULT = 10.0
TREES_GRID = tuple((leaves, rate) for leaves in (7, 15, 31) for rate in (0.05, 0.10))
TREES_DEFAULT = (7, 0.05)
TREES_FIXED = {
    "loss": "absolute_error",
    "max_iter": 200,
    "min_samples_leaf": 50,
    "l2_regularization": 1.0,
    "early_stopping": False,
    "random_state": 0,
}


@dataclass(frozen=True)
class Settings:
    """Limits of SPEC 23 and 24. Only tests change them. The two leaks exist for PL-T1 and PL-T2."""

    min_train: int = 500
    min_fit: int = 300
    n_tune: int = 4
    n_calibration: int = 8
    min_interval: int = 200
    leak_labels: bool = False


@dataclass(frozen=True)
class Forecast:
    """One forecast with the interval and what was chosen."""

    origin: dt.date
    cik: int
    model: str
    forecast: float
    setting: str
    n_train: int
    fallbacks: str = ""
    lo80: float | None = None
    hi80: float | None = None
    width: float | None = None
    n_residuals: int = 0


# rows and matrices


def training_rows(rows: Iterable[PanelRow], origin: dt.date, settings: Settings) -> list[PanelRow]:
    """R(T): grid rows before T whose label was known by T (WF-1, WF-7)."""
    earlier = [
        row for row in rows if is_grid(row.origin) and row.origin < origin and row.label is not None
    ]
    if settings.leak_labels:
        return earlier
    return [row for row in earlier if row.label_known <= origin]


def tuning_split(
    train: Sequence[PanelRow], settings: Settings
) -> tuple[list[PanelRow], list[PanelRow]]:
    """The fitting part and the rows of V, the last origins of the training rows."""
    tune_origins = sorted({row.origin for row in train})[-settings.n_tune :]
    first = tune_origins[0]
    fit = [row for row in train if row.origin < first and row.label_known <= first]
    return fit, [row for row in train if row.origin >= first]


def calibration_origins(origin: dt.date, settings: Settings) -> list[dt.date]:
    """The last grid origins before T, whether or not the panel reaches that far back."""
    years = 2 + settings.n_calibration // 4
    earlier = grid_origins(origin.replace(year=origin.year - years, day=1), origin)
    return [day for day in earlier if day < origin][-settings.n_calibration :]


def features(rows: Sequence[PanelRow]) -> np.ndarray:
    """f1 to f22, with NaN for a missing number."""
    table = np.zeros((len(rows), 22))
    for i, row in enumerate(rows):
        numbers = [getattr(row, f"f{k}") for k in range(1, 11)]
        table[i, :10] = [math.nan if number is None else number for number in numbers]
        table[i, 10 + SECTORS.index(row.sector)] = 1
        table[i, 17 + row.target_fq] = 1
    return table


def ridge_features(table: np.ndarray) -> np.ndarray:
    """f1 to f25: zero for a missing number, and three columns that say so."""
    missing = np.isnan(table[:, 5:8])
    return np.column_stack([np.nan_to_num(table, nan=0.0), missing])


def targets(rows: Sequence[PanelRow]) -> np.ndarray:
    """The scaled changes z, not clipped."""
    return np.array([row.z for row in rows], dtype=float)


# models


def single_thread() -> None:
    """BT-1: trees are fitted with one thread. Call this before scikit-learn is imported."""
    if os.environ.setdefault("OMP_NUM_THREADS", "1") != "1":
        raise UsageError(
            "OMP_NUM_THREADS must be 1, or unset, so that a rerun gives the same bytes"
        )


def predict_with(
    model: str, setting: Any, X: np.ndarray, z: np.ndarray, X_new: np.ndarray
) -> np.ndarray:
    """Fit on clipped targets and predict scaled changes for new rows."""
    clipped = np.clip(z, -panel.CLIP, panel.CLIP)
    if model == "ridge":
        fit = ridge.fit_ridge(ridge_features(X), clipped, setting)
        return ridge.predict_ridge(fit, ridge_features(X_new))
    single_thread()
    from sklearn.ensemble import HistGradientBoostingRegressor

    # scikit-learn cannot bin a column without any number; such a column says nothing.
    empty = np.isnan(X).all(axis=0)
    X, X_new = np.where(empty, 0.0, X), np.where(empty, 0.0, X_new)
    leaves, rate = setting
    trees = HistGradientBoostingRegressor(max_leaf_nodes=leaves, learning_rate=rate, **TREES_FIXED)
    return trees.fit(X, clipped).predict(X_new)


def best_setting(errors: Sequence[float], grid: Sequence[Any]) -> Any:
    """The smallest error; a tie goes to the stronger setting, which comes first in the grid."""
    return grid[min(range(len(grid)), key=lambda i: (errors[i], i))]


def tune(model: str, train: Sequence[PanelRow], settings: Settings) -> tuple[Any, bool]:
    """The setting for R(T), and whether it is the default because the fitting part is small."""
    grid, default = (RIDGE_GRID, RIDGE_DEFAULT) if model == "ridge" else (TREES_GRID, TREES_DEFAULT)
    fit, held_out = tuning_split(train, settings)
    if len(fit) < settings.min_fit:
        return default, True
    X, z, X_new, z_new = features(fit), targets(fit), features(held_out), targets(held_out)
    errors = [
        float(np.abs(predict_with(model, setting, X, z, X_new) - z_new).mean()) for setting in grid
    ]
    return best_setting(errors, grid), False


def setting_text(model: str, setting: Any) -> str:
    """How a setting is printed."""
    if model == "ridge":
        return f"alpha={setting:g}"
    return f"leaves={setting[0]} rate={setting[1]:g}"


def one_line(row: PanelRow, model: str) -> tuple[float, list[str]]:
    """The forecast of a rule, and which of its limits or fallbacks applied."""
    y = row.y
    if model == "last_year":
        return rules.last_year(y), []
    if model == "growth":
        notes = []
        if y[-5] <= 0:
            notes.append("no_growth")
        elif not GROWTH_LO <= y[-1] / y[-5] <= GROWTH_HI:
            notes.append("growth_limited")
        return rules.last_year_growth(y, GROWTH_LO, GROWTH_HI), notes
    forecast, phi, delta = rules.foster_ar1(y, phi_cap=PHI_CAP)
    if phi == 0 and delta == 0:
        return forecast, ["no_ar1"]
    return forecast, ["phi_limited"] if abs(phi) == PHI_CAP else []


def _store(row: PanelRow, model: str, value: float, setting: str, n: int, notes: list[str]) -> Any:
    if value < 0:
        value, notes = 0.0, [*notes, "floored"]
    return Forecast(row.origin, row.cik, model, float(value), setting, n, " ".join(notes))


def forecast_origin(
    grid_rows: Sequence[PanelRow], rows: Sequence[PanelRow], origin: dt.date, settings: Settings
) -> list[Forecast]:
    """Steps 1 to 6 of SPEC 23 for one origin, without intervals.

    `rows` are the rows to forecast: those of a grid origin or of the extra one.
    """
    rows = sorted((row for row in rows if row.origin == origin), key=lambda row: row.cik)
    result = []
    for model in ("last_year", "growth", "foster"):
        for row in rows:
            value, notes = one_line(row, model)
            result.append(_store(row, model, value, "", 0, notes))
    train = training_rows(grid_rows, origin, settings)
    if len(train) < settings.min_train or not rows:
        return result
    X, z, X_new = features(train), targets(train), features(rows)
    for model in ("ridge", "trees"):
        setting, is_default = tune(model, train, settings)
        z_hat = predict_with(model, setting, X, z, X_new)
        text, notes = setting_text(model, setting), ["default_setting"] if is_default else []
        for row, change in zip(rows, z_hat, strict=True):
            value = row.last_year + row.scale * float(change)
            result.append(_store(row, model, value, text, len(train), notes))
    return result


# intervals


def residuals(
    rows: Mapping[tuple[dt.date, int], PanelRow],
    forecasts: Iterable[Forecast],
    origin: dt.date,
    settings: Settings,
) -> dict[str, list[float]]:
    """Scaled residuals by model, of the calibration origins, with labels known by T."""
    wanted = set(calibration_origins(origin, settings))
    result: dict[str, list[float]] = {model: [] for model in MODELS}
    for item in forecasts:
        if item.origin not in wanted or not is_grid(item.origin):
            continue
        row = rows[item.origin, item.cik]
        if row.label is not None and row.label_known <= origin:
            result[item.model].append((row.label - item.forecast) / row.scale)
    return result


def add_intervals(
    rows: Mapping[tuple[dt.date, int], PanelRow],
    new: Sequence[Forecast],
    earlier: Iterable[Forecast],
    origin: dt.date,
    settings: Settings,
) -> list[Forecast]:
    """Forecasts of one origin with 80% intervals, where there are enough residuals (IV-2).

    `rows` holds the rows of the new forecasts and the grid rows of the earlier ones.
    """
    by_model = residuals(rows, earlier, origin, settings)
    offsets = {}
    for model, values in by_model.items():
        if len(values) >= settings.min_interval:
            offsets[model] = conformal_offsets(np.array(values), min_n=settings.min_interval)
    result = []
    for item in new:
        n = len(by_model[item.model])
        if item.model in offsets:
            low, high = offsets[item.model]
            scale = rows[item.origin, item.cik].scale
            lo80, hi80 = conformal_interval(item.forecast, scale, (low, high))
            item = replace(item, lo80=lo80, hi80=hi80, width=high - low)
        result.append(replace(item, n_residuals=n))
    return result


# runs


@dataclass
class Walk:
    """Forecasts of the burn-in and of the scored origins, and the rows they belong to."""

    through: dt.date
    rows: dict[tuple[dt.date, int], PanelRow]
    burn_in: list[Forecast] = field(default_factory=list)
    scored: list[Forecast] = field(default_factory=list)


def grid_walk(
    grid_rows: Sequence[PanelRow], origins: Iterable[dt.date], settings: Settings
) -> list[Forecast]:
    """Forecasts of grid origins in order, with intervals from the earlier ones."""
    usable = [row for row in grid_rows if is_grid(row.origin)]
    rows = {(row.origin, row.cik): row for row in usable}
    result: list[Forecast] = []
    for origin in sorted(origins):
        if not is_grid(origin):
            raise AsFiledError(f"{origin} is not a grid origin")
        new = forecast_origin(usable, usable, origin, settings)
        result += add_intervals(rows, new, result, origin, settings)
    return result


def backtest(
    grid_rows: Sequence[PanelRow], through: dt.date, settings: Settings | None = None
) -> Walk:
    """Burn-in and scored origins up to the end of the data (WF-8)."""
    settings = settings or Settings()
    rows = panel.mask_labels(grid_rows, through)
    origins = grid_origins(BURN_IN[0], min(through, SCORED[1]))
    forecasts = grid_walk(rows, origins, settings)
    walk = Walk(through, {(row.origin, row.cik): row for row in rows if is_grid(row.origin)})
    walk.burn_in = [item for item in forecasts if item.origin <= BURN_IN[1]]
    walk.scored = [item for item in forecasts if item.origin >= SCORED[0]]
    return walk


def live(
    grid_rows: Sequence[PanelRow],
    rows: Sequence[PanelRow],
    origin: dt.date,
    settings: Settings | None = None,
) -> tuple[list[Forecast], list[Forecast]]:
    """Forecasts of one information date, on or off the grid, with intervals, and the forecasts of
    its calibration origins, which are made again: the panel is the only input.
    """
    settings = settings or Settings()
    grid = [row for row in panel.mask_labels(grid_rows, origin) if is_grid(row.origin)]
    here = [row for row in rows if row.origin == origin]
    earlier = grid_walk(grid, calibration_origins(origin, settings), settings)
    new = forecast_origin(grid, here, origin, settings)
    table = {(row.origin, row.cik): row for row in (*grid, *here)}
    return add_intervals(table, new, earlier, origin, settings), earlier


# files

FORECAST_COLUMNS = (
    "data_through",
    "origin",
    "cik",
    "model",
    "target_end",
    "sector",
    "size_group",
    "forecast",
    "lo80",
    "hi80",
    "width",
    "setting",
    "n_train",
    "fallbacks",
    "n_residuals",
    "scale",
    "last_year",
    "actual",
    "label_known",
    "no_outcome",
)


def forecast_lines(walk: Walk, forecasts: Sequence[Forecast]) -> list[tuple]:
    """Lines of a forecasts file, sorted by origin, company and model."""
    order = {model: i for i, model in enumerate(MODELS)}
    lines = []
    for item in sorted(forecasts, key=lambda f: (f.origin, f.cik, order[f.model])):
        row = walk.rows[item.origin, item.cik]
        values = {
            "data_through": walk.through,
            "target_end": row.target_end,
            "sector": row.sector,
            "size_group": row.size_group,
            "scale": row.scale,
            "last_year": row.last_year,
            "actual": row.label,
            "label_known": row.label_known,
            "no_outcome": row.label_reason,
        }
        lines.append(
            tuple(values[c] if c in values else getattr(item, c) for c in FORECAST_COLUMNS)
        )
    return lines


def file_sha256(path: Path) -> str:
    """SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def platform_facts() -> dict[str, str]:
    """What a rerun needs to give the same bytes (BT-1)."""
    import scipy
    import sklearn

    return {
        "system": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "scikit-learn": sklearn.__version__,
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS", ""),
    }


def output_folder(through: dt.date, reports: Path | None = None) -> Path:
    """WF-8: the first run keeps reports/; a later end of the data gets its own folder."""
    reports = reports or REPORTS
    first = read_csv(reports / "backtest_forecasts.csv")
    if not first or first[0]["data_through"] == through.isoformat():
        return reports
    return reports / f"backtest_{through}"


def write_backtest(walk: Walk, folder: Path) -> dict[str, str]:
    """All files of a back-test. Returns the SHA-256 of each one."""
    write_csv(
        folder / "backtest_forecasts.csv", FORECAST_COLUMNS, forecast_lines(walk, walk.scored)
    )
    write_csv(folder / "backtest_burn_in.csv", FORECAST_COLUMNS, forecast_lines(walk, walk.burn_in))
    names = ["backtest_burn_in.csv", "backtest_forecasts.csv"]
    names += report.write_backtest_tables(folder)
    return {name: file_sha256(folder / name) for name in sorted(names)}


def panel_meta(config: Config) -> dict[str, Any]:
    """What `panel build` wrote about the store and the panel files."""
    path = panel.panel_dir(config) / "meta.json"
    if not path.exists():
        raise UsageError("the panel is missing; run: asfiled panel build")
    return json.loads(path.read_text(encoding="utf-8"))


def require_data(meta: Mapping[str, Any], through: dt.date) -> None:
    """The panel must reach the end of the data that is asked for."""
    if dt.date.fromisoformat(meta["through"]) < through:
        raise UsageError(
            f"the panel ends on {meta['through']}, {through} is asked for; load the newest filings "
            "(api fetch, api load) and run: asfiled panel build"
        )


def run_backtest(args: argparse.Namespace, config: Config) -> int:
    """`backtest --data-through D`."""
    started = time.monotonic()
    single_thread()
    rules_file = ROOT / "docs" / "rules" / "PREREG.md"
    if not rules_file.exists():
        raise UsageError("docs/rules/PREREG.md is missing; it is committed before a back-test runs")
    meta = panel_meta(config)
    require_data(meta, args.data_through)
    grid_rows = panel.read_panel(panel.panel_dir(config) / "panel_grid.csv")
    walk = backtest(grid_rows, args.data_through)
    folder = output_folder(args.data_through)
    hashes = write_backtest(walk, folder)
    facts = {
        "command": "asfiled " + " ".join(sys.argv[1:]),
        "data_through": args.data_through.isoformat(),
        "commit": git_commit(),
        "finished": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "seconds": round(time.monotonic() - started),
        "uv_lock_sha256": file_sha256(ROOT / "uv.lock"),
        "panel": meta["panels"] | {"commit": meta["commit"], "through": meta["through"]},
        "platform": platform_facts(),
        "files": hashes,
    }
    path = folder / "backtest_run.json"
    path.write_text(json.dumps(facts, indent=1) + "\n", encoding="utf-8")
    for name, digest in hashes.items():
        print(f"{digest}  {name}")
    print(f"written to {folder.relative_to(ROOT)} in {facts['seconds']} seconds")
    return 0
