"""Panel rows, labels and the leak properties of the store (SPEC 19 and 23)."""

from __future__ import annotations

import datetime as dt
from dataclasses import replace

import pytest

from asfiled import panel, walk
from asfiled.api import months_before
from asfiled.config import UsageError
from asfiled.core import rules, scorecard

pytestmark = pytest.mark.m3_6
D = dt.date.fromisoformat
LONG = [100, 200, 300, 400, 110, 206, 304, 403, 112.5, 210, 306, 405]
MEMBER = panel.Member(D("2017-09-30"), 1, "TOY", "technology", "mid")
LABELS = {"label", "label_known", "label_reason"}


def quarters(values: list[float], last: dt.date, waited: int = 36) -> dict:
    """Quarters of a calendar company, the last value at `last`."""
    result = {}
    for back, value in enumerate(reversed(values)):
        end = months_before(last, 3 * back)
        known = end + dt.timedelta(days=waited)
        result[end] = panel.Quarter(end.year, end.month // 3, value, None, known, known)
    return result


def outcomes(through: str, **known: object) -> panel.Outcomes:
    base = {"first_known": {}, "refused": frozenset(), "filings": {}, "fetched": frozenset()}
    return panel.Outcomes(D(through), **(base | known))


def test_features_of_the_example() -> None:
    last = D("2017-12-31")
    row = panel.make_row(D("2018-02-10"), MEMBER, {"revenue": quarters(LONG, last)})
    expected = (0.477612, 0.477612, 0.955224, 0.597015, 0.010264)
    assert (row.f1, row.f2, row.f3, row.f4, row.f5) == pytest.approx(expected, abs=1e-6)
    assert row.f9 == pytest.approx(3.014310, abs=1e-6)
    assert row.f10 == 36
    assert row.scale == pytest.approx(4.1875)
    assert (row.target_end, row.target_fy, row.target_fq) == (D("2018-03-31"), 2018, 1)
    assert replace(row, label=115.0).z == pytest.approx(0.597015, abs=1e-6)
    assert row.y == tuple(LONG)
    assert row.last_year == 112.5


def test_ratios_and_missing_numbers() -> None:
    last = D("2017-12-31")
    snapshot = {
        "revenue": quarters(LONG, last),
        "receivables": quarters([50, 0, 0, 0, 90.5], last),
        "operating_income": quarters([40.3, 0, 0, 0, 81], last),
    }
    row = panel.make_row(D("2018-02-10"), MEMBER, snapshot)
    assert row.f6 == pytest.approx(40.5 / 405)
    assert row.f7 is None
    assert row.f8 == pytest.approx(81 / 405 - 40.3 / 403)
    table = walk.ridge_features(walk.features([row]))
    assert table.shape == (1, 25)
    assert table[0, 6] == 0
    assert list(table[0, 22:]) == [0, 1, 0]
    assert list(table[0, 10:18]) == [0, 1, 0, 0, 0, 0, 0, 0]
    assert list(table[0, 18:22]) == [1, 0, 0, 0]


@pytest.mark.parametrize(
    ("origin", "target", "expected"),
    [
        ("2026-12-10", "2026-08-31", "stale"),
        ("2026-12-10", "2026-09-30", "kept"),
        ("2026-12-10", "2027-01-31", "kept"),
        ("2026-12-10", "2027-02-28", "too_far"),
        ("2020-06-15", "2020-03-31", "stale"),
        ("2020-06-14", "2020-03-31", "kept"),
        ("2020-05-07", "2020-06-30", "kept"),
        ("2020-05-06", "2020-06-30", "kept"),
        ("2020-05-05", "2020-06-30", "too_far"),
    ],
)
def test_window_of_the_target(origin: str, target: str, expected: str) -> None:
    revenue = quarters(LONG, months_before(D(target), 3))
    row = panel.make_row(D(origin), MEMBER, {"revenue": revenue})
    assert (row if isinstance(row, str) else "kept") == expected


def test_companies_without_a_row() -> None:
    origin, last = D("2018-02-10"), D("2017-12-31")
    revenue = quarters(LONG, last)
    gap = months_before(last, 21)
    refused = panel.Quarter(None, None, None, "fye_changed", None, None)
    assert panel.make_row(origin, MEMBER, {}) == "no_revenue"
    assert panel.make_row(origin, MEMBER, {"revenue": {last: refused}}) == "refused_calendar"
    assert panel.make_row(origin, MEMBER, {"revenue": revenue | {gap: refused}}) == "missing_lags"
    eleven = {"revenue": quarters(LONG[1:], last)}
    assert panel.make_row(origin, MEMBER, eleven) == "missing_lags"
    flat = {"revenue": quarters([100.0] * 12, last)}
    assert panel.make_row(origin, MEMBER, flat) == "no_scale"
    negative = {"revenue": quarters([100.0, 120] * 4 + [-5.0] * 4, last)}
    assert panel.make_row(origin, MEMBER, negative) == "nonpositive"
    long_run = quarters([1, 2, 3, 4] * 9 + LONG, last)
    assert panel.make_row(origin, MEMBER, {"revenue": long_run}).n_quarters == 48
    assert len(panel.make_row(origin, MEMBER, {"revenue": long_run}).y) == 20


def test_labels_and_reasons() -> None:
    origin, last = D("2018-01-10"), D("2017-09-30")
    row = panel.make_row(origin, MEMBER, {"revenue": quarters(LONG, last)})
    key = (1, D("2017-12-31"))

    def reason(through: str = "2018-12-31", **known: object) -> str:
        return panel.attach_label(row, outcomes(through, **known)).label_reason

    labelled = panel.attach_label(
        row, outcomes("2018-12-31", first_known={key: (D("2018-02-20"), 7.0)})
    )
    assert (labelled.label, labelled.label_known, labelled.label_reason) == (
        7.0,
        D("2018-02-20"),
        "",
    )
    assert reason(first_known={key: (D("2018-02-20"), -1.0)}) == "nonpositive"
    assert reason(first_known={key: (D("2017-12-20"), 7.0)}) == "known_before"
    assert reason(first_known={key: (origin, 7.0)}) == "known_before"
    assert reason(refused=frozenset({key})) == "refused"
    assert reason() == "no_later_filing"
    assert reason(filings={1: [(D("2018-02-01"), D("2017-09-30"))]}) == "late"
    assert reason(filings={1: [(D("2018-02-01"), D("2017-12-31"))]}) == "no_number"
    masked = panel.mask_labels([labelled], D("2018-02-19"))[0]
    assert (masked.label, masked.label_known, masked.label_reason) == (None, None, "late")
    assert panel.mask_labels([labelled], D("2018-02-20")) == [labelled]


def test_companies_that_are_not_fetched() -> None:
    target, origin = D("2026-07-31"), D("2026-07-10")
    filings = {1: [(D("2026-06-10"), D("2026-04-30"))]}
    known = outcomes("2026-12-10", filings=filings, fetched=frozenset({2}))
    assert panel.no_outcome_reason(1, origin, target, known) == "not_fetched"
    assert panel.no_outcome_reason(1, origin, D("2026-06-30"), known) == "no_later_filing"
    assert panel.no_outcome_reason(2, origin, target, known) == "no_later_filing"
    earlier = replace(known, through=D("2026-09-30"))
    assert panel.no_outcome_reason(1, origin, target, earlier) == "no_later_filing"


def test_origins_and_cohorts() -> None:
    assert len(panel.grid_origins(panel.FIRST_ORIGIN, D("2026-10-10"))) == 49
    assert len(panel.grid_origins(*walk.BURN_IN)) == 8
    assert len(panel.grid_origins(*walk.SCORED)) == 36
    assert panel.cohort_in_force(D("2026-12-10")) == D("2026-09-30")
    assert panel.cohort_in_force(D("2026-07-10")) == D("2025-09-30")
    assert not panel.is_grid(panel.EXTRA_ORIGIN)
    assert len(panel.cohort_dates()) == 13


def test_panel_file_round_trip(tmp_path, invented_rows) -> None:
    rows = invented_rows(4, panel.grid_origins(D("2018-01-10"), D("2018-10-10")))
    rows[0] = replace(rows[0], name='A "quoted", name', f6=None, label=None, label_known=None)
    path = tmp_path / "panel_grid.csv"
    first = panel.write_panel(path, list(reversed(rows)))
    assert panel.read_panel(path) == rows
    assert panel.write_panel(path, rows) == first
    path.write_text(path.read_text() + "x", encoding="utf-8")
    with pytest.raises(Exception, match="SHA-256"):
        panel.read_panel(path)


# on a store


def same_features(a: panel.PanelRow, b: panel.PanelRow) -> bool:
    return all(getattr(a, c) == getattr(b, c) for c in panel.COLUMNS if c not in LABELS)


def test_rows_equal_the_store(invented_store) -> None:
    """Values, dates and labels of a row against separate queries of the store."""
    conn = invented_store(10, 34, 5)
    through = panel.store_through(conn)
    origins = panel.grid_origins(panel.FIRST_ORIGIN, through)[:6]
    made = panel.build(conn, origins, through)
    assert made.rows
    for row in made.rows[::7]:
        found = conn.execute(
            "select ddate, value from core.quarters(%s, %s) where item = 'revenue'"
            " and value is not null order by ddate",
            (row.origin, [row.cik]),
        ).fetchall()
        assert found[-1][0] == row.last_quarter_end
        assert tuple(float(value) for _, value in found[-len(row.y) :]) == row.y
        assert row.scale == scorecard.seasonal_scale(
            [float(value) for _, value in found[-row.n_quarters :]]
        )
        assert row.last_year == rules.last_year(row.y)
        if row.label is None:
            continue
        day = row.origin
        value = None
        while value is None:
            day += dt.timedelta(days=1)
            answer = conn.execute(
                "select value from core.quarters(%s, %s) where item = 'revenue' and ddate = %s",
                (day, [row.cik], row.target_end),
            ).fetchone()
            value = answer[0] if answer else None
        assert (day, float(value)) == (row.label_known, row.label)
        assert row.label_known > row.origin


@pytest.mark.parametrize("how", ["times_ten", "delete"])
@pytest.mark.parametrize("seed", [11, 12, 13])
def test_later_facts_change_no_feature_and_no_forecast(
    seed: int, how: str, invented_store, change_future
) -> None:
    """PN-5, WF-4 and P10 (a): small random stores with low limits."""
    conn = invented_store(9, 34, seed)
    through = panel.store_through(conn)
    origins = panel.grid_origins(panel.FIRST_ORIGIN, through)[:8]
    settings = walk.Settings(min_train=20, min_fit=10, min_interval=20)
    before = panel.build(conn, origins, through)
    day = origins[-1]
    forecasts, _ = walk.live(before.rows, before.rows, day, settings)
    assert {item.model for item in forecasts} == set(walk.MODELS)
    change_future(day, how)
    after = panel.build(conn, origins, through)
    assert [drop for drop in before.drops if drop[0] <= day] == after.drops
    assert len(before.rows) == len(after.rows)
    for a, b in zip(before.rows, after.rows, strict=True):
        assert same_features(a, b)
        assert a.label_known is None or a.label_known > day or a == b
    assert repr(walk.live(after.rows, after.rows, day, settings)[0]) == repr(forecasts)


@pytest.mark.slow
def test_later_facts_on_a_store_of_forty_companies(invented_store, change_future) -> None:
    """P10 (b): real settings."""
    conn = invented_store(40, 44, 21)
    through = panel.store_through(conn)
    origins = panel.grid_origins(panel.FIRST_ORIGIN, through)[:20]
    before = panel.build(conn, origins, through)
    day = origins[-1]
    assert len(walk.training_rows(before.rows, day, walk.Settings())) >= 500
    forecasts, _ = walk.live(before.rows, before.rows, day)
    assert {item.model for item in forecasts} == set(walk.MODELS)
    for how in ("times_ten", "delete"):
        change_future(day, how)
        after = panel.build(conn, origins, through)
        assert repr(walk.live(after.rows, after.rows, day)[0]) == repr(forecasts)


def leak_is_visible(rows: list[panel.PanelRow], settings: walk.Settings) -> bool:
    """P11: some training set holds a label or a feature fact that was not known in time."""
    for day in sorted({row.origin for row in rows}):
        for row in walk.training_rows(rows, day, settings):
            if row.label_known > day or row.features_known > row.origin:
                return True
    return False


def test_training_sets_hold_nothing_later(invented_store) -> None:
    """P11."""
    conn = invented_store(9, 34, 31)
    through = panel.store_through(conn)
    origins = panel.grid_origins(panel.FIRST_ORIGIN, through)[:8]
    made = panel.build(conn, origins, through)
    assert not leak_is_visible(made.rows, walk.Settings())


def test_planted_leak_of_labels(invented_store, change_future) -> None:
    """PL-T1: P10 and P11 must both fail."""
    conn = invented_store(9, 34, 31)
    through = panel.store_through(conn)
    origins = panel.grid_origins(panel.FIRST_ORIGIN, through)[:8]
    leaky = walk.Settings(min_train=20, min_fit=10, min_interval=20, leak_labels=True)
    before = panel.build(conn, origins, through)
    assert leak_is_visible(before.rows, leaky)
    late = {
        day: [row for row in walk.training_rows(before.rows, day, leaky) if row.label_known > day]
        for day in origins[4:]
    }
    day = max(late, key=lambda item: len(late[item]))
    forecasts = walk.forecast_origin(before.rows, before.rows, day, leaky)
    change_future(day, "times_ten")
    after = panel.build(conn, origins, through)
    assert repr(walk.forecast_origin(after.rows, after.rows, day, leaky)) != repr(forecasts)


def test_planted_leak_of_features(invented_store, change_future) -> None:
    """PL-T2: P10 and P11 must both fail."""
    conn = invented_store(9, 34, 31)
    through = panel.store_through(conn)
    origins = panel.grid_origins(panel.FIRST_ORIGIN, through)[:8]
    settings = walk.Settings(min_train=20, min_fit=10, min_interval=20)
    before = panel.build(conn, origins, through, leak_features_at=through)
    assert leak_is_visible(before.rows, settings)
    day = origins[-1]
    forecasts = walk.forecast_origin(before.rows, before.rows, day, settings)
    change_future(day, "times_ten")
    after = panel.build(conn, origins, through, leak_features_at=through)
    assert repr(walk.forecast_origin(after.rows, after.rows, day, settings)) != repr(forecasts)


def test_a_label_is_not_updated_by_a_restatement(load_fixtures) -> None:
    """PN-T4 on Microsoft: the quarter to 2016-09-30 was restated a year later."""
    conn = load_fixtures("msft_fy2017")
    day = D("2018-12-31")
    found = panel.read_first_known(conn, [789019], day)
    assert found[789019, D("2016-09-30")] == (D("2016-10-20"), 20_453e6)
    assert found[789019, D("2017-06-30")] == (D("2017-08-02"), 89_950e6 - 66_633e6)


def test_end_of_the_store(invented_store) -> None:
    conn = invented_store(1, 8, 1, cohorts=False)
    last = conn.execute("select max(known_date) from core.filing_clock").fetchone()[0]
    assert panel.store_through(conn) == last
    insert = (
        "insert into raw.batch (source, name, url, sha256, bytes, fetched_at, counts)"
        " values (%s, %s, '', %s, 0, '2026-12-01', '{}')"
    )
    conn.execute(insert, ("fsds", "2026q3", "1" * 64))
    assert panel.store_through(conn) == D("2026-09-30")
    conn.execute(insert, ("companyfacts", "CIK0000000001 2026-12-10 #2", "2" * 64))
    assert panel.store_through(conn) == D("2026-12-10")


def test_dates_that_can_be_rehearsed() -> None:
    through = dt.date(2026, 12, 1)
    assert panel.rehearsal_part(dt.date(2026, 11, 30), through) == (
        "panel_2026-11-30.csv",
        [dt.date(2026, 11, 30)],
    )
    for day in (dt.date(2026, 10, 10), panel.EXTRA_ORIGIN, dt.date(2026, 12, 2)):
        with pytest.raises(UsageError, match="cannot be rehearsed"):
            panel.rehearsal_part(day, through)
