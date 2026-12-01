"""Golden file: GD-T1 to GD-T3 (TESTING 7). The values are transcribed elsewhere."""

from __future__ import annotations

import csv
import datetime as dt
import re
from decimal import Decimal

import pytest
import spec_support as s
from spec_support import FIXTURES, ROOT, D

pytestmark = [pytest.mark.m2_8, pytest.mark.golden]

PATH = ROOT / "tests" / "golden" / "golden_20.csv"
ROWS_FOLDER = FIXTURES / "golden_rows"
COLUMNS = [
    "case_id",
    "cik",
    "company",
    "quarter_end",
    "as_of",
    "fy",
    "fq",
    "revenue",
    "net_income",
    "total_assets",
    "unit",
    "revenue_long",
    "revenue_short",
    "net_income_long",
    "net_income_short",
    "accession_1",
    "accession_2",
    "section",
    "transcribed_on",
    "note",
]
VALUES = ("revenue", "net_income", "total_assets")
CODES = ("no_fye", "fye_changed", "off_calendar", "missing_ytd", "basis_unknown")
CASES = [f"g{i:02d}" for i in range(1, 21)]


def golden() -> dict[str, dict[str, str]]:
    if not PATH.exists():
        pytest.skip("not built yet: tests/golden/golden_20.csv (TESTING 7)")
    with PATH.open(encoding="utf-8", newline="") as file:
        return {row["case_id"]: row for row in csv.DictReader(file)}


def amount(text: str, unit: str) -> Decimal:
    return Decimal(text.replace(",", "").strip()) * Decimal(unit)


def expected(row: dict[str, str], item: str) -> Decimal | None:
    text = row[item].strip()
    return None if text == "expect_none" else amount(text, row["unit"])


@pytest.fixture
def golden_store(load_fixtures):
    """The raw rows of the 20 companies and the closed days of EDGAR, not those of the fixture."""
    from asfiled import db as database

    if not ROWS_FOLDER.exists():
        pytest.skip("not built yet: needs SEC_USER_AGENT (tests/fixtures/golden_rows)")
    db = load_fixtures("golden_rows")
    database.sync_closed_days(db, ROOT / "reference" / "edgar_closed_days.csv")
    s.refresh(db)
    return db


def compare(row: dict[str, str], quarters: dict[tuple, s.Q]) -> list[str]:
    cik, end = int(row["cik"]), D(row["quarter_end"])
    misses = []
    for item in VALUES:
        want = expected(row, item)
        found = quarters.get((cik, item, end))
        value = None if found is None else found.value
        if value != want:
            misses.append(f"{row['case_id']} {item}: file {want}, store {value}")
        if want is None and found is not None:
            codes = [code for code in CODES if code in row["note"]]
            if found.reason not in codes:
                misses.append(f"{row['case_id']} {item}: reason {found.reason}, note {codes}")
        if found is not None and found.reason not in CODES[:3]:
            label = (str(found.fy), str(found.fq))
            if label != (row["fy"], row["fq"]):
                misses.append(f"{row['case_id']} {item}: label {label}")
    return misses


@pytest.mark.needs_sec_fixture
@pytest.mark.parametrize("case_id", CASES)
def test_gd_t1_store(golden_store, case_id: str) -> None:
    row = golden()[case_id]
    cik = int(row["cik"])
    misses = compare(row, s.quarters(golden_store, D(row["as_of"]), [cik]))
    assert misses == [], "\n".join(misses)


@pytest.fixture(scope="module")
def golden_oracle():
    from asfiled.core import oracle

    if not ROWS_FOLDER.exists():
        pytest.skip("not built yet: needs SEC_USER_AGENT (tests/fixtures/golden_rows)")
    filings, facts = oracle.read_fsds(ROWS_FOLDER, s.ITEM_TAGS)
    closed = s.closed_days(ROOT / "reference" / "edgar_closed_days.csv")
    return oracle.Oracle(filings, facts, s.ITEM_TAGS, closed)


@pytest.mark.needs_sec_fixture
@pytest.mark.parametrize("case_id", CASES)
def test_gd_t2_oracle(golden_oracle, case_id: str) -> None:
    row = golden()[case_id]
    cik = int(row["cik"])
    answer = s.oracle_quarters(golden_oracle.quarters(D(row["as_of"]), [cik]))
    misses = compare(row, answer)
    assert misses == [], "\n".join(misses)


# Company and quarter ends of the worked examples of SPEC 8 to 11, and of SPEC 15.
WORKED = {
    s.MSFT: (D("2016-03-31"), D("2018-06-30")),
    s.ADBE: (D("2023-11-30"), D("2025-11-30")),
}
ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}")


def test_gd_t3_file() -> None:
    rows = golden()
    with PATH.open(encoding="utf-8", newline="") as file:
        lines = list(csv.reader(file))
    assert lines[0] == COLUMNS
    assert [line[0] for line in lines[1:]] == CASES
    assert len(rows) == 20
    for case_id, row in rows.items():
        assert ACCESSION.fullmatch(row["accession_1"]), case_id
        assert row["accession_2"] == "" or ACCESSION.fullmatch(row["accession_2"]), case_id
        assert row["section"].strip(), case_id
        assert row["unit"] in ("1", "1000", "1000000"), case_id
        dt.date.fromisoformat(row["transcribed_on"])
        end, as_of = D(row["quarter_end"]), D(row["as_of"])
        assert end == s.month_end(end), f"{case_id}: ddate is a month end"
        assert end < as_of, case_id
        if int(row["cik"]) in WORKED:
            first, last = WORKED[int(row["cik"])]
            assert not first <= end <= last, f"{case_id} is a worked example"
        for item in VALUES:
            if row[item] == "expect_none":
                continue
            amount(row[item], row["unit"])
            long, short = row.get(f"{item}_long", ""), row.get(f"{item}_short", "")
            if long or short:
                assert amount(long, row["unit"]) - amount(short, row["unit"]) == amount(
                    row[item], row["unit"]
                ), f"{case_id} {item}"
        if row["fq"] == "4" and row["revenue"] != "expect_none":
            assert row["revenue_long"], case_id
            assert row["net_income_long"], case_id
    assert rows["g19"]["revenue"] == "expect_none"
    for case_id in ("g13", "g14", "g15"):
        assert rows[case_id]["fq"] == "4"
        assert D(rows[case_id]["quarter_end"]).month != 12
    for case_id in CASES[:12]:
        assert rows[case_id]["as_of"] == "2026-09-30"
    assert rows["g16"]["cik"] == rows["g17"]["cik"]
    assert rows["g16"]["quarter_end"] == rows["g17"]["quarter_end"]
    assert D(rows["g16"]["as_of"]) < D(rows["g17"]["as_of"])
