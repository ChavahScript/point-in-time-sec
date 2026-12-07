"""Exploratory network, added after pre-registration: EX-T1 to EX-T8 (docs/EXPLORATORY.md).

Not a step of the plan. Run with: uv run --group exploratory pytest -q -m m5_1
The store of PL-T1 and PL-T2 and the checks P10 and P11 come from tests/spec/test_m3_6.py,
unchanged; here the forecasts are those of the network.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import platform
import random
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest
import spec_support as s
from panel_support import invented_rows, origins_from, quick
from spec_support import ROOT, D

pytestmark = pytest.mark.m5_1

REPORTS = ROOT / "reports"
FIVE = ("last_year", "growth", "foster", "ridge", "trees")
SCORED_FROM = "2018-01-10"


def problem(n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Five columns and z = 0.8 x1 - 0.5 x2 with a little noise."""
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 5))
    return X, 0.8 * X[:, 0] - 0.5 * X[:, 1] + rng.normal(scale=0.1, size=n)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# EX-T1 the network alone


def test_ex_t1_the_seed_decides_the_numbers() -> None:
    from asfiled import exploratory

    X, z = problem(300, 1)
    net = exploratory.Net(epochs=20)
    one = exploratory.fit_predict(X, z, X[:40], 7, net)
    two = exploratory.fit_predict(X, z, X[:40], 7, net)
    other = exploratory.fit_predict(X, z, X[:40], 8, net)
    assert one.dtype == np.float64
    assert one.shape == (40,)
    assert one.tobytes() == two.tobytes()
    assert not np.array_equal(one, other)


def test_ex_t1_it_learns_a_plain_relation() -> None:
    from asfiled import exploratory

    X, z = problem(2000, 2)
    X_new, z_new = problem(500, 3)
    error = np.abs(exploratory.fit_predict(X, z, X_new, 1) - z_new).mean()
    assert error < 0.25 * np.abs(z_new).mean()


def test_ex_t1_targets_are_clipped_in_training() -> None:
    """Most targets lie beyond [-5, 5], and the fit is long enough for the forecasts to pass 5:
    the absolute error gives the same gradient for any target beyond a forecast, so a short fit
    could not tell whether the targets were clipped."""
    from asfiled import exploratory

    X = problem(300, 4)[0]
    far = 10 * X[:, 0]
    assert (np.abs(far) > 5).mean() > 0.5
    net = exploratory.Net(epochs=100)
    assert (
        exploratory.fit_predict(X, far, X, 3, net).tobytes()
        == exploratory.fit_predict(X, np.clip(far, -5, 5), X, 3, net).tobytes()
    )


def test_ex_t1_a_forecast_does_not_depend_on_other_new_rows() -> None:
    """WF-2: columns are scaled with the training rows, never with the rows to forecast."""
    from asfiled import exploratory

    X, z = problem(300, 5)
    new = problem(40, 6)[0]
    other = new.copy()
    other[7:] *= 1000
    net = exploratory.Net(epochs=20)
    one = exploratory.fit_predict(X, z, new, 3, net)
    two = exploratory.fit_predict(X, z, other, 3, net)
    assert one[:7].tobytes() == two[:7].tobytes()
    assert not np.array_equal(one[7:], two[7:])


def test_ex_t1_inputs_stay_and_bad_inputs_are_refused() -> None:
    from asfiled import exploratory

    X, z = problem(100, 7)
    kept = (X.copy(), z.copy())
    net = exploratory.Net(epochs=2)
    exploratory.fit_predict(X, z, X[:5], 1, net)
    assert np.array_equal(X, kept[0])
    assert np.array_equal(z, kept[1])
    holed = X.copy()
    holed[3, 2] = math.nan
    endless = z.copy()
    endless[0] = math.inf
    for bad in (
        (holed, z, X),
        (X, endless, X),
        (X, z, holed),
        (X, z[:-1], X),
        (X, z, X[:, :4]),
        (X[:1], z[:1], X),
    ):
        with pytest.raises(ValueError, match=r"shapes|finite|fewer"):
            exploratory.fit_predict(*bad, 1, net)


