"""Checks (SPEC 17)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from asfiled import checks

D = dt.date.fromisoformat


@pytest.mark.m2_2
def test_drop_of_more_than_ten_percent() -> None:
    counts = {"2025q1": 100, "2026q1": 89, "2025q2": 100, "2026q2": 91, "2025q3": 10, "2026q3": 9}
    flagged = {row.quarter: row.flagged for row in checks.flag_drops(counts)}
    assert flagged == {
        "2025q1": False,
        "2025q2": False,
        "2025q3": False,
        "2026q1": True,
        "2026q2": False,
        "2026q3": False,
    }
    assert checks.flag_drops({"2026q1": 5})[0].year_ago is None


@pytest.mark.m2_7
def test_minutes_and_seasons() -> None:
    assert checks.to_minute(dt.datetime(2009, 6, 25, 21, 16, 46)) == dt.datetime(
        2009, 6, 25, 21, 17
    )
    assert checks.to_minute(dt.datetime(2009, 5, 1, 18, 50, 18)) == dt.datetime(2009, 5, 1, 18, 50)
    assert checks.is_summer(dt.datetime(2026, 10, 28, 9))
    assert not checks.is_summer(dt.datetime(2026, 11, 4, 9))


@pytest.mark.m2_7
def test_drawn_filings_do_not_depend_on_the_order() -> None:
    filings = [
        (f"a{i}", i, D("2020-01-01"), dt.datetime(2020, 1 + i % 12, 10, 9)) for i in range(200)
    ]
    drawn = checks.draw_tz(filings)
    assert drawn == checks.draw_tz(reversed(filings))
    assert [checks.is_summer(row[3]) for row in drawn] == [True] * 25 + [False] * 25


@pytest.mark.m2_7
def test_values_are_spread_over_items() -> None:
    def value(item: str, i: int) -> checks.Value:
        return item, f"0000000001-20-{i:06d}", "T", D("2020-03-31"), 1, Decimal(i)

    values = [value("a", i) for i in range(50)] + [value("b", i) for i in range(3)]
    drawn = checks.draw_values(values, 20)
    assert sum(v[0] == "b" for v in drawn) == 3
    assert len(set(drawn)) == 20
    assert checks.draw_values(list(reversed(values)), 20) == drawn


@pytest.mark.m2_7
def test_causes_of_differences() -> None:
    stored = ("revenue", "A", "T", D("2020-03-31"), 1, Decimal("5.0000"))

    def fact(value: int, end: str, accn: str = "A") -> dict[str, object]:
        return {"accn": accn, "start": "2020-01-01", "end": end, "val": value}

    def cause(*facts: dict[str, object]) -> str:
        return checks.compare_value(stored, list(facts))[0]

    assert cause(fact(5, "2020-03-28")) == "equal"
    assert cause(fact(6, "2020-03-28")) == "value"
    assert cause(fact(5, "2020-06-30")) == "period"
    assert cause(fact(7, "2020-06-30")) == "only_fsds"
    assert cause(fact(5, "2020-03-28", "B")) == "only_fsds"
    absent = (*stored[:5], None)
    assert checks.compare_value(absent, [fact(5, "2020-03-28")])[:2] == ("only_api", Decimal(5))


@pytest.mark.m2_7
def test_days() -> None:
    closed = {D("2025-01-01"): "", D("2025-01-09"): "", D("2025-01-20"): ""}
    filings = {D("2025-01-02") + dt.timedelta(days=i): 1 for i in range(90)}
    del filings[D("2025-01-20")], filings[D("2025-01-02")]
    rows = checks.compare_days(closed, filings, ["2025q1"])
    kinds = {(day.isoformat(), kind) for day, kind, _ in rows if kind != "weekend_with_filing"}
    assert kinds == {
        ("2025-01-02", "open_without_filing"),
        ("2025-01-09", "closed_with_filing"),
        ("2025-01-09", "closed_not_a_holiday"),
        ("2025-02-17", "open_on_a_holiday"),
    }


@pytest.mark.m2_7
def test_quarters_of_a_year() -> None:
    def row(fq: int | None, value: int | None, method: str, reason: str | None, nine: int | None):
        end = {1: "2020-03-31", 2: "2020-06-30", 3: "2020-09-30", 4: "2020-12-31"}.get(fq or 4)
        amount = None if value is None else Decimal(value)
        year_to_date = None if nine is None else Decimal(nine)
        return (1, "A", "revenue", 2020, fq, D(end), amount, method, reason, year_to_date)

    counts: dict = {}
    misses: list = []
    rows = [
        row(1, 10, "reported", None, None),
        row(2, -1, "ytd_diff", None, None),
        row(3, 10, "reported", None, 20),
        row(4, None, "fy_minus_ytd3", "basis_unknown", None),
    ]
    checks.count_year(rows, counts, misses)
    count = counts[2020, "revenue"]
    assert (count.rows, count.values, count.derived, count.derived_nonpositive) == (4, 3, 1, 1)
    assert (count.checked, count.ties, count.refused_fourth) == (1, 0, {"basis_unknown": 1})
    assert misses == [
        (1, "A", "revenue", D("2020-09-30"), Decimal(19), Decimal(20), "up_to_1000_dollars")
    ]


@pytest.mark.m2_7
@pytest.mark.parametrize(
    ("assets", "other", "name"),
    [
        ("100", "100.0000", "equal"),
        ("100", "101", "up_to_one_dollar"),
        ("100", "0", "one_side_zero"),
        ("5000", "-5000", "opposite_sign"),
        ("1499592", "1499592000", "power_of_ten"),
        ("127457", "12757", "power_of_ten"),
        ("6141462000", "6141461000", "below_0.1_percent"),
        ("1092000", "1047000", "0.1_to_5_percent"),
        ("1000", "-900", "above_5_percent"),
    ],
)
def test_classes_of_balance_sheets(assets: str, other: str, name: str) -> None:
    assert checks.identity_class(Decimal(assets), Decimal(other)) == name


@pytest.mark.m2_7
@pytest.mark.parametrize(
    ("first", "second", "name"),
    [
        ("5", "5.0000", "equal"),
        ("1000000", "1001000", "up_to_1000_dollars"),
        ("10000000", "10001001", "below_0.1_percent"),
        ("100", "1000104", "above_5_percent"),
        ("1000000", "1050000", "0.1_to_5_percent"),
        ("1000000", "1060000", "above_5_percent"),
    ],
)
def test_size_of_a_difference(first: str, second: str, name: str) -> None:
    assert checks.difference_class(Decimal(first), Decimal(second)) == name
