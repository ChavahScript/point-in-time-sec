"""Harness, intervals and back-test files (SPEC 22 to 24)."""

from __future__ import annotations

import datetime as dt
from dataclasses import replace

import numpy as np
import pytest

from asfiled import panel, report, walk
from asfiled.core import scorecard
from asfiled.report_basic import read_csv, write_csv

pytestmark = pytest.mark.m3_6
D = dt.date.fromisoformat
LOW = walk.Settings(min_train=40, min_fit=20, min_interval=40)


def test_limit_of_training_rows(invented_rows) -> None:
    rows = invented_rows(25, panel.grid_origins(D("2014-10-10"), D("2020-10-10")))
    day = D("2020-10-10")
    train = walk.training_rows(rows, day, walk.Settings())
    here = [row for row in rows if row.origin == day]
    assert len(train) >= 500
    for n, models in ((499, 3), (500, 5)):
        made = walk.forecast_origin([*train[:n], *here], here, day, walk.Settings())
        assert len({item.model for item in made}) == models
        assert len(made) == models * len(here)


def test_training_sets(invented_rows) -> None:
    rows = invented_rows(6, panel.grid_origins(D("2014-10-10"), D("2018-01-10")))
    day = D("2018-01-10")
    train = walk.training_rows(rows, day, LOW)
    assert max(row.label_known for row in train) <= day
    assert max(row.origin for row in train) == D("2017-10-10")
    fit, held_out = walk.tuning_split(train, LOW)
    assert sorted({row.origin for row in held_out}) == [
        D("2017-01-10"),
        D("2017-04-10"),
        D("2017-07-10"),
        D("2017-10-10"),
    ]
    assert max(row.label_known for row in fit) <= D("2017-01-10")
    assert all(row.origin < D("2017-01-10") for row in fit)


def test_ties_go_to_the_stronger_setting() -> None:
    assert walk.best_setting([1.0, 1.0, 1.0, 1.0, 1.0], walk.RIDGE_GRID) == 1000
    assert walk.best_setting([2.0, 1.0, 1.0, 3.0, 1.0], walk.RIDGE_GRID) == 100
    assert walk.best_setting([1.0] * 6, walk.TREES_GRID) == (7, 0.05)
    assert walk.best_setting([2.0, 1.0, 1.0, 1.0, 1.0, 1.0], walk.TREES_GRID) == (7, 0.10)
    assert sorted(walk.RIDGE_GRID) == [0.1, 1, 10, 100, 1000]
    assert len(walk.TREES_GRID) == 6


def test_targets_are_clipped_in_training_only(invented_rows, monkeypatch) -> None:
    rows = invented_rows(30, panel.grid_origins(D("2014-10-10"), D("2016-07-10")))
    train = walk.training_rows(rows, D("2016-07-10"), LOW)
    X, z = walk.features(train), walk.targets(train)
    wild = z.copy()
    wild[:20] = 100 * np.sign(z[:20])
    limited = np.clip(wild, -5, 5)
    for model, setting in (("ridge", 1.0), ("trees", (7, 0.1))):
        made = walk.predict_with(model, setting, X, wild, X)
        assert np.array_equal(made, walk.predict_with(model, setting, X, limited, X))
    far = [replace(row, label=row.last_year + 100 * row.scale) for row in train]
    guess = {1000.0: 5.0, 100.0: 8.0, 10.0: 4.0, 1.0: 3.0, 0.1: 2.0}
    monkeypatch.setattr(
        walk, "predict_with", lambda model, setting, X, z, new: np.full(len(new), guess[setting])
    )
    assert walk.tune("ridge", far, LOW) == (100.0, False)


def test_default_settings_with_few_fitting_rows(invented_rows) -> None:
    rows = invented_rows(30, panel.grid_origins(D("2014-10-10"), D("2016-07-10")))
    train = walk.training_rows(rows, D("2016-07-10"), LOW)
    assert walk.tune("ridge", train, walk.Settings()) == (10.0, True)
    assert walk.tune("trees", train, walk.Settings()) == ((7, 0.05), True)
    assert walk.tune("ridge", train, LOW)[1] is False


