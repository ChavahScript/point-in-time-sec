"""Panel and walk-forward harness: PN-T1 to PN-T6, WF-T1 to WF-T6, P10, P11, PL-T1, PL-T2.

Requirements of SPEC 19, 22, 23 and 27.7. Panel rows come from invented filings in the test
database; where only the harness is tested they are invented as well.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import math
import random
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

import pytest
import spec_support as s
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from spec_support import D, Doc, Num, adsh_of, doc

pytestmark = pytest.mark.m3_6

SERIES = ["100", "200", "300", "400", "110", "206", "304", "403", "112.5", "210", "306", "405"]
T = D("2016-07-10")
L = D("2016-03-31")
TARGET = D("2016-06-30")
CIK = 41
FIRST_END = D("2013-06-30")


@pytest.fixture
def days(load_fixtures):
    return load_fixtures()


def members(db, ciks: Iterable[int], dates: Iterable[str], sector: str = "technology") -> None:
    """Put companies into cohorts directly; how a cohort is built is tested in step 2.7."""
    db.execute("delete from report.cohort_member")
    for day in dates:
        for cik in ciks:
            db.execute(
                "insert into report.cohort_member (cohort_date, cik, name, sic, sector,"
                " size_group, revenue, digest) values (%s, %s, 'C', 7372, %s, 'mid', 1, '')",
                (day, cik, sector),
            )


def history(lag: int = 40, **other: Any) -> list[Doc]:
    """The RU-T3 series of a company whose fiscal year ends in March: L is a fourth quarter."""
    return s.revenue_history(CIK, SERIES, FIRST_END, year_end=3, lag=lag, **other)


def outcome(value: int = 115, accepted: str = "2016-08-09 16:05") -> Doc:
    return doc(
        adsh_of(CIK, 50), CIK, "10-Q", "2016-06-30", accepted,
        (s.REVENUES, "2016-06-30", 1, value), fye="0331",
    )  # fmt: skip


def rows_at(db, t: dt.date, through: str = "2016-12-31") -> Any:
    from asfiled import panel

    return panel.build(db, [t], D(through))


def row_of(db, t: dt.date = T, through: str = "2016-12-31") -> Any:
    built = rows_at(db, t, through)
    assert len(built.rows) == 1, built.drops
    return built.rows[0]


# Panel


def test_pn_t1_features_and_label(days) -> None:
    from asfiled import walk

    s.store(days, [*history(), outcome()])
    members(days, [CIK], ["2015-09-30"])
    row = row_of(days)
    assert (row.origin, row.cik, row.last_quarter_end, row.target_end) == (T, CIK, L, TARGET)
    assert (row.target_fy, row.target_fq) == (2017, 1)
    assert row.scale == pytest.approx(4.1875, abs=1e-12)
    assert row.last_year == pytest.approx(112.5)
    expected = {
        "f1": 0.477612, "f2": 0.477612, "f3": 0.955224, "f4": 0.597015, "f5": 0.010264,
        "f9": 3.014310,
    }  # fmt: skip
    for name, value in expected.items():
        assert getattr(row, name) == pytest.approx(value, abs=5e-7), name
    assert row.f10 == 40
    assert (row.label, row.label_known) == (115, D("2016-08-09"))
    assert walk.targets([row])[0] == pytest.approx(0.597015, abs=5e-7)


def test_f11_to_f22_one_column_each(days) -> None:
    from asfiled import walk

    s.store(days, history())
    members(days, [CIK], ["2015-09-30"], sector="trade")
    row = row_of(days)
    table = walk.ridge_features(walk.features([row]))
    assert table.shape == (1, 25)
    order = [
        "health",
        "technology",
        "mining_construction",
        "manufacturing_nondurable",
        "manufacturing_durable",
        "transport_utilities",
        "trade",
        "services_other",
    ]
    assert list(table[0, 10:18]) == [float(name == "trade") for name in order]
    assert list(table[0, 18:22]) == [1.0, 0.0, 0.0, 0.0]


def with_numbers(docs: Sequence[Doc], tag: str, values: dict[str, int]) -> list[Doc]:
    """Add one balance per period end to the filing of that period."""
    return [
        d.with_nums([*d.nums, Num(tag, d.period, 0, Decimal(values[str(d.period)]))])
        if str(d.period) in values
        else d
        for d in docs
    ]


def test_pn_t3_missing_inventory(days) -> None:
    """f6 is (50 - 40) / 405, f8 is 81 / 405 - 60.45 / 403; inventory is never printed."""
    from asfiled import walk

    income = ["10"] * 4 + ["20", "20", "20", "60.45"] + ["20", "20", "20", "81"]
    other = s.revenue_history(CIK, income, FIRST_END, year_end=3, tag="OperatingIncomeLoss")
    docs = [d.with_nums([*d.nums, *more.nums]) for d, more in zip(history(), other, strict=True)]
    docs = with_numbers(docs, "AccountsReceivableNetCurrent", {"2016-03-31": 50, "2015-03-31": 40})
    s.store(days, docs)
    members(days, [CIK], ["2015-09-30"])
    row = row_of(days)
    assert row.f6 == pytest.approx(10 / 405, abs=1e-12)
    assert row.f7 is None
    assert row.f8 == pytest.approx(0.2 - 0.15, abs=1e-12)
    raw = walk.features([row])
    assert math.isnan(raw[0, 6])
    table = walk.ridge_features(raw)
    assert table[0, 6] == 0
    assert list(table[0, 22:25]) == [0.0, 1.0, 0.0]


def test_features_are_clipped(days) -> None:
    values = [*SERIES[:-1], "4050"]
    s.store(days, s.revenue_history(CIK, values, FIRST_END, year_end=3))
    members(days, [CIK], ["2015-09-30"])
    row = row_of(days)
    assert row.scale == pytest.approx((8 * 4.1875 - 2 + 3647) / 8)
    assert 3647 / row.scale > 5
    assert row.f1 == 5
    receivables = {"2016-03-31": 40500, "2015-03-31": 0}
    s.store(days, with_numbers(history(), "AccountsReceivableNetCurrent", receivables))
    assert row_of(days).f6 == 5


@pytest.mark.parametrize(
    ("days_after_target", "reason"), [(76, "stale"), (75, None), (-55, None), (-56, "too_far")]
)
def test_pn_t2_window(days, days_after_target: int, reason: str | None) -> None:
    """The target quarter ends that many days before the origin (negative: after it)."""
    s.store(days, history(lag=20))
    members(days, [CIK], ["2015-09-30"])
    origin = TARGET + dt.timedelta(days=days_after_target)
    built = rows_at(days, origin)
    if reason is None:
        assert [row.target_end for row in built.rows] == [TARGET]
        assert built.drops == []
    else:
        assert built.rows == []
        assert [(d[0], d[1], d[2]) for d in built.drops] == [(origin, CIK, reason)]


def test_pn_t4_label_is_never_updated(days) -> None:
    again = dataclasses.replace(
        outcome(120, "2016-10-11 16:05"), adsh=adsh_of(CIK, 51), form="10-Q/A"
    )
    s.store(days, [*history(), outcome(), again])
    members(days, [CIK], ["2015-09-30"])
    row = row_of(days)
    assert (row.label, row.label_known) == (115, D("2016-08-09"))


def test_label_after_the_end_of_the_data(days) -> None:
    s.store(days, [*history(), outcome()])
    members(days, [CIK], ["2015-09-30"])
    row = row_of(days, through="2016-08-08")
    assert (row.label, row.label_known) == (None, None)
    assert row.label_reason
    assert row_of(days, through="2016-08-09").label == 115


def test_nonpositive_label_is_not_used(days) -> None:
    s.store(days, [*history(), outcome(0)])
    members(days, [CIK], ["2015-09-30"])
    row = row_of(days)
    assert row.label is None
    assert row.label_reason == "nonpositive"


def test_pn_1_twelve_known_quarters(days) -> None:
    s.store(days, [d for d in history() if d.period != D("2014-06-30")])
    members(days, [CIK], ["2015-09-30"])
    built = rows_at(days, T)
    assert built.rows == []
    assert len(built.drops) == 1


def test_pn_5_later_facts_change_only_the_label(days) -> None:
    s.store(days, [*history(), outcome()])
    members(days, [CIK], ["2015-09-30"])
    before = dataclasses.asdict(row_of(days))
    later = outcome(1150)
    restated = doc(
        adsh_of(CIK, 60), CIK, "10-K/A", "2016-03-31", "2016-07-11 16:05",
        (s.REVENUES, "2016-03-31", 4, 9999), fye="0331",
    )  # fmt: skip
    s.store(days, [*history(), later, restated])
    after = dataclasses.asdict(row_of(days))
    for name in before:
        if not name.startswith("label"):
            assert after[name] == before[name], name
    assert after["label"] == 1150


def test_pn_7_rows_are_sorted_and_hashed(days, tmp_path) -> None:
    import hashlib

    from asfiled import panel

    docs = []
    for cik in (43, 41, 42):
        docs += s.revenue_history(cik, SERIES, FIRST_END, year_end=3)
    s.store(days, docs)
    members(days, [43, 41, 42], ["2015-09-30"])
    built = panel.build(days, [T, D("2016-04-10")], D("2016-12-31"))
    keys = [(row.origin, row.cik) for row in built.rows]
    assert keys == sorted(keys)
    digest = panel.write_panel(tmp_path / "panel.csv", built.rows)
    assert digest == hashlib.sha256((tmp_path / "panel.csv").read_bytes()).hexdigest()
    assert panel.read_panel(tmp_path / "panel.csv") == built.rows


EARLY = D("2026-12-10")


@pytest.mark.parametrize(
    ("last_end", "lag", "reason"),
    [
        ("2026-05-31", 40, "stale"),
        ("2026-06-30", 40, None),
        ("2026-10-31", 35, None),
        ("2026-11-30", 8, "too_far"),
    ],
)
def test_pn_t5_early_lock(days, last_end: str, lag: int, reason: str | None) -> None:
    """Targets 2026-08-31, 2026-09-30, 2027-01-31 and 2027-02-28 at T = 2026-12-10 (EL-3)."""
    end = D(last_end)
    docs = s.revenue_history(CIK, SERIES, s.month_end(end, -33), year_end=end.month, lag=lag)
    assert docs[-1].period == end
    s.store(days, docs)
    members(days, [CIK], ["2026-09-30"])
    built = rows_at(days, EARLY, "2026-12-10")
    if reason is None:
        assert [row.target_end for row in built.rows] == [s.month_end(end, 3)]
    else:
        assert [d[2] for d in built.drops] == [reason]


def test_origins_and_cohorts() -> None:
    from asfiled import panel

    origins = panel.grid_origins(D("2014-10-10"), D("2026-10-10"))
    assert len(origins) == 49
    assert all(o.day == 10 and o.month in (1, 4, 7, 10) for o in origins)
    assert len([o for o in origins if D("2016-01-10") <= o <= D("2017-10-10")]) == 8
    assert len([o for o in origins if o >= D("2018-01-10")]) == 36
    assert panel.cohort_in_force(EARLY) == D("2026-09-30")
    assert panel.cohort_in_force(D("2016-09-30")) == D("2016-09-30")
    assert panel.cohort_in_force(D("2016-09-29")) == D("2015-09-30")
    assert len(panel.cohort_dates()) == 13


# Harness, on invented panel rows


def invented_rows(
    origins: Sequence[dt.date], per_origin: int, seed: int = 1, wait: int = 60
) -> list[Any]:
    """Panel rows with a little signal in f1, known labels, and 20 past quarters each."""
    from asfiled import panel

    rng = random.Random(seed)
    rows = []
    for origin in origins:
        for number in range(per_origin):
            cik = 1000 + number
            level = 1000.0 + 10 * number
            y = tuple(level + 5 * i + rng.gauss(0, 30) for i in range(20))
            scale = sum(abs(y[i] - y[i - 4]) for i in range(4, 20)) / 16
            f1 = (y[-1] - y[-5]) / scale
            label = y[-4] + scale * (0.5 * f1 + rng.gauss(0, 0.5))
            rows.append(
                panel.PanelRow(
                    origin=origin,
                    cik=cik,
                    cohort=panel.cohort_in_force(origin),
                    name=f"C{cik}",
                    sector=panel.SECTORS[number % 8],
                    size_group=("small", "mid", "large")[number % 3],
                    last_quarter_end=s.month_end(origin, -4),
                    target_end=s.month_end(origin, -1),
                    target_fy=origin.year,
                    target_fq=1 + number % 4,
                    n_quarters=20,
                    scale=scale,
                    last_year=y[-4],
                    y=y,
                    f1=f1,
                    f2=rng.gauss(0, 1),
                    f3=rng.gauss(0, 1),
                    f4=rng.gauss(0, 1),
                    f5=rng.gauss(0, 0.1),
                    f6=None if number % 5 == 0 else rng.gauss(0, 0.1),
                    f7=None if number % 3 == 0 else rng.gauss(0, 0.1),
                    f8=rng.gauss(0, 0.1),
                    f9=math.log10(sum(y[-4:])),
                    f10=40.0,
                    features_known=origin - dt.timedelta(days=5),
                    label=label,
                    label_known=origin + dt.timedelta(days=wait),
                    label_reason="",
                )
            )
    return rows


def origins_from(first: str, n: int) -> list[dt.date]:
    from asfiled import panel

    return panel.grid_origins(D(first), D("2027-04-10"))[:n]


@pytest.fixture(scope="module", autouse=True)
def single_thread() -> None:
    """BT-1."""
    from asfiled import walk

    walk.single_thread()


def quick(**changes: Any) -> Any:
    """Limits lowered for tests only (SPEC 23, TESTING P10)."""
    from asfiled import walk

    return walk.Settings(**({"min_train": 20, "min_fit": 15, "min_interval": 20} | changes))


@pytest.mark.parametrize(("n", "forecast"), [(499, False), (500, True)])
def test_wf_t1_minimum_of_training_rows(n: int, forecast: bool) -> None:
    from asfiled import walk

    origins = origins_from("2014-10-10", 11)
    train = invented_rows(origins[:10], 50)[: 500 - 1 if n == 499 else 500]
    new = invented_rows([origins[10]], 5, seed=2)
    made = walk.forecast_origin(train + new, new, origins[10], walk.Settings())
    found = {f.model for f in made}
    assert {"last_year", "growth", "foster"} <= found
    assert ({"ridge", "trees"} <= found) is forecast
    assert bool({"ridge", "trees"} & found) is forecast
    if forecast:
        assert {f.n_train for f in made if f.model in ("ridge", "trees")} == {500}


def test_wf_1_labels_known_after_the_origin_are_left_out() -> None:
    from asfiled import walk

    origins = origins_from("2016-01-10", 3)
    t = origins[2]
    rows = invented_rows(origins, 4, wait=100)
    train = walk.training_rows(rows, t, walk.Settings())
    assert {row.origin for row in train} == {origins[0]}
    on_the_day = [
        dataclasses.replace(row, label_known=t) for row in rows if row.origin == origins[1]
    ]
    train = walk.training_rows(on_the_day, t, walk.Settings())
    assert len(train) == 4
    assert walk.training_rows(
        [dataclasses.replace(row, label=None, label_known=None) for row in on_the_day],
        t,
        walk.Settings(),
    ) == []  # fmt: skip


def test_pn_t6_early_lock_sets() -> None:
    """EL-1 and EL-5."""
    from asfiled import panel, walk

    grid = panel.grid_origins(D("2014-10-10"), D("2027-01-10"))
    rows = invented_rows([*grid, EARLY], 2, wait=61)
    assert panel.cohort_in_force(EARLY) == D("2026-09-30")
    train = walk.training_rows(rows, EARLY, walk.Settings())
    assert max(row.origin for row in train) == D("2026-10-10")
    assert {row.origin for row in train} == set(grid[:-1])
    _, tuning = walk.tuning_split(train, walk.Settings())
    assert sorted({row.origin for row in tuning}) == [
        D("2026-01-10"), D("2026-04-10"), D("2026-07-10"), D("2026-10-10"),
    ]  # fmt: skip
    eight = walk.calibration_origins(EARLY, walk.Settings())
    assert sorted(eight) == panel.grid_origins(D("2025-01-10"), D("2026-10-10"))
    assert len(eight) == 8
    # WF-7: the January lock does not see the extra origin either.
    train = walk.training_rows(rows, D("2027-01-10"), walk.Settings())
    assert EARLY not in {row.origin for row in train}
    assert EARLY not in walk.calibration_origins(D("2027-01-10"), walk.Settings())


def test_tuning_fit_part_is_before_the_first_tuning_origin() -> None:
    """SPEC 23 step 3: origin before v and label_known on or before v."""
    from asfiled import walk

    origins = origins_from("2016-01-10", 8)
    rows = invented_rows(origins, 3, wait=100)
    train = walk.training_rows(rows, origins[7], walk.Settings())
    fit, tuning = walk.tuning_split(train, walk.Settings())
    v = min(row.origin for row in tuning)
    assert len({row.origin for row in tuning}) == 4
    assert all(row.origin < v and row.label_known <= v for row in fit)
    assert fit


def test_wf_t3_tie_goes_to_the_stronger_setting() -> None:
    from asfiled import walk

    assert sorted(walk.RIDGE_GRID) == [0.1, 1, 10, 100, 1000]
    assert sorted(walk.TREES_GRID) == sorted(
        (leaves, rate) for leaves in (7, 15, 31) for rate in (0.05, 0.10)
    )
    assert walk.best_setting([0.5] * 5, walk.RIDGE_GRID) == 1000
    assert walk.best_setting([0.5] * 6, walk.TREES_GRID) == (7, 0.05)
    errors = {1000: 0.6, 100: 0.5, 10: 0.5, 1: 0.5, 0.1: 0.7}
    assert walk.best_setting([errors[a] for a in walk.RIDGE_GRID], walk.RIDGE_GRID) == 100
    tied = {(31, 0.05): 0.4, (15, 0.10): 0.4}
    chosen = walk.best_setting([tied.get(g, 0.9) for g in walk.TREES_GRID], walk.TREES_GRID)
    assert chosen == (15, 0.10)


def test_tuning_defaults_when_the_fitting_part_is_small() -> None:
    from asfiled import walk

    origins = origins_from("2016-01-10", 7)
    train = walk.training_rows(invented_rows(origins, 10), D("2018-01-10"), walk.Settings())
    for model, default in (("ridge", 10), ("trees", (7, 0.05))):
        setting, is_default = walk.tune(model, train, walk.Settings())
        assert is_default
        assert setting == default


def test_wf_t4_forecast_below_zero_is_zero() -> None:
    from asfiled import walk

    row = invented_rows([D("2018-01-10")], 1)[0]
    base = [250.0, 1000.0, 1000.0, 1000.0]
    y = [base[i % 4] - 49.9 * (i // 4) - 0.1 * (i % 3) for i in range(24)]
    y = [max(value, 1.0) for value in y]
    row = dataclasses.replace(row, y=tuple(y), last_year=y[-4], n_quarters=len(y))
    made = walk.forecast_origin([row], [row], row.origin, walk.Settings())
    foster = next(f for f in made if f.model == "foster")
    assert foster.forecast == 0
    assert all(f.forecast >= 0 for f in made)


def backtest(rows: Sequence[Any], through: str) -> Any:
    from asfiled import walk

    return walk.backtest(rows, D(through), quick())


def lines(made: Any) -> list[tuple]:
    from asfiled import walk

    return walk.forecast_lines(made, [*made.burn_in, *made.scored])


@pytest.mark.slow
def test_wf_t2_two_runs_give_the_same_bytes(tmp_path) -> None:
    from asfiled import walk

    rows = invented_rows(origins_from("2016-01-10", 13), 12)
    one = walk.write_backtest(backtest(rows, "2019-03-31"), tmp_path / "a")
    two = walk.write_backtest(backtest(list(rows), "2019-03-31"), tmp_path / "b")
    assert one == two
    assert one
    for name in one:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


@pytest.mark.slow
def test_wf_t5_extra_origin_changes_no_grid_forecast() -> None:
    from asfiled import panel, walk

    grid_dates = panel.grid_origins(D("2016-01-10"), D("2026-10-10"))[-14:]
    grid = invented_rows(grid_dates, 8)
    extra = invented_rows([EARLY], 8, seed=9, wait=10)
    january = invented_rows([D("2027-01-10")], 8, seed=10)
    without, with_extra = backtest(grid, "2027-01-10"), backtest([*grid, *extra], "2027-01-10")
    assert repr(lines(without)) == repr(lines(with_extra))
    assert EARLY not in {f.origin for f in with_extra.scored + with_extra.burn_in}
    for t in [*grid_dates[4:], D("2027-01-10")]:
        assert walk.training_rows(grid, t, quick()) == walk.training_rows(
            [*grid, *extra], t, quick()
        )
        assert walk.calibration_origins(t, quick()) == [
            o for o in walk.calibration_origins(t, quick()) if panel.is_grid(o)
        ]
    target = D("2027-01-10")
    assert repr(walk.live(grid, january, target, quick())) == repr(
        walk.live([*grid, *extra], january, target, quick())
    )


@pytest.mark.slow
def test_wf_t6_later_end_of_the_data_adds_only_outcomes() -> None:
    from asfiled import walk

    rows = invented_rows(origins_from("2016-01-10", 13), 10, wait=75)
    early, late = backtest(rows, "2018-11-10"), backtest(rows, "2019-01-09")
    assert early.burn_in == late.burn_in
    assert early.scored == late.scored
    longer = backtest(rows, "2019-02-10")
    assert [f for f in longer.scored if f.origin <= D("2018-10-10")] == early.scored
    columns = walk.FORECAST_COLUMNS
    outcome_columns = {columns.index(c) for c in ("actual", "label_known", "no_outcome")}
    through = columns.index("data_through")
    added = 0
    for a, b in zip(lines(early), lines(late), strict=True):
        assert (str(a[through]), str(b[through])) == ("2018-11-10", "2019-01-09")
        for i in range(len(columns)):
            if i not in outcome_columns | {through}:
                assert a[i] == b[i], columns[i]
        actual = columns.index("actual")
        if a[actual] != b[actual]:
            assert a[actual] in (None, "")
            added += 1
    assert added > 0


def test_forecast_columns_do_not_depend_on_rows_of_other_origins() -> None:
    """WF-3 and WF-6: the three rules forecast every row, the models see the same rows."""
    from asfiled import walk

    origins = origins_from("2016-01-10", 6)
    rows = invented_rows(origins, 10)
    new = [row for row in rows if row.origin == origins[5]]
    made = walk.forecast_origin(rows, new, origins[5], quick())
    by_model: dict[str, set[int]] = {}
    for f in made:
        by_model.setdefault(f.model, set()).add(f.cik)
    assert set(by_model) == {"last_year", "growth", "foster", "ridge", "trees"}
    assert len({frozenset(ciks) for ciks in by_model.values()}) == 1


# P10, P11 and the planted leaks, on stores in the test database


def random_store(rng: random.Random, companies: int, quarters: int) -> list[Doc]:
    """Quarters from 2012-03-31, noise, restated comparatives, and one filing in eight very late.

    A late filing is accepted after the next origin, so that some labels are not known by then.
    """
    docs: list[Doc] = []
    for number in range(companies):
        cik = 100 + number
        level = rng.randint(50, 500)
        values = [
            max(1, round(level * (1 + 0.02 * i) * (1 + 0.1 * (i % 4)) * rng.uniform(0.9, 1.1)))
            for i in range(quarters)
        ]
        own = s.revenue_history(cik, values, D("2012-03-31"), lag=rng.randint(25, 45))
        for quarter in own[4:]:
            d = quarter
            if rng.random() < 0.125:
                late = dt.timedelta(days=rng.randint(65, 75))
                d = dataclasses.replace(d, accepted=d.accepted + late)
            if rng.random() < 0.1 and d.form == "10-Q":
                before = s.month_end(d.period, -12)
                at = values[own.index(quarter) - 4]
                docs.append(d.with_nums([*d.nums, Num(s.REVENUES, before, 1, Decimal(at + 1))]))
            else:
                docs.append(d)
        docs += own[:4]
    return docs


COHORTS = [f"{year}-09-30" for year in range(2014, 2027)]


def change_after(docs: Sequence[Doc], t: dt.date, how: str, closed: frozenset) -> list[Doc]:
    changed = []
    for d in docs:
        if s.known_date(d.accepted, d.filed_day, closed) <= t:
            changed.append(d)
        elif how == "times_ten":
            changed.append(d.with_nums(dataclasses.replace(n, value=n.value * 10) for n in d.nums))
    return changed


def forecasts_at(
    db, docs: Sequence[Doc], origins: Sequence[dt.date], options: Any, leak_at: Any = None
) -> tuple[str, list[Any]]:
    """Forecasts, with intervals, of the last origin; and the panel rows they came from."""
    from asfiled import panel, walk

    s.store(db, docs)
    members(db, sorted({d.cik for d in docs}), COHORTS)
    t = origins[-1]
    through = t + dt.timedelta(days=400)
    built = panel.build(db, origins, through, **({"leak_features_at": leak_at} if leak_at else {}))
    made = walk.grid_walk(built.rows, origins, options)
    return repr([f for f in made if f.origin == t]), built.rows


def p10_holds(
    db, docs: Sequence[Doc], origins: Sequence[dt.date], options: Any, how: str, leak: Any = None
) -> bool:
    t = origins[-1]
    before, _ = forecasts_at(db, docs, origins, options, leak)
    after, _ = forecasts_at(db, change_after(docs, t, how, s.closed_days()), origins, options, leak)
    assert "last_year" in before
    return before == after


def some_label_is_late(rows: Sequence[Any]) -> bool:
    """A row whose label becomes known after the next origin, 90 to 92 days later."""
    return any(
        row.label_known is not None and (row.label_known - row.origin).days > 92 for row in rows
    )


def p11_holds(rows: Sequence[Any], origins: Sequence[dt.date], options: Any) -> bool:
    from asfiled import walk

    for t in origins:
        for row in walk.training_rows(rows, t, options):
            if row.label_known is None or row.label_known > t or row.origin >= t:
                return False
            if row.features_known > row.origin:
                return False
    return True


@pytest.mark.slow
@settings(max_examples=12, deadline=None, suppress_health_check=list(HealthCheck))
@given(seed=st.integers(0, 10_000), how=st.sampled_from(["times_ten", "delete"]))
def test_p10_a_random_small_stores(days, seed: int, how: str) -> None:
    docs = random_store(random.Random(seed), 8, 24)
    origins = origins_from("2015-04-10", 8)
    options = quick()
    before, rows = forecasts_at(days, docs, origins, options)
    assert "ridge" in before
    assert "trees" in before
    assert some_label_is_late(rows), "the store cannot show a leak of labels"
    assert p11_holds(rows, origins, options)
    assert p10_holds(days, docs, origins, options, how)


@pytest.mark.slow
@pytest.mark.parametrize("how", ["times_ten", "delete"])
def test_p10_b_fixed_store(days, how: str) -> None:
    """40 companies, 20 origins, real settings."""
    from asfiled import walk

    docs = random_store(random.Random(20261201), 40, 36)
    origins = origins_from("2015-01-10", 20)
    before, rows = forecasts_at(days, docs, origins, walk.Settings())
    assert "ridge" in before
    assert "trees" in before
    assert p11_holds(rows, origins, walk.Settings())
    assert p10_holds(days, docs, origins, walk.Settings(), how)


@pytest.mark.slow
def test_pl_t1_planted_leak_of_labels(days) -> None:
    """Labels not filtered by label_known: P10 or P11 must fail."""
    docs = random_store(random.Random(7), 8, 24)
    origins = origins_from("2015-04-10", 8)
    honest, leaky = quick(), quick(leak_labels=True)
    assert p10_holds(days, docs, origins, honest, "times_ten")
    _, rows = forecasts_at(days, docs, origins, honest)
    assert p11_holds(rows, origins, honest)
    assert not p11_holds(rows, origins, leaky) or not p10_holds(
        days, docs, origins, leaky, "times_ten"
    )


@pytest.mark.slow
def test_pl_t2_planted_leak_of_features(days) -> None:
    """Features computed at T instead of at the row's origin: P10 or P11 must fail."""
    docs = random_store(random.Random(7), 8, 24)
    origins = origins_from("2015-04-10", 8)
    t = origins[-1]
    _, rows = forecasts_at(days, docs, origins, quick(), leak_at=t)
    assert not p11_holds(rows, origins, quick()) or not p10_holds(
        days, docs, origins, quick(), "times_ten", leak=t
    )