def test_ex_t1_torch_settings_are_restored() -> None:
    import torch

    from asfiled import exploratory

    X, z = problem(100, 8)
    before = torch.get_num_threads()
    torch.set_num_threads(2)
    try:
        strict = torch.are_deterministic_algorithms_enabled()
        state = torch.random.get_rng_state()
        exploratory.fit_predict(X, z, X[:5], 1, exploratory.Net(epochs=2))
        assert torch.get_num_threads() == 2
        assert torch.are_deterministic_algorithms_enabled() == strict
        assert torch.equal(torch.random.get_rng_state(), state)
    finally:
        torch.set_num_threads(before)


# EX-T8 the harness around the network


def test_ex_t8_the_harness_of_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """500 training rows are needed, a forecast below zero becomes zero, each origin its seed."""
    from asfiled import exploratory, panel, walk

    day = D("2020-10-10")
    rows = invented_rows(panel.grid_origins(D("2014-10-10"), day), 25)
    train = walk.training_rows(rows, day, walk.Settings())
    here = [row for row in rows if row.origin == day]
    assert len(train) >= 500
    seeds = []

    def falling(X, z, X_new, seed, net=None):
        seeds.append(seed)
        return np.full(len(X_new), -100.0)

    monkeypatch.setattr(exploratory, "fit_predict", falling)
    net = exploratory.Net()
    assert exploratory.forecast_origin([*train[:499], *here], day, walk.Settings(), net) == []
    made = exploratory.forecast_origin([*train[:500], *here], day, walk.Settings(), net)
    assert [item.cik for item in made] == sorted(row.cik for row in here)
    assert {item.model for item in made} == {exploratory.MODEL}
    assert {item.forecast for item in made} == {0.0}
    assert {item.fallbacks for item in made} == {"floored"}
    assert {item.n_train for item in made} == {500}
    assert seeds == [20201010]
    assert {item.setting for item in made} == {"hidden=32x32 epochs=100 batch=256 seed=20201010"}


# EX-T2 two runs


def mlp_backtest(rows: Sequence[Any], through: str) -> Any:
    from asfiled import exploratory

    return exploratory.backtest(rows, D(through), quick())


IN_A_NEW_PROCESS = """
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from panel_support import invented_rows, origins_from, quick
from spec_support import D

from asfiled import exploratory

rows = invented_rows(origins_from("2016-01-10", 13), 12)
walked = exploratory.backtest(rows, D("2019-03-31"), quick())
print(exploratory.write_forecasts(walked, Path(sys.argv[2])))
"""


@pytest.mark.slow
def test_ex_t2_two_runs_give_the_same_bytes(tmp_path: Path) -> None:
    from asfiled import exploratory
    from asfiled.report_basic import read_csv

    rows = invented_rows(origins_from("2016-01-10", 13), 12)
    one = exploratory.write_forecasts(mlp_backtest(rows, "2019-03-31"), tmp_path / "one.csv")
    two = exploratory.write_forecasts(mlp_backtest(list(rows), "2019-03-31"), tmp_path / "two.csv")
    assert one == two == sha256(tmp_path / "one.csv")
    assert (tmp_path / "one.csv").read_bytes() == (tmp_path / "two.csv").read_bytes()
    lines = read_csv(tmp_path / "one.csv")
    assert {line["model"] for line in lines} == {exploratory.MODEL}
    assert any(line["origin"] >= SCORED_FROM for line in lines)
    assert any(line["lo80"] for line in lines if line["origin"] >= SCORED_FROM)
    support = str(ROOT / "tests" / "support")
    for name in ("first.csv", "second.csv"):
        done = subprocess.run(
            [sys.executable, "-c", IN_A_NEW_PROCESS, support, str(tmp_path / name)],
            capture_output=True,
            text=True,
            check=False,
            env=os.environ.copy(),
        )
        assert done.returncode == 0, done.stderr
        assert done.stdout.split()[-1] == one
        assert (tmp_path / name).read_bytes() == (tmp_path / "one.csv").read_bytes()


