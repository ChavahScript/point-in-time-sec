"""An exploratory network, added after pre-registration (docs/EXPLORATORY.md).

It is not one of the five models of docs/rules/PREREG.md: it is not in reports/backtest_*.csv, not
in the headline, not in a lock and not in the score, and the harness, the lock and the score do not
import this module. It takes the panel rows, features, targets, origins, training rows, label dates
and intervals of walk.py as they are, and its measures come from report.py, scorecard.py and
bootstrap.py.

torch comes from the optional dependency group `exploratory`: uv sync --locked --group exploratory
"""

from __future__ import annotations

import contextlib
import datetime as dt
import itertools
import json
import math
import sys
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from asfiled import panel, report, walk
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.core import bootstrap, scorecard
from asfiled.panel import PanelRow, grid_origins, is_grid
from asfiled.report_basic import git_commit, write_csv

MODEL = "mlp"
REPORTS = walk.REPORTS
FORECASTS = "exploratory_torch_backtest.csv"
SUMMARY = "exploratory_torch_summary.json"
LABEL = (
    "Added after pre-registration (docs/EXPLORATORY.md). Exploratory: not one of the five models "
    "of docs/rules/PREREG.md, not in reports/backtest_*.csv, not in the headline, not in a lock."
)
SAME_COLUMNS = (
    "data_through",
    "target_end",
    "sector",
    "size_group",
    "scale",
    "last_year",
    "actual",
    "label_known",
    "no_outcome",
)
"""Columns that a row of the network shares with the same row of the pre-registered back-test."""


@dataclass(frozen=True)
class Net:
    """The settings of docs/EXPLORATORY.md section 2. Only tests change them."""

    hidden: tuple[int, ...] = (32, 32)
    epochs: int = 100
    batch: int = 256
    learning_rate: float = 0.001
    weight_decay: float = 0.01


# the network


def _torch() -> Any:
    try:
        import torch
    except ImportError as error:
        raise UsageError("torch is missing; run: uv sync --locked --group exploratory") from error
    return torch


def seed_of(origin: dt.date) -> int:
    """The seed of the network fitted at an origin: the date as the number YYYYMMDD."""
    return origin.year * 10_000 + origin.month * 100 + origin.day


@contextlib.contextmanager
def _deterministic(torch: Any) -> Iterator[None]:
    """One thread and deterministic algorithms while the network is fitted. The thread count, the
    flag and torch's global random state are as before afterwards."""
    threads = torch.get_num_threads()
    strict = torch.are_deterministic_algorithms_enabled()
    warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
    with torch.random.fork_rng(devices=[]):
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)
        try:
            yield
        finally:
            torch.use_deterministic_algorithms(strict, warn_only=warn_only)
            torch.set_num_threads(threads)


def _network(torch: Any, inputs: int, hidden: Sequence[int], generator: Any) -> Any:
    """Linear layers with ReLU between them. Start values are uniform in plus or minus
    1 / sqrt(inputs of the layer), torch's default, drawn from `generator`."""
    layers: list[Any] = []
    for width, size in itertools.pairwise([inputs, *hidden, 1]):
        if layers:
            layers.append(torch.nn.ReLU())
        layers.append(torch.nn.Linear(width, size, dtype=torch.float64))
    model = torch.nn.Sequential(*layers)
    with torch.no_grad():
        for layer in model:
            if isinstance(layer, torch.nn.Linear):
                bound = 1 / math.sqrt(layer.in_features)
                layer.weight.uniform_(-bound, bound, generator=generator)
                layer.bias.uniform_(-bound, bound, generator=generator)
    return model


