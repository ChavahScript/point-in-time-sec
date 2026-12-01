"""Back-test: BK-T1 to BK-T4 (SPEC 23 and 25). They read the committed reports."""

from __future__ import annotations

import csv
import datetime as dt
import subprocess
from collections import Counter

import numpy as np
import pytest
from spec_support import ROOT, D

pytestmark = pytest.mark.m3_8

REPORTS = ROOT / "reports"
MODELS = {"last_year", "growth", "foster", "ridge", "trees"}
SCORED = [
    dt.date(year, month, 10)
    for year in range(2018, 2027)
    for month in (1, 4, 7, 10)
]  # fmt: skip


def read(name: str) -> list[dict[str, str]]:
    path = REPORTS / name
    assert path.exists(), f"reports/{name} does not exist yet (step 3.8)"
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module")
def forecasts() -> list[dict[str, str]]:
    return read("backtest_forecasts.csv")


def test_bk_t1_origins_and_keys(forecasts) -> None:
    assert len(SCORED) == 36
    assert sorted({D(row["origin"]) for row in forecasts}) == SCORED
    keys = Counter((row["origin"], row["cik"], row["model"]) for row in forecasts)
    assert max(keys.values()) == 1
    assert {row["model"] for row in forecasts} == MODELS
    assert len({row["data_through"] for row in forecasts}) == 1
    assert all(float(row["forecast"]) >= 0 for row in forecasts)


def common(forecasts: list[dict[str, str]]) -> dict[str, dict[tuple, dict[str, str]]]:
    """WF-6: all five models have a forecast and a label exists."""
    by_key: dict[tuple, dict[str, dict[str, str]]] = {}
    for row in forecasts:
        by_key.setdefault((row["origin"], int(row["cik"])), {})[row["model"]] = row
    kept = {k: v for k, v in by_key.items() if set(v) == MODELS and v["ridge"]["actual"]}
    return {model: {k: v[model] for k, v in kept.items()} for model in MODELS}


def column(rows: dict[tuple, dict[str, str]], name: str) -> np.ndarray:
    return np.array([float(rows[key][name]) for key in sorted(rows)])


@pytest.mark.needs_data
def test_bk_t2_last_year_from_the_panel(forecasts) -> None:
    from asfiled import panel
    from asfiled.config import load_config

    path = panel.panel_file(load_config(), D("2026-10-10"))
    if not path.exists():
        pytest.skip("needs the panel file (asfiled panel build)")
    rows = {(row.origin.isoformat(), row.cik): row for row in panel.read_panel(path)}
    sample = common(forecasts)["last_year"]
    assert sample
    errors = []
    for key, line in sample.items():
        row = rows[key]
        error = abs(row.label - row.last_year) / row.scale
        assert abs(float(line["actual"]) - float(line["forecast"])) / float(
            line["scale"]
        ) == pytest.approx(error, rel=1e-12)
        errors.append(error)
    overall = {(r["sample"], r["model"]): r for r in read("backtest_overall.csv")}
    table = overall["all", "last_year"]
    assert int(table["rows"]) == len(errors)
    assert float(table["mase"]) == pytest.approx(np.mean(errors), rel=1e-9)


def test_bk_t3_overall_table(forecasts) -> None:
    from asfiled.core import scorecard as sc

    sample = common(forecasts)
    overall = {(r["sample"], r["model"]): r for r in read("backtest_overall.csv")}
    base = sc.scaled_errors(
        column(sample["last_year"], "actual"),
        column(sample["last_year"], "forecast"),
        column(sample["last_year"], "scale"),
    )
    for model in MODELS:
        rows = sample[model]
        actual, forecast = column(rows, "actual"), column(rows, "forecast")
        q = sc.scaled_errors(actual, forecast, column(rows, "scale"))
        table = overall["all", model]
        assert int(table["rows"]) == len(q)
        assert float(table["mase"]) == pytest.approx(sc.mase(q), rel=1e-9)
        assert float(table["median_scaled_error"]) == pytest.approx(np.median(q), rel=1e-9)
        if model != "last_year":
            assert float(table["win_rate"]) == pytest.approx(sc.win_rate(q, base), rel=1e-9)
        last = column(rows, "last_year")
        relative = sc.relative_error(actual[last > 0], forecast[last > 0], last[last > 0])
        assert float(table["median_relative_error"]) == pytest.approx(np.median(relative), rel=1e-9)
        with_interval = {k: r for k, r in rows.items() if r["lo80"]}
        assert int(table["intervals"]) == len(with_interval)
        if with_interval:
            found = sc.coverage(
                column(with_interval, "actual"),
                column(with_interval, "lo80"),
                column(with_interval, "hi80"),
            )
            assert float(table["coverage"]) == pytest.approx(found, rel=1e-9)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_bk_t4_rules_before_results() -> None:
    added = {
        name: git("log", "--diff-filter=A", "--format=%H", "--reverse", "--", name).split()
        for name in ("docs/rules/PREREG.md", "reports/backtest_forecasts.csv")
    }
    assert added["docs/rules/PREREG.md"], "the rules are not committed"
    assert added["reports/backtest_forecasts.csv"], "no back-test is committed yet"
    rules = added["docs/rules/PREREG.md"][0]
    results = added["reports/backtest_forecasts.csv"][0]
    assert rules != results
    done = subprocess.run(
        ["git", "merge-base", "--is-ancestor", rules, results], cwd=ROOT, check=False
    )
    assert done.returncode == 0