# EX-T3 and EX-T4 planted leaks, with the network in the harness


@pytest.fixture
def days(load_fixtures):
    return load_fixtures()


@pytest.fixture(scope="module")
def m3_6() -> ModuleType:
    """tests/spec/test_m3_6.py, for the store generator of PL-T1 and PL-T2 and P11."""
    path = ROOT / "tests" / "spec" / "test_m3_6.py"
    spec = importlib.util.spec_from_file_location("m3_6_of_the_exploratory_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mlp_forecasts_at(
    db, m3_6: ModuleType, docs: Sequence[Any], origins: Sequence[dt.date], options: Any,
    leak_at: dt.date | None = None,
) -> tuple[list[Any], list[Any]]:  # fmt: skip
    """As forecasts_at of M3.6, with the network's harness: its forecasts at the last origin."""
    from asfiled import exploratory, panel

    s.store(db, docs)
    m3_6.members(db, sorted({d.cik for d in docs}), m3_6.COHORTS)
    t = origins[-1]
    through = t + dt.timedelta(days=400)
    built = panel.build(db, origins, through, **({"leak_features_at": leak_at} if leak_at else {}))
    made = exploratory.grid_walk(built.rows, origins, options)
    return [item for item in made if item.origin == t], built.rows


def mlp_p10_holds(
    db, m3_6: ModuleType, docs: Sequence[Any], origins: Sequence[dt.date], options: Any
) -> bool:
    """P10 on the network's forecasts at the last origin: facts after it are multiplied by 10."""
    t = origins[-1]
    before, _ = mlp_forecasts_at(db, m3_6, docs, origins, options)
    changed = m3_6.change_after(docs, t, "times_ten", s.closed_days())
    after, _ = mlp_forecasts_at(db, m3_6, changed, origins, options)
    assert before
    return repr(before) == repr(after)


def origin_with_a_late_label(rows: Sequence[Any], origins: Sequence[dt.date]) -> dt.date | None:
    """The last origin T at which the network forecasts and an earlier row's label was known only
    after T, so that a leak of labels can show."""
    from asfiled import walk

    found = None
    for t in origins:
        late = any(
            row.origin < t and row.label_known is not None and row.label_known > t for row in rows
        )
        if late and len(walk.training_rows(rows, t, quick())) >= quick().min_train:
            found = t
    return found


@pytest.mark.slow
def test_ex_t3_planted_leak_of_labels(days, m3_6: ModuleType) -> None:
    """PL-T1 with the network: P10 fails on its forecasts, and P11 fails."""
    docs = m3_6.random_store(random.Random(7), 8, 24)
    origins = origins_from("2015-04-10", 8)
    honest, leaky = quick(), quick(leak_labels=True)
    _, rows = mlp_forecasts_at(days, m3_6, docs, origins, honest)
    t = origin_with_a_late_label(rows, origins)
    assert t is not None, "the store cannot show a leak of labels"
    upto = [origin for origin in origins if origin <= t]
    assert mlp_p10_holds(days, m3_6, docs, upto, honest)
    assert m3_6.p11_holds(rows, upto, honest)
    assert not mlp_p10_holds(days, m3_6, docs, upto, leaky)
    assert not m3_6.p11_holds(rows, upto, leaky)


@pytest.mark.slow
def test_ex_t4_planted_leak_of_features(days, m3_6: ModuleType) -> None:
    """PL-T2 with the network: P11 fails on the training rows it is fitted on."""
    from asfiled import walk

    docs = m3_6.random_store(random.Random(7), 8, 24)
    origins = origins_from("2015-04-10", 8)
    t = origins[-1]
    made, rows = mlp_forecasts_at(days, m3_6, docs, origins, quick())
    assert made
    assert m3_6.p11_holds(rows, origins, quick())
    made, leaked = mlp_forecasts_at(days, m3_6, docs, origins, quick(), leak_at=t)
    fitted_on = walk.training_rows(leaked, t, quick())
    assert {item.n_train for item in made} == {len(fitted_on)}
    assert any(row.features_known > row.origin for row in fitted_on)
    assert not m3_6.p11_holds(leaked, origins, quick())


