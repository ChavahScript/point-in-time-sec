"""Leak table: LK-T1 to LK-T6 (SPEC 13)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
import spec_support as s
from spec_support import ADBE, REVENUES, D, adsh_of, doc

pytestmark = pytest.mark.m2_9

CLOCKS = {"period_end", "plus_45_90", "latest_value", "both"}
COLUMNS = (
    "clock",
    "cells",
    "differ",
    "early_period",
    "late_period",
    "other_value",
    "facts",
    "early_facts",
    "median_days_early",
    "p90_days_early",
)


def leak_table(db, ciks: list[int], d0: str, d1: str) -> dict[str, dict[str, Any]]:
    rows = db.execute(
        f"select {', '.join(COLUMNS)} from core.leak_table(%s::int[], %s::date, %s::date)",
        (ciks, d0, d1),
    ).fetchall()
    table = {row[0]: dict(zip(COLUMNS[1:], row[1:], strict=True)) for row in rows}
    assert len(table) == len(rows)
    assert set(table) == CLOCKS
    return table


def leak_facts(db, ciks: list[int]) -> dict[tuple, tuple]:
    rows = db.execute(
        "select cik, item, ddate, qtrs, is_annual, first_value, first_known, last_value,"
        " last_since from core.leak_facts(%s::int[])",
        (ciks,),
    ).fetchall()
    found = {row[:3]: row[3:] for row in rows}
    assert len(found) == len(rows), "one current-period fact per (cik, item, ddate)"
    return found


def test_lk_t1_toy(load_fixtures) -> None:
    db = load_fixtures("leak_toy")
    table = leak_table(db, [6], "2020-05-31", "2020-10-31")
    expected = {
        # differ, early_period, late_period, other_value, early_facts, median days early
        "period_end": (2, 2, 0, 0, 2, 38),
        "plus_45_90": (0, 0, 0, 0, 0, None),
        "latest_value": (1, 0, 0, 1, 1, 39),
        "both": (3, 2, 0, 1, 2, 38),
    }
    for clock, values in expected.items():
        row = table[clock]
        assert row["cells"] == 6
        assert row["facts"] == 2
        assert (
            row["differ"],
            row["early_period"],
            row["late_period"],
            row["other_value"],
            row["early_facts"],
            row["median_days_early"],
        ) == values, clock
    # Linear interpolation over one value, and over 38 and 38.
    assert table["latest_value"]["p90_days_early"] == 39
    assert table["period_end"]["p90_days_early"] == 38
    assert table["plus_45_90"]["p90_days_early"] is None


def test_leak_facts_of_the_toy(load_fixtures) -> None:
    db = load_fixtures("leak_toy")
    assert leak_facts(db, [6]) == {
        (6, "revenue", D("2020-03-31")): (
            1, False, Decimal(100), D("2020-05-08"), Decimal(100), D("2020-05-08"),
        ),
        (6, "revenue", D("2020-06-30")): (
            1, False, Decimal(110), D("2020-08-07"), Decimal(105), D("2020-09-15"),
        ),
    }  # fmt: skip


@pytest.mark.parametrize("name", s.TOY_FIXTURES)
def test_lk_t2_parts_add_up(load_fixtures, name: str) -> None:
    db = load_fixtures(name)
    days = s.known_dates(db)
    first, last = s.month_end(days[0], -2), s.month_end(days[-1], 5)
    for clock, row in leak_table(db, s.all_ciks(db), str(first), str(last)).items():
        assert row["early_period"] + row["late_period"] + row["other_value"] == row["differ"]
        assert 0 <= row["differ"] <= row["cells"], clock
        assert row["cells"] > 0
        assert 0 <= row["early_facts"] <= row["facts"]


def test_lk_t3_adobe(load_fixtures) -> None:
    db = load_fixtures("adbe_fy2025")
    fact = leak_facts(db, [ADBE])[ADBE, "revenue", D("2025-11-30")]
    qtrs, is_annual, first_value, first_known, last_value, last_since = fact
    assert (qtrs, is_annual, first_known) == (4, True, D("2026-01-15"))
    assert first_value == last_value == 23_769_000_000
    assert last_since == D("2026-01-15")
    assert (first_known - D("2025-11-30")).days == 46
    # Shown from 2025-11-30 on by period_end, from 2026-02-28 on by plus_45_90.
    early = leak_table(db, [ADBE], "2025-11-30", "2025-12-31")["period_end"]
    assert (early["cells"], early["early_period"]) == (2, 2)
    late = leak_table(db, [ADBE], "2026-01-31", "2026-01-31")["plus_45_90"]
    assert (late["cells"], late["late_period"]) == (1, 1)
    shown = leak_table(db, [ADBE], "2026-02-28", "2026-02-28")["plus_45_90"]
    assert (shown["cells"], shown["differ"]) == (1, 0)


def test_lk_t3_days_over_all_facts_of_adobe(load_fixtures) -> None:
    """By hand: 25, 44, 26, 25, 24 and 46 days from period end to known_date."""
    db = load_fixtures("adbe_fy2025")
    row = leak_table(db, [ADBE], "2024-09-30", "2026-03-31")["period_end"]
    assert (row["facts"], row["early_facts"]) == (6, 6)
    assert row["median_days_early"] == Decimal("25.5")
    assert row["p90_days_early"] == 45
    late = leak_table(db, [ADBE], "2024-09-30", "2026-03-31")["plus_45_90"]
    assert (late["early_facts"], late["median_days_early"]) == (0, None)


def test_lk_t4_known_on_the_period_end(load_fixtures) -> None:
    db = load_fixtures()
    ends = ["2020-03-31", "2020-06-30", "2020-09-30", "2020-11-30"]
    s.store(
        db,
        [
            doc(adsh_of(8, i), 8, "10-Q", end, f"{end} 09:00", (REVENUES, end, 1, 10 * i))
            for i, end in enumerate(ends, start=1)
        ],
    )
    row = leak_table(db, [8], "2020-01-31", "2020-12-31")["period_end"]
    assert row["cells"] > 0
    assert row["differ"] == 0
    assert (row["facts"], row["early_facts"], row["median_days_early"]) == (4, 0, None)


def test_lk_t5_no_restatement(load_fixtures) -> None:
    db = load_fixtures()
    s.store(
        db,
        [
            doc(
                adsh_of(8, 1), 8, "10-Q", "2020-03-31", "2020-05-08 09:00",
                (REVENUES, "2020-03-31", 1, 10),
            ),
            doc(
                adsh_of(8, 2), 8, "10-Q", "2020-06-30", "2020-08-07 09:00",
                (REVENUES, "2020-06-30", 1, 11), (REVENUES, "2020-03-31", 1, "10.0000"),
            ),
        ],
    )  # fmt: skip
    row = leak_table(db, [8], "2020-01-31", "2020-12-31")["latest_value"]
    assert row["cells"] > 0
    assert (row["differ"], row["early_facts"]) == (0, 0)


def test_lk_t6_one_filing(load_fixtures) -> None:
    """Known on 2020-05-08; 92 days later is 2020-08-08: three month ends count."""
    db = load_fixtures()
    s.store(
        db,
        [
            doc(
                adsh_of(8, 1), 8, "10-Q", "2020-03-31", "2020-05-08 09:00",
                (REVENUES, "2020-03-31", 1, 10),
            )
        ],
    )  # fmt: skip
    for row in leak_table(db, [8], "2020-01-31", "2020-12-31").values():
        assert row["cells"] == 3


def test_lk_1_first_and_last_day(load_fixtures) -> None:
    """The window starts on the first known_date and includes the day 92 days after the last."""
    db = load_fixtures()
    ends = [("2020-04-30", 1), ("2020-07-31", 1)]
    s.store(
        db,
        [
            doc(
                adsh_of(8, 1), 8, "10-Q", "2020-03-31", "2020-04-30 09:00",
                (REVENUES, "2020-03-31", 1, 10),
            )
        ],
    )  # fmt: skip
    for day, cells in ends:
        assert leak_table(db, [8], day, day)["latest_value"]["cells"] == cells, day
    # 2020-04-30 plus 92 days is 2020-07-31.
    assert leak_table(db, [8], "2020-08-31", "2020-08-31")["latest_value"]["cells"] == 0


def test_clock_y_takes_the_longest_duration(load_fixtures) -> None:
    """13.1: for operating cash flow the current-period fact is the year-to-date number."""
    db = load_fixtures("toy_a")
    facts = leak_facts(db, [1])
    found = {key[2]: value[0] for key, value in facts.items() if key[1] == "operating_cash_flow"}
    assert found == {
        D("2019-03-31"): 1,
        D("2019-06-30"): 2,
        D("2019-09-30"): 3,
        D("2019-12-31"): 4,
        D("2020-03-31"): 1,
    }
    revenue = {key[2]: value[0] for key, value in facts.items() if key[1] == "revenue"}
    assert revenue == {
        D("2019-03-31"): 1,
        D("2019-06-30"): 1,
        D("2019-09-30"): 1,
        D("2019-12-31"): 4,
        D("2020-03-31"): 1,
    }
    restated = facts[1, "revenue", D("2019-12-31")]
    assert restated[2:] == (470, D("2020-02-20"), 460, D("2020-06-15"))


def test_comparatives_are_not_current_period_facts(load_fixtures) -> None:
    db = load_fixtures("msft_fy2017")
    ends = {key[2] for key in leak_facts(db, [s.MSFT])}
    assert D("2016-03-31") not in ends
    assert D("2016-06-30") not in ends
    assert D("2016-09-30") in ends
