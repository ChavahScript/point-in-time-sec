"""API loader (SPEC 16)."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest

from asfiled import api, load
from asfiled import db as database
from asfiled.config import UsageError
from asfiled.load import Filing

pytestmark = pytest.mark.m3_7
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RECORDED = FIXTURES / "api_recorded"
THROUGH = dt.date(2026, 12, 10)
D = dt.date.fromisoformat
RC = "RevenueFromContractWithCustomerExcludingAssessedTax"
RANKED = {
    "revenue": ["Revenues", RC, "SalesRevenueNet"],
    "net_income": ["NetIncomeLoss"],
    "total_assets": ["Assets"],
}
ADSH = "0000000901-26-000001"
LATEST = Filing(
    adsh="0000000901-26-000000",
    cik=901,
    name="TEST",
    sic=7372,
    countryba="US",
    afs="1-LAF",
    fye="1231",
    form="10-Q",
    period=D("2026-06-30"),
    filed=D("2026-08-01"),
    accepted=dt.datetime(2026, 8, 1, 9),
    nciks=1,
)


@pytest.mark.parametrize(
    ("end", "ddate", "tie"),
    [
        ("2009-05-29", "2009-05-31", False),
        ("2009-03-27", "2009-03-31", False),
        ("2025-11-28", "2025-11-30", False),
        ("2021-10-02", "2021-09-30", False),
        ("2023-01-01", "2022-12-31", False),
        ("2024-02-15", "2024-02-29", False),
        ("2024-02-14", "2024-01-31", False),
        ("2023-02-14", "2023-01-31", True),
        ("2013-06-15", "2013-05-31", True),
        ("2026-06-13", "2026-05-31", False),
        ("2026-09-30", "2026-09-30", False),
    ],
)
def test_ddate(end: str, ddate: str, tie: bool) -> None:
    assert api.round_ddate(D(end)) == (D(ddate), tie)


@pytest.mark.parametrize(
    ("days", "qtrs"), [(273, 3), (364, 4), (91, 1), (84, 1), (168, 2), (252, 3), (153, 2), (371, 4)]
)
def test_qtrs(days: int, qtrs: int) -> None:
    start = D("2024-01-01")
    assert api.round_qtrs(start, start + dt.timedelta(days=days - 1)) == qtrs
    assert api.round_qtrs(None, start) == 0


def test_qtrs_of_printed_dates() -> None:
    assert api.round_qtrs(D("2024-11-30"), D("2025-08-29")) == 3
    assert api.round_qtrs(D("2023-12-02"), D("2024-11-29")) == 4
    assert api.round_qtrs(D("2016-07-02"), D("2016-09-30")) == 1


def test_new_york() -> None:
    assert api.new_york("2026-10-28T12:57:35.000Z") == dt.datetime(2026, 10, 28, 8, 57, 35)
    assert api.new_york("2026-11-04T21:06:01.000Z") == dt.datetime(2026, 11, 4, 16, 6, 1)


def fact(value: int, start: str | None, end: str, **extra: Any) -> dict[str, Any]:
    row = {"end": end, "val": value, "accn": ADSH, "fy": 1, "fp": "Q9", "form": "10-Q"}
    return row | ({"start": start} if start else {}) | extra


def feed(form: str = "10-Q", report: str = "2026-09-26", **extra: Any) -> dict[str, Any]:
    recent = {
        "accessionNumber": [ADSH],
        "form": [form],
        "filingDate": ["2026-10-30"],
        "acceptanceDateTime": ["2026-10-30T20:05:10.000Z"],
        "reportDate": [report],
        "items": [""],
    }
    return {"name": "TEST CO", "fiscalYearEnd": "0103", "filings": {"recent": recent}} | extra


def facts(**tags: list[dict[str, Any]]) -> dict[str, Any]:
    return {"facts": {"us-gaap": {tag: {"units": {"USD": rows}} for tag, rows in tags.items()}}}


NOW = fact(110, "2026-06-28", "2026-09-26")
YEAR_AGO = fact(100, "2025-06-29", "2025-09-27")
HISTORY = api.History(LATEST, frozenset({"Revenues"}), {(D("2025-09-30"), 1): Decimal(100)})


def plan(
    companyfacts: dict[str, Any],
    *,
    history: api.History | None = HISTORY,
    decision: str = "",
    loaded: frozenset[str] = frozenset(),
    through: dt.date = THROUGH,
    the_feed: dict[str, Any] | None = None,
) -> api.Plan:
    decisions = {ADSH: decision} if decision else {}
    return api.plan_company(
        901, the_feed or feed(), companyfacts, history, loaded, RANKED, decisions, through
    )


def test_plain_filing() -> None:
    result = plan(facts(Revenues=[NOW, YEAR_AGO], Assets=[fact(9, None, "2026-09-26")]))
    assert result.manual == []
    assert result.numbers == {
        (ADSH, "Revenues", D("2026-09-30"), 1): Decimal(110),
        (ADSH, "Revenues", D("2025-09-30"), 1): Decimal(100),
        (ADSH, "Assets", D("2026-09-30"), 0): Decimal(9),
    }
    filing = result.filings[0]
    assert filing.fye == "1231"
    assert filing.period == D("2026-09-30")
    assert filing.accepted == dt.datetime(2026, 10, 30, 16, 5, 10)
    assert (filing.sic, filing.countryba, filing.afs, filing.nciks) == (7372, "US", "1-LAF", 1)


def test_frame_makes_no_difference() -> None:
    with_frame = plan(facts(Revenues=[NOW | {"frame": "CY2026Q3"}, YEAR_AGO]))
    without = plan(facts(Revenues=[NOW, YEAR_AGO]))
    assert with_frame.numbers == without.numbers


def test_form_of_the_fact_is_not_read_but_the_filing_must_have_a_known_form() -> None:
    other = fact(5, "2026-06-28", "2026-09-26", accn="0000000901-26-000009", form="8-K")
    result = plan(facts(Revenues=[NOW, YEAR_AGO, other]))
    assert len(result.numbers) == 2
    assert plan(facts(Revenues=[NOW]), the_feed=feed("8-K")).filings == []


def test_notes_do_not_replace_the_usual_revenue_tag() -> None:
    result = plan(facts(**{RC: [NOW, YEAR_AGO]}))
    assert result.filings == []
    assert result.manual[0].reason == "revenue_tag_missing"
    both = plan(facts(Revenues=[NOW, YEAR_AGO], **{RC: [fact(1, "2026-06-28", "2026-09-26")]}))
    assert {key[1] for key in both.numbers} == {"Revenues"}
    decided = plan(facts(**{RC: [NOW, YEAR_AGO]}), decision=f"tag:{RC}")
    assert len(decided.numbers) == 2


def test_unclear_history_of_tags() -> None:
    mixed = api.History(LATEST, frozenset({"Revenues", RC}), HISTORY.revenue)
    assert plan(facts(Revenues=[NOW]), history=mixed).manual[0].reason == "revenue_tag_unclear"
    assert plan(facts(Revenues=[NOW]), history=None).manual[0].reason == "no_history"


def test_comparative() -> None:
    changed = fact(101, "2025-06-29", "2025-09-27")
    assert plan(facts(Revenues=[NOW, changed])).manual[0].reason == "comparative_differs"
    assert plan(facts(Revenues=[NOW])).manual[0].reason == "comparative_missing"
    assert len(plan(facts(Revenues=[NOW, changed]), decision="accept").numbers) == 2
    assert plan(facts(Revenues=[NOW, changed]), decision="skip").skipped == {"decided_skip": 1}


def test_comparative_of_a_year() -> None:
    year = fact(400, "2025-09-28", "2026-09-26")
    before = fact(390, "2024-09-29", "2025-09-27")
    history = api.History(LATEST, frozenset({"Revenues"}), {(D("2025-09-30"), 4): Decimal(391)})
    result = plan(facts(Revenues=[year, before]), history=history, the_feed=feed("10-K"))
    assert result.manual[0].reason == "comparative_differs"


def test_conflicting_facts() -> None:
    twice = fact(7, "2026-07-10", "2026-09-26")
    result = plan(facts(Revenues=[NOW, YEAR_AGO, twice]))
    assert result.manual[0].reason == "conflicting_facts"
    income = [fact(1, "2026-06-28", "2026-09-26"), fact(2, "2026-07-10", "2026-09-26")]
    result = plan(facts(Revenues=[NOW, YEAR_AGO], NetIncomeLoss=income))
    assert result.conflicts == 1
    assert {key[1] for key in result.numbers} == {"Revenues"}


def test_already_loaded_later_and_without_facts() -> None:
    good = facts(Revenues=[NOW, YEAR_AGO])
    assert plan(good, loaded=frozenset({ADSH})).skipped == {"already_loaded": 1}
    assert plan(good, through=D("2026-10-29")).filings == []
    assert plan(facts()).manual[0].reason == "no_facts"
    assert plan(facts(), the_feed=feed("10-K/A")).skipped == {"amendment_without_numbers": 1}


def test_long_and_very_short_durations_are_left_out() -> None:
    odd = [fact(1, "2020-01-01", "2026-09-26"), fact(2, "2026-09-20", "2026-09-26")]
    result = plan(facts(Revenues=[NOW, YEAR_AGO], NetIncomeLoss=odd))
    assert {key[1] for key in result.numbers} == {"Revenues"}


def recorded(cik: int) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    body = (RECORDED / f"CIK{cik:010d}.companyfacts.json").read_bytes()
    sub = json.loads((RECORDED / f"CIK{cik:010d}.submissions.json").read_text(encoding="utf-8"))
    return sub, json.loads(body, parse_float=Decimal), body


def real_plan(cik: int, stored: dict[tuple[dt.date, int], int], fye: str) -> api.Plan:
    sub, companyfacts, _ = recorded(cik)
    values = {key: Decimal(value) for key, value in stored.items()}
    latest = Filing(**{**LATEST.__dict__, "cik": cik, "fye": fye})
    with_tag = api.History(latest, frozenset({RC}), values)
    ranked = {"revenue": RANKED["revenue"], "all": sorted(companyfacts["facts"]["us-gaap"])}
    ranked["all"] = [tag for tag in ranked["all"] if tag not in ranked["revenue"]]
    return api.plan_company(cik, sub, companyfacts, with_tag, frozenset(), ranked, {}, THROUGH)


def test_recorded_quarter() -> None:
    result = real_plan(789019, {(D("2025-09-30"), 1): 77_673_000_000}, "0630")
    adsh = "0001193125-26-436133"
    assert [f.adsh for f in result.filings] == [adsh]
    assert result.filings[0].accepted == dt.datetime(2026, 10, 28, 16, 7, 39)
    expected = {
        (RC, "2026-09-30", 1): 92_279_000_000,
        (RC, "2025-09-30", 1): 77_673_000_000,
        ("NetIncomeLoss", "2026-09-30", 1): 36_629_000_000,
        ("NetIncomeLoss", "2025-09-30", 1): 27_747_000_000,
        ("OperatingIncomeLoss", "2026-09-30", 1): 45_915_000_000,
        ("OperatingIncomeLoss", "2025-09-30", 1): 37_961_000_000,
        ("CostOfGoodsAndServicesSold", "2026-09-30", 1): 29_720_000_000,
        ("CostOfGoodsAndServicesSold", "2025-09-30", 1): 24_043_000_000,
        ("NetCashProvidedByUsedInOperatingActivities", "2026-09-30", 1): 58_000_000_000,
        ("NetCashProvidedByUsedInOperatingActivities", "2025-09-30", 1): 45_057_000_000,
        ("PaymentsToAcquirePropertyPlantAndEquipment", "2026-09-30", 1): 39_367_000_000,
        ("PaymentsToAcquirePropertyPlantAndEquipment", "2025-09-30", 1): 19_394_000_000,
        ("Assets", "2026-09-30", 0): 779_403_000_000,
        ("Assets", "2026-06-30", 0): 758_376_000_000,
        ("LiabilitiesAndStockholdersEquity", "2026-09-30", 0): 779_403_000_000,
        ("LiabilitiesAndStockholdersEquity", "2026-06-30", 0): 758_376_000_000,
        ("AccountsReceivableNetCurrent", "2026-09-30", 0): 62_084_000_000,
        ("AccountsReceivableNetCurrent", "2026-06-30", 0): 80_876_000_000,
        ("CashAndCashEquivalentsAtCarryingValue", "2026-09-30", 0): 20_281_000_000,
        ("CashAndCashEquivalentsAtCarryingValue", "2026-06-30", 0): 20_935_000_000,
        ("InventoryNet", "2026-09-30", 0): 1_835_000_000,
        ("InventoryNet", "2026-06-30", 0): 1_397_000_000,
        ("StockholdersEquity", "2026-09-30", 0): 470_509_000_000,
        ("StockholdersEquity", "2026-06-30", 0): 442_387_000_000,
        ("StockholdersEquity", "2025-09-30", 0): 363_076_000_000,
    }
    assert result.numbers == {
        (adsh, tag, D(ddate), qtrs): value for (tag, ddate, qtrs), value in expected.items()
    }


def test_recorded_year() -> None:
    result = real_plan(320193, {(D("2025-09-30"), 4): 416_161_000_000}, "0930")
    adsh = "0000320193-26-000026"
    assert [(f.adsh, f.form, f.period) for f in result.filings] == [(adsh, "10-K", D("2026-09-30"))]
    revenue = {key[2:]: value for key, value in result.numbers.items() if key[1] == RC}
    assert revenue == {
        (D("2024-09-30"), 4): 391_035_000_000,
        (D("2025-09-30"), 4): 416_161_000_000,
        (D("2026-09-30"), 4): 478_834_000_000,
    }
    assert len(result.numbers) == 32


def test_store_and_history(db: psycopg.Connection) -> None:
    db.execute("truncate raw.num, raw.filing, raw.batch")
    load.load_folder(db, FIXTURES / "msft_fy2017", refresh=True)
    history = api.read_history(db, 789019, RANKED["revenue"])
    assert history is not None
    assert history.revenue_tags == {"SalesRevenueNet", RC}
    assert history.latest.fye == "0630"
    assert history.revenue[D("2017-06-30"), 4] == 96_571_000_000
    assert history.revenue[D("2016-09-30"), 1] == 21_928_000_000
    _, _, body = recorded(789019)
    result = real_plan(789019, {(D("2025-09-30"), 1): 77_673_000_000}, "0630")
    now = dt.datetime(2026, 12, 11, tzinfo=dt.UTC)
    api.store(db, 789019, result, body, now, THROUGH)
    row = db.execute(
        "select accepted_precision, source, count(*) from raw.filing join raw.batch"
        " using (batch_id) join raw.num using (filing_id) where adsh = '0001193125-26-436133'"
        " group by 1, 2"
    ).fetchone()
    assert row == ("s", "companyfacts", 25)
    database.refresh_views(db)


def test_manual_list(tmp_path: Path) -> None:
    path = tmp_path / "api_manual.csv"
    entry = api.Manual(901, "T", ADSH, "10-Q", LATEST.accepted, "comparative_differs", "x")
    assert api.write_manual([entry], {}, path) == 1
    first = path.read_text(encoding="utf-8")
    path.write_text(first.replace("x,,", "x,accept,restated in this 10-Q"), encoding="utf-8")
    rows = api.read_decisions(path)
    assert rows[ADSH]["decision"] == "accept"
    assert api.write_manual([], rows, path) == 0
    assert "restated in this 10-Q" in path.read_text(encoding="utf-8")
    path.write_text(first.replace("x,,", "x,accept,"), encoding="utf-8")
    with pytest.raises(UsageError, match="note"):
        api.read_decisions(path)