def fit_predict(
    X: np.ndarray, z: np.ndarray, X_new: np.ndarray, seed: int, net: Net | None = None
) -> np.ndarray:
    """Fit the network on the scaled changes z of the training rows, clipped to [-5, 5], and
    predict the scaled changes of new rows.

    Each column is standardised with the mean and the population deviation of the training rows
    (as RG-1), so the forecast of a new row depends on the training rows and on that row alone.
    """
    net = net or Net()
    X, z, X_new = (np.array(part, dtype=float) for part in (X, z, X_new))
    if X.ndim != 2 or X_new.ndim != 2 or X.shape[1] != X_new.shape[1] or z.shape != (len(X),):
        raise ValueError(f"shapes do not fit: X {X.shape}, z {z.shape}, X_new {X_new.shape}")
    if len(X) < 2:
        raise ValueError("fewer than 2 training rows")
    if not all(np.isfinite(part).all() for part in (X, z, X_new)):
        raise ValueError("a value is missing or not finite")
    torch = _torch()
    mean, deviation = X.mean(axis=0), X.std(axis=0)
    deviation[deviation == 0] = 1.0
    inputs = torch.from_numpy((X - mean) / deviation)
    target = torch.from_numpy(np.clip(z, -panel.CLIP, panel.CLIP))
    new = torch.from_numpy((X_new - mean) / deviation)
    with _deterministic(torch):
        generator = torch.Generator().manual_seed(seed)
        model = _network(torch, X.shape[1], net.hidden, generator)
        optimiser = torch.optim.AdamW(
            model.parameters(), lr=net.learning_rate, weight_decay=net.weight_decay
        )
        for _ in range(net.epochs):
            order = torch.randperm(len(target), generator=generator)
            for start in range(0, len(target), net.batch):
                batch = order[start : start + net.batch]
                optimiser.zero_grad()
                loss = (model(inputs[batch]).squeeze(1) - target[batch]).abs().mean()
                loss.backward()
                optimiser.step()
        with torch.no_grad():
            return model(new).squeeze(1).numpy().copy()


# the walk, as in walk.py


def setting_text(net: Net, seed: int) -> str:
    """How the setting of a forecast is printed."""
    hidden = "x".join(str(size) for size in net.hidden)
    return f"hidden={hidden} epochs={net.epochs} batch={net.batch} seed={seed}"


def forecast_origin(
    usable: Sequence[PanelRow], origin: dt.date, settings: walk.Settings, net: Net
) -> list[walk.Forecast]:
    """The network's forecasts of the rows of one grid origin, without intervals: SPEC 23 steps
    1, 2, 4 and 5 with the network in place of ridge. There is no step 3: nothing is tuned."""
    rows = sorted((row for row in usable if row.origin == origin), key=lambda row: row.cik)
    train = walk.training_rows(usable, origin, settings)
    if len(train) < settings.min_train or not rows:
        return []
    X = walk.ridge_features(walk.features(train))
    X_new = walk.ridge_features(walk.features(rows))
    seed = seed_of(origin)
    changes = fit_predict(X, walk.targets(train), X_new, seed, net)
    text = setting_text(net, seed)
    result = []
    for row, change in zip(rows, changes, strict=True):
        value, notes = row.last_year + row.scale * float(change), ""
        if value < 0:
            value, notes = 0.0, "floored"
        result.append(walk.Forecast(origin, row.cik, MODEL, float(value), text, len(train), notes))
    return result


def add_intervals(
    rows: Mapping[tuple[dt.date, int], PanelRow],
    new: Sequence[walk.Forecast],
    earlier: Iterable[walk.Forecast],
    origin: dt.date,
    settings: walk.Settings,
) -> list[walk.Forecast]:
    """80% intervals from the network's own residuals at the calibration origins, with labels
    known by the origin (SPEC 24), where there are enough of them (IV-2)."""
    wanted = set(walk.calibration_origins(origin, settings))
    residuals = []
    for item in earlier:
        if item.origin not in wanted:
            continue
        row = rows[item.origin, item.cik]
        if row.label is not None and row.label_known <= origin:
            residuals.append((row.label - item.forecast) / row.scale)
    offsets = None
    if len(residuals) >= settings.min_interval:
        offsets = scorecard.conformal_offsets(np.array(residuals), min_n=settings.min_interval)
    result = []
    for item in new:
        if offsets is not None:
            scale = rows[item.origin, item.cik].scale
            lo80, hi80 = scorecard.conformal_interval(item.forecast, scale, offsets)
            item = replace(item, lo80=lo80, hi80=hi80, width=offsets[1] - offsets[0])
        result.append(replace(item, n_residuals=len(residuals)))
    return result


def grid_walk(
    grid_rows: Sequence[PanelRow],
    origins: Iterable[dt.date],
    settings: walk.Settings,
    net: Net | None = None,
) -> list[walk.Forecast]:
    """The network's forecasts of grid origins in order, with intervals from the earlier ones."""
    net = net or Net()
    usable = [row for row in grid_rows if is_grid(row.origin)]
    rows = {(row.origin, row.cik): row for row in usable}
    result: list[walk.Forecast] = []
    for origin in sorted(origins):
        if not is_grid(origin):
            raise AsFiledError(f"{origin} is not a grid origin")
        new = forecast_origin(usable, origin, settings, net)
        result += add_intervals(rows, new, result, origin, settings)
    return result