# EX-T5 outside the pre-registered models


def test_ex_t5_the_five_models_and_the_lock_do_not_know_the_network() -> None:
    from asfiled import report

    assert report.MODELS == FIVE
    names = ("walk.py", "lock.py", "score.py", "report.py", "panel.py", "cli.py", "dashboard.py")
    for name in names:
        text = (ROOT / "src" / "asfiled" / name).read_text(encoding="utf-8")
        for word in ("exploratory", "torch", "mlp"):
            assert word not in text, (name, word)


# EX-T6 and EX-T7 the summary


def five_and_mlp(tmp_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Forecasts of the five models and of the network on invented rows, read back from files."""
    from asfiled import exploratory, report, walk
    from asfiled.report_basic import write_csv

    rows = invented_rows(origins_from("2016-01-10", 13), 40)
    through = D("2019-03-31")
    five = walk.backtest(rows, through, quick())
    write_csv(tmp_path / "five.csv", walk.FORECAST_COLUMNS, walk.forecast_lines(five, five.scored))
    exploratory.write_forecasts(exploratory.backtest(rows, through, quick()), tmp_path / "mlp.csv")
    return report.read_records(tmp_path / "five.csv"), report.read_records(tmp_path / "mlp.csv")


def errors_of(records: Sequence[dict[str, Any]]) -> np.ndarray:
    from asfiled.core import scorecard

    return scorecard.scaled_errors(
        [r["actual"] for r in records],
        [r["forecast"] for r in records],
        [r["scale"] for r in records],
    )


def matrix(keys: Sequence[tuple[str, int]], values: np.ndarray) -> np.ndarray:
    """One row per origin, one column per company, NaN where there is no row."""
    origins = sorted({origin for origin, _ in keys})
    companies = sorted({cik for _, cik in keys})
    table = np.full((len(origins), len(companies)), np.nan)
    for (origin, cik), value in zip(keys, values, strict=True):
        table[origins.index(origin), companies.index(cik)] = value
    return table


@pytest.mark.slow
def test_ex_t6_the_summary_applies_the_scorecard_functions(tmp_path: Path) -> None:
    from asfiled import exploratory, report
    from asfiled.core import bootstrap, scorecard

    preregistered, mine = five_and_mlp(tmp_path)
    tables = exploratory.summary_tables(preregistered, mine)
    sample = report.common_sample(preregistered)
    header, lines = report.overall_table(sample)
    expected = [dict(zip(header, line, strict=True)) for line in lines]
    assert [line for line in tables["overall"] if line["model"] in FIVE] == expected
    assert tables["sample"]["mlp_rows_lost"] == 0

    keys = sorted({(r["origin"], r["cik"]) for r in sample})
    by_key = {(r["origin"], r["cik"]): r for r in mine}
    ours = [by_key[key] for key in keys]
    base = {(r["origin"], r["cik"]): r for r in sample if r["model"] == "last_year"}
    ridge = {(r["origin"], r["cik"]): r for r in sample if r["model"] == "ridge"}
    q = errors_of(ours)
    q_base = errors_of([base[key] for key in keys])
    q_ridge = errors_of([ridge[key] for key in keys])
    (line,) = [x for x in tables["overall"] if x["model"] == "mlp" and x["sample"] == "all"]
    assert line["rows"] == len(keys)
    assert line["mase"] == scorecard.mase(q)
    assert line["median_scaled_error"] == float(np.median(q))
    assert line["win_rate"] == scorecard.win_rate(q, q_base)
    inside = [r for r in ours if r["lo80"] is not None]
    assert line["coverage"] == scorecard.coverage(
        [r["actual"] for r in inside], [r["lo80"] for r in inside], [r["hi80"] for r in inside]
    )
    for name, other in (("ridge", q_ridge), ("last_year", q_base)):
        result = bootstrap.two_way(matrix(keys, other - q))
        (found,) = [x for x in tables["comparisons"] if x["against"] == name]
        assert (found["point"], found["lo"], found["hi"]) == (result.point, result.lo, result.hi)
        assert found["n_cells"] == len(keys)


BOUNDS = ("lo", "hi", "lo_blocks_of_4", "hi_blocks_of_4")


def on_the_run_platform(recorded: dict[str, str]) -> bool:
    """This platform is the run's: the same system, machine and NumPy version (EXPLORATORY 5)."""
    here = {"system": platform.platform(), "machine": platform.machine(), "numpy": np.__version__}
    return all(recorded[key] == value for key, value in here.items())


def equal(ours: Any, theirs: Any, path: tuple[str | int, ...], loose: bool) -> bool:
    """==, except that with loose a bound of an entry of `comparisons` may differ by 1e-9 of the
    larger magnitude: its last bits come from BLAS sums (EXPLORATORY 4)."""
    bound = len(path) == 3 and path[0] == "comparisons" and path[2] in BOUNDS
    if loose and bound and isinstance(ours, float) and isinstance(theirs, float):
        return math.isclose(ours, theirs, rel_tol=1e-9, abs_tol=0.0)
    return ours == theirs


def differences(ours: Any, theirs: Any, path: tuple[str | int, ...], loose: bool) -> list[str]:
    """Each path where the recomputed tables (ours) and the committed ones (theirs) differ, with
    both values. A dict with other keys or a list of another length is one such path."""
    if isinstance(ours, dict) and isinstance(theirs, dict) and ours.keys() == theirs.keys():
        steps = [(key, ours[key], theirs[key]) for key in ours]
    elif isinstance(ours, list) and isinstance(theirs, list) and len(ours) == len(theirs):
        steps = [(index, *pair) for index, pair in enumerate(zip(ours, theirs, strict=True))]
    elif equal(ours, theirs, path, loose):
        return []
    else:
        where = "tables" + "".join(f"[{step!r}]" for step in path)
        return [f"{where}: recomputed {ours!r}, committed {theirs!r}"]
    found: list[str] = []
    for step, one, other in steps:
        found += differences(one, other, (*path, step), loose)
    return found


def test_ex_t7_the_committed_summary_equals_a_recomputation() -> None:
    """The recomputed tables equal the committed ones, exactly on the run's platform. On another
    platform the four bootstrap bounds of each entry of `comparisons` may differ by 1e-9 relative
    and everything else is exact (EXPLORATORY 5)."""
    from asfiled import exploratory, report
    from asfiled.report_basic import read_csv

    summary = json.loads((REPORTS / exploratory.SUMMARY).read_text(encoding="utf-8"))
    for name, digest in summary["run"]["files"].items():
        assert sha256(REPORTS / name) == digest, name
    preregistered = report.read_records(REPORTS / "backtest_forecasts.csv")
    mine = report.read_records(REPORTS / exploratory.FORECASTS)
    recomputed = exploratory.summary_tables(preregistered, mine)
    loose = not on_the_run_platform(summary["run"]["platform"])
    differing = differences(recomputed, summary["tables"], (), loose)
    assert not differing, "\n".join(differing)
    assert summary["tables"]["sample"]["mlp_rows_lost"] == 0
    committed = read_csv(REPORTS / "backtest_overall.csv")
    assert committed
    for line in committed:
        (found,) = [
            x
            for x in summary["tables"]["overall"]
            if (x["sample"], x["model"]) == (line["sample"], line["model"])
        ]
        for name, text in line.items():
            if name in ("sample", "model"):
                continue
            assert found[name] == (float(text) if text else None), (line["model"], name)