def test_floor_and_fallbacks(invented_rows) -> None:
    (row,) = invented_rows(1, [D("2018-01-10")])
    falling = replace(row, y=(*range(200, 190, -1), *([100.0, 90, 80, 70, 4, 3, 2, 1, 0.5, 0.2])))
    made = walk.forecast_origin([], [falling], row.origin, LOW)
    assert all(item.forecast >= 0 for item in made)
    by_model = {item.model: item for item in made}
    assert by_model["growth"].fallbacks == "growth_limited"
    stored = walk._store(row, "ridge", -3.0, "alpha=10", 500, ["default_setting"])
    assert (stored.forecast, stored.fallbacks) == (0.0, "default_setting floored")
    steady = replace(row, y=tuple(100.0 + 5 * (k // 4) for k in range(20)))
    made = walk.forecast_origin([], [steady], row.origin, LOW)
    assert made[2].fallbacks == "no_ar1"


def test_intervals_come_from_the_eight_origins_before(invented_rows) -> None:
    day = D("2018-01-10")
    assert walk.calibration_origins(day, walk.Settings()) == panel.grid_origins(*walk.BURN_IN)
    origins = panel.grid_origins(D("2015-07-10"), day)
    rows = invented_rows(30, origins)
    made = walk.grid_walk(rows, origins, walk.Settings(min_interval=200, min_train=10**6))
    table = {(row.origin, row.cik): row for row in rows}
    here = [item for item in made if item.origin == day]
    used = []
    for item in made:
        row = table[item.origin, item.cik]
        before = D("2016-01-10") <= item.origin < day and row.label_known <= day
        if item.model == "foster" and before:
            used.append((row.label - item.forecast) / row.scale)
    low, high = scorecard.conformal_offsets(np.array(used))
    for item in here:
        if item.model == "foster":
            scale = table[day, item.cik].scale
            assert item.lo80 == max(0.0, item.forecast + scale * low)
            assert item.hi80 == item.forecast + scale * high
            assert (item.width, item.n_residuals) == (high - low, len(used))
    first = [item for item in made if item.origin == origins[0]]
    assert all(item.lo80 is None and item.n_residuals == 0 for item in first)


def test_sets_of_the_extra_origin(invented_rows) -> None:
    """PN-T6."""
    day = panel.EXTRA_ORIGIN
    rows = invented_rows(5, [*panel.grid_origins(D("2014-10-10"), D("2026-10-10")), day])
    early = [
        replace(row, label_known=row.origin + dt.timedelta(days=30)) if row.label else row
        for row in rows
    ]
    train = walk.training_rows(early, day, walk.Settings())
    assert max(row.origin for row in train) == D("2026-10-10")
    _, held_out = walk.tuning_split(train, walk.Settings())
    assert sorted({row.origin for row in held_out}) == panel.grid_origins(
        D("2026-01-10"), D("2026-10-10")
    )
    calibration = walk.calibration_origins(day, walk.Settings())
    assert calibration == panel.grid_origins(D("2025-01-10"), D("2026-10-10"))


def test_the_extra_origin_changes_no_grid_forecast(invented_rows) -> None:
    """WF-T5, the origin 2027-01-10 included."""
    grid = invented_rows(12, panel.grid_origins(D("2023-10-10"), D("2027-01-10")))
    extra = [
        replace(row, label_known=D("2026-12-20"), label=row.label * 3)
        for row in invented_rows(12, [panel.EXTRA_ORIGIN])
    ]
    origins = panel.grid_origins(D("2025-07-10"), D("2027-01-10"))
    plain = walk.grid_walk(grid, origins, LOW)
    mixed = walk.grid_walk(sorted([*grid, *extra], key=lambda r: (r.origin, r.cik)), origins, LOW)
    assert repr(mixed) == repr(plain)
    assert {item.model for item in plain if item.origin == origins[-1]} == set(walk.MODELS)
    day = D("2027-01-10")
    both = [*grid, *extra]
    assert repr(walk.live(both, both, day, LOW)) == repr(walk.live(grid, grid, day, LOW))
    assert walk.training_rows(both, day, LOW) == walk.training_rows(grid, day, LOW)
    extra_made, _ = walk.live(grid, extra, panel.EXTRA_ORIGIN, LOW)
    assert {item.origin for item in extra_made} == {panel.EXTRA_ORIGIN}
    assert {item.model for item in extra_made} == set(walk.MODELS)
    assert all(item.lo80 is not None for item in extra_made)


def test_a_later_end_of_the_data_changes_no_forecast(invented_rows, tmp_path) -> None:
    """WF-T6 and WF-T2."""
    rows = invented_rows(12, panel.grid_origins(D("2016-01-10"), D("2018-10-10")))
    ends = (D("2018-10-10"), D("2018-11-10"), D("2018-11-10"))
    walks = [walk.backtest(rows, end, LOW) for end in ends]
    assert repr(walks[0].scored) == repr(walks[1].scored)
    assert repr(walks[0].burn_in) == repr(walks[1].burn_in)
    files = []
    for i, made in enumerate(walks):
        path = tmp_path / f"{i}.csv"
        write_csv(path, walk.FORECAST_COLUMNS, walk.forecast_lines(made, made.scored))
        files.append(path)
    assert files[1].read_bytes() == files[2].read_bytes()
    first, later = read_csv(files[0]), read_csv(files[1])
    added = 0
    for a, b in zip(first, later, strict=True):
        assert (a.pop("data_through"), b.pop("data_through")) == ("2018-10-10", "2018-11-10")
        if a != b:
            assert (a["actual"], a["label_known"], a["no_outcome"]) == ("", "", "late")
            added += 1
        for name in ("actual", "label_known", "no_outcome"):
            del a[name], b[name]
        assert a == b
    assert added


def test_where_files_go(tmp_path) -> None:
    assert walk.output_folder(D("2026-12-10"), tmp_path) == tmp_path
    line = ["2026-12-10"] + [""] * (len(walk.FORECAST_COLUMNS) - 1)
    write_csv(tmp_path / "backtest_forecasts.csv", walk.FORECAST_COLUMNS, [line])
    assert walk.output_folder(D("2026-12-10"), tmp_path) == tmp_path
    assert walk.output_folder(D("2027-01-10"), tmp_path) == tmp_path / "backtest_2027-01-10"


def test_back_test_files(invented_rows, tmp_path) -> None:
    """BK-T1 to BK-T3 on invented rows: keys, the baseline, and tables from the file alone."""
    rows = invented_rows(16, panel.grid_origins(D("2016-01-10"), D("2019-10-10")))
    rows = [
        replace(r, label=None, label_known=None, label_reason="late") if i % 50 == 0 else r
        for i, r in enumerate(rows)
    ]
    made = walk.backtest(rows, D("2020-03-31"), LOW)
    folder = tmp_path / "a"
    hashes = walk.write_backtest(made, folder)
    again = walk.write_backtest(walk.backtest(rows, D("2020-03-31"), LOW), tmp_path / "b")
    assert hashes == again
    lines = read_csv(folder / "backtest_forecasts.csv")
    keys = [(line["origin"], line["cik"], line["model"]) for line in lines]
    assert len(keys) == len(set(keys)) == 8 * 16 * 5
    table = {(row.origin.isoformat(), str(row.cik)): row for row in rows}
    overall = {
        line["model"]: line
        for line in read_csv(folder / "backtest_overall.csv")
        if line["sample"] == "all"
    }
    assert list(overall) == list(walk.MODELS)
    errors = []
    for line in lines:
        row = table[line["origin"], line["cik"]]
        if line["model"] == "last_year":
            assert float(line["forecast"]) == row.y[-4]
            if row.label is not None:
                errors.append(abs(row.label - row.y[-4]) / row.scale)
    assert float(overall["last_year"]["mase"]) == pytest.approx(np.mean(errors), rel=1e-12)
    assert int(overall["last_year"]["rows"]) == len(errors)
    assert overall["last_year"]["win_rate"] == ""
    loses = read_csv(folder / "backtest_samples.csv")
    assert {line["common_sample"] for line in loses} == {str(len(errors))}
    assert all(int(line["no_outcome"]) == 8 * 16 - len(errors) for line in loses)
    assert len(read_csv(folder / "backtest_sector.csv")) == 8 * 5
    assert {line["year"] for line in read_csv(folder / "backtest_year.csv")} == {"2018", "2019"}
    difference = read_csv(folder / "backtest_difference.csv")
    assert [line["model"] for line in difference] == ["ridge", "trees", "foster", "growth"]
    gap = float(overall["last_year"]["mase"]) - float(overall["ridge"]["mase"])
    assert float(difference[0]["point"]) == pytest.approx(gap, abs=1e-12)
    header, combined = report.combined(
        report.backtest_tables(report.read_records(folder / "backtest_forecasts.csv")),
        D("2020-03-31"),
    )
    assert all(len(line) == len(header) for line in combined)


def test_common_sample_needs_all_five_models() -> None:
    def record(model: str, cik: int, actual: float | None = 10.0) -> dict:
        return {
            "origin": "2018-01-10",
            "cik": cik,
            "model": model,
            "actual": actual,
            "forecast": 9.0,
            "scale": 2.0,
            "lo80": 8.0,
            "hi80": 9.5,
        }

    records = [record(model, 1) for model in walk.MODELS]
    records += [record(model, 2) for model in walk.MODELS[:4]]
    records += [record(model, 3, None) for model in walk.MODELS]
    sample = report.common_sample(records)
    assert [(row["cik"], row["scaled_error"], row["covered"]) for row in sample] == [
        (1, 0.5, False)
    ] * 5


def test_block_bootstrap() -> None:
    delta = np.full((10, 5), 0.25)
    result = report.block_bootstrap(delta, 50)
    assert (result.point, result.lo, result.hi, result.n_origins) == (0.25, 0.25, 0.25, 10)
    rng = np.random.default_rng(3)
    shocks = np.repeat(rng.normal(0, 1, (9, 1)), 4, axis=0) + rng.normal(0, 0.1, (36, 40))
    wide = report.block_bootstrap(shocks, 300)
    narrow = report.bootstrap.two_way(shocks, 300)
    assert wide.hi - wide.lo > narrow.hi - narrow.lo


@pytest.mark.m2_9
def test_leak_numbers_equal_the_sql(load_fixtures) -> None:
    """The fact part in Python against core.leak_table, on two fixtures in one store."""
    conn = load_fixtures("leak_toy", "adbe_fy2025", "msft_fy2017")
    d0, d1 = D("2016-01-31"), D("2026-09-30")
    ciks = [6, 796343, 789019]
    (header, rows), (_, groups) = report.leak_rows(conn, ciks, d0, d1)
    want = conn.execute(
        "select clock, cells, differ, early_period, late_period, other_value, facts, early_facts,"
        " median_days_early, p90_days_early from core.leak_table(%s, %s, %s)",
        (ciks, d0, d1),
    ).fetchall()
    assert [row[0] for row in rows] == [row[0] for row in want]
    for mine, theirs in zip(rows, want, strict=True):
        assert mine[1:8] == theirs[1:8]
        for a, b in zip(mine[8:], theirs[8:], strict=True):
            assert (a is None) == (b is None)
            assert a is None or a == pytest.approx(float(b))
    assert len(header) == 10
    assert len(groups) == 12


def test_restated_shares() -> None:
    rows = report.restated_rows([("trade", 100, 100), ("trade", 100, 110), ("health", 0, 5)])
    assert rows == [
        ("all", 3, 2, 66.6667, 10.0),
        ("health", 1, 1, 100.0, None),
        ("trade", 2, 1, 50.0, 10.0),
    ]