def backtest(
    grid_rows: Sequence[PanelRow],
    through: dt.date,
    settings: walk.Settings | None = None,
    net: Net | None = None,
) -> walk.Walk:
    """Burn-in and scored origins up to the end of the data, as walk.backtest does."""
    settings = settings or walk.Settings()
    rows = panel.mask_labels(grid_rows, through)
    origins = grid_origins(walk.BURN_IN[0], min(through, walk.SCORED[1]))
    forecasts = grid_walk(rows, origins, settings, net)
    result = walk.Walk(through, {(row.origin, row.cik): row for row in rows if is_grid(row.origin)})
    result.burn_in = [item for item in forecasts if item.origin <= walk.BURN_IN[1]]
    result.scored = [item for item in forecasts if item.origin >= walk.SCORED[0]]
    return result


def forecast_lines(walked: walk.Walk) -> list[tuple]:
    """Lines of the forecasts file: burn-in and scored origins, by origin and company."""
    lines = []
    for item in sorted([*walked.burn_in, *walked.scored], key=lambda f: (f.origin, f.cik)):
        row = walked.rows[item.origin, item.cik]
        values = {
            "data_through": walked.through,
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
            tuple(values[c] if c in values else getattr(item, c) for c in walk.FORECAST_COLUMNS)
        )
    return lines


def write_forecasts(walked: walk.Walk, path: Path) -> str:
    """Write the forecasts file, with the columns of reports/backtest_forecasts.csv. Returns its
    SHA-256."""
    write_csv(path, walk.FORECAST_COLUMNS, forecast_lines(walked))
    return walk.file_sha256(path)


# the measures


def _key(record: Mapping[str, Any]) -> tuple[str, int]:
    return record["origin"], record["cik"]


def _with_errors(record: Mapping[str, Any]) -> dict[str, Any]:
    """A scored row with its scaled error and whether its interval covered, as common_sample."""
    (q,) = scorecard.scaled_errors(record["actual"], record["forecast"], record["scale"])
    covered = None
    if record["lo80"] is not None:
        covered = record["lo80"] <= record["actual"] <= record["hi80"]
    return dict(record) | {"scaled_error": float(q), "covered": covered}


def comparison(
    models: Mapping[str, Sequence[Mapping[str, Any]]], model: str, against: str
) -> dict[str, Any]:
    """Scaled error of `against` minus that of `model` (above 0: `model` better), with the two-way
    bootstrap and the blocks of four, as the difference table of the five models."""
    mine, other = models[model], models[against]
    keys = [_key(r) for r in models[report.BASELINE]]
    if [_key(r) for r in mine] != keys or [_key(r) for r in other] != keys:
        raise AsFiledError(f"{model}, {against} and {report.BASELINE} do not have the same rows")
    delta, _, _ = report.error_matrix(
        models, lambda i: other[i]["scaled_error"] - mine[i]["scaled_error"]
    )
    two, blocks = bootstrap.two_way(delta), report.block_bootstrap(delta)
    return {
        "model": model,
        "against": against,
        "what": f"scaled error of {against} minus that of {model}; above 0: {model} better",
        "point": two.point,
        "lo": two.lo,
        "hi": two.hi,
        "lo_blocks_of_4": blocks.lo,
        "hi_blocks_of_4": blocks.hi,
        "n_origins": two.n_origins,
        "n_companies": two.n_companies,
        "n_cells": two.n_cells,
        "n_discarded": two.n_discarded,
    }


