"""Closed days (SPEC 7)."""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest

from asfiled import days
from asfiled.config import ROOT, AsFiledError

pytestmark = pytest.mark.m2_1
FOLDER = Path(__file__).resolve().parents[1] / "fixtures" / "daily_index"
D = dt.date.fromisoformat


def listing(name: str) -> dict[str, Any]:
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def test_recorded_listings() -> None:
    future = [
        {"day": "2025-12-24", "reason": "listed", "source": "future"},
        {"day": "2025-12-30", "reason": "listed as open", "source": "future"},
        {"day": "2026-01-01", "reason": "New Year's Day", "source": "future"},
    ]
    rows = days.closed_days(
        {(2025, 4): listing("2025_QTR4"), (2021, 4): listing("2021_QTR4")}, future
    )
    closed = "2021-10-11 2021-11-11 2021-11-25 2021-12-24 2021-12-31 2025-10-13 2025-11-11"
    closed += " 2025-11-27 2025-12-24 2025-12-25 2025-12-26 2026-01-01"
    assert [row[0].isoformat() for row in rows] == closed.split(" ")
    assert rows[-1] == (D("2026-01-01"), "New Year's Day", "future")
    assert rows[-4][1] == "listed"
    assert rows[0][2].endswith("/2021/QTR4/index.json")


def test_compressed_index_files_count() -> None:
    first = min(days.listing_days(listing("2011_QTR3")))
    assert first == D("2011-07-01")


def test_days_after_the_last_listed_file_are_not_past_days() -> None:
    rows = days.closed_days({(2030, 1): listing("synthetic_2030_QTR1")}, [])
    assert [row[0] for row in rows] == [D("2030-01-01"), D("2030-01-03")]
    proven = days.closed_days({(2030, 1): listing("synthetic_2030_QTR1")}, [], [D("2030-01-03")])
    assert [row[0] for row in proven] == [D("2030-01-01")]


def test_empty_listing_writes_nothing() -> None:
    with pytest.raises(AsFiledError, match="nothing was written"):
        days.closed_days({(2030, 1): {"directory": {"item": []}}}, [])


def test_federal_holidays() -> None:
    assert len(days.federal_holidays(2026)) == 11
    assert D("2021-12-31") in days.federal_holidays(2021)
    assert D("2027-12-31") in days.federal_holidays(2027)
    assert D("2021-01-20") in days.federal_holidays(2021)
    assert D("2011-01-01") not in days.federal_holidays(2011)
    with (ROOT / "reference" / "closed_days_future.csv").open(encoding="utf-8") as file:
        future = {D(row["day"]) for row in csv.DictReader(file)}
    assert future == days.federal_holidays(2026) | days.federal_holidays(2027)


@pytest.mark.needs_sec_fixture
def test_reference_file() -> None:
    path = ROOT / "reference" / "edgar_closed_days.csv"
    if not path.exists():
        pytest.skip("not built yet: needs SEC_USER_AGENT")
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    found = [D(row["day"]) for row in rows]
    assert found == sorted(set(found))
    assert all(day.isoweekday() <= 5 for day in found)
    assert all(row["source"] for row in rows)
    for text in ("2012-12-24", "2018-12-05", "2024-12-24", "2025-01-09", "2025-12-26"):
        assert D(text) in found
    for text in ("2012-10-29", "2012-10-30", "2021-01-20", "2016-03-31", "2023-07-10"):
        assert D(text) not in found
    assert days.federal_holidays(2026) | days.federal_holidays(2027) <= set(found)