def coverage_line(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Coverage of the network's intervals with the same bootstrap, as the coverage table."""
    inside = sorted((row for row in rows if row["covered"] is not None), key=_key)
    if not inside:
        return {"model": MODEL, "rows": 0}
    matrix, _, _ = report.error_matrix(
        {report.BASELINE: inside}, lambda i: float(inside[i]["covered"])
    )
    result = bootstrap.two_way(matrix)
    return {
        "model": MODEL,
        "nominal": 0.8,
        "rows": len(inside),
        "coverage": result.point,
        "lo": result.lo,
        "hi": result.hi,
        "mean_width": float(np.mean([row["width"] for row in inside])),
        "n_origins": result.n_origins,
        "n_companies": result.n_companies,
    }


def summary_tables(
    preregistered: Sequence[Mapping[str, Any]], mine: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """The measures of docs/EXPLORATORY.md section 3, from the records of the two forecast files
    (`report.read_records`): six models on the common sample of the five where the network has a
    forecast."""
    scored_from = walk.SCORED[0].isoformat()
    ours = {_key(record): record for record in mine if record["origin"] >= scored_from}
    for record in preregistered:
        other = ours.get(_key(record))
        if other is not None and any(other[name] != record[name] for name in SAME_COLUMNS):
            raise AsFiledError(
                f"origin {record['origin']}, cik {record['cik']}: the row differs from the row of"
                " the pre-registered back-test; use the same panel and --data-through"
            )
    five = report.common_sample(preregistered)
    keys = {_key(row) for row in five}
    shared = keys & {key for key, record in ours.items() if record["actual"] is not None}
    sample = [row for row in five if _key(row) in shared]
    sample += [_with_errors(ours[key]) for key in sorted(shared)]
    overall = []
    parts = {"all": sample, "without_2020": [row for row in sample if row["year"] != "2020"]}
    for name, part in parts.items():
        models = report.by_model(part)
        for model in (*report.MODELS, MODEL):
            line = report.metrics(models[model], models[report.BASELINE])
            overall.append({"sample": name, "model": model} | {k: line[k] for k in report.METRICS})
    models = report.by_model(sample)
    return {
        "sample": {
            "preregistered_common_sample": len(keys),
            "rows": len(shared),
            "companies": len({cik for _, cik in shared}),
            "origins": len({origin for origin, _ in shared}),
            "mlp_rows_lost": len(keys - shared),
        },
        "overall": overall,
        "comparisons": [
            comparison(models, MODEL, against) for against in (report.PRIMARY, report.BASELINE)
        ],
        "coverage": coverage_line(models[MODEL]),
    }


# the command


def run(through: dt.date, out: Path, config: Config) -> int:
    """`scripts/exploratory_torch.py --data-through D`: the two files of docs/EXPLORATORY.md 4."""
    started = time.monotonic()
    walk.single_thread()
    torch = _torch()
    first = REPORTS / "backtest_forecasts.csv"
    preregistered = report.read_records(first)
    if not preregistered:
        raise UsageError("reports/backtest_forecasts.csv is missing; run: asfiled backtest")
    dates = sorted({record["data_through"] for record in preregistered})
    if dates != [through.isoformat()]:
        raise UsageError(
            f"the pre-registered back-test has data through {', '.join(dates)}; use that date"
        )
    meta = walk.panel_meta(config)
    walk.require_data(meta, through)
    walked = backtest(panel.read_panel(panel.panel_dir(config) / "panel_grid.csv"), through)
    digest = write_forecasts(walked, out / FORECASTS)
    tables = summary_tables(preregistered, report.read_records(out / FORECASTS))
    facts = {
        "label": LABEL,
        "rules": "docs/EXPLORATORY.md",
        "command": " ".join(["scripts/exploratory_torch.py", *sys.argv[1:]]),
        "data_through": through.isoformat(),
        "commit": git_commit(),
        "finished": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "seconds": round(time.monotonic() - started),
        "uv_lock_sha256": walk.file_sha256(ROOT / "uv.lock"),
        "panel": meta["panels"] | {"commit": meta["commit"], "through": meta["through"]},
        "platform": walk.platform_facts() | {"torch": torch.__version__},
        "network": {"model": MODEL, **asdict(Net()), "seed": "the origin as YYYYMMDD"},
        "files": {FORECASTS: digest, first.name: walk.file_sha256(first)},
    }
    path = out / SUMMARY
    text = json.dumps({"run": facts, "tables": tables}, indent=1)
    path.write_text(text + "\n", encoding="utf-8")
    for line in tables["overall"]:
        if line["sample"] == "all":
            print(f"{line['model']:<10} MASE {line['mase']:.6f}  rows {line['rows']}")
    for line in tables["comparisons"]:
        print(f"{line['what']}: {line['point']:.6f} ({line['lo']:.6f} to {line['hi']:.6f})")
    print(f"written: {out / FORECASTS}, {path} in {facts['seconds']} seconds")
    return 0
