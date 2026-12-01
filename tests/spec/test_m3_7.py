"""API loader for the newest quarter: AP-T1 to AP-T11 (SPEC 16)."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import spec_support as s
from spec_support import FIXTURES, RC, REVENUES, D

pytestmark = pytest.mark.m3_7

THROUGH = D("2026-12-10")
CIK = 901
ADSH = "0000000901-26-000007"
OLD = "0000000901-26-000003"
RANKED = {item: list(tags) for item, (_, _, tags) in s.ITEMS.items()}


@pytest.fixture
def api():
    from asfiled import api

    return api


# Rounding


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
    ],
)
def test_ap_t1_ddate(api, end: str, ddate: str, tie: bool) -> None:
    assert api.round_ddate(D(end)) == (D(ddate), tie)


def nearest_month_end(day: dt.date) -> dt.date:
    """AP-3; a tie goes to the earlier month end."""
    before, after = s.month_end(day, -1), s.month_end(day)
    return after if (after - day) < (day - before) else before


def test_ap_t1_every_day_of_eight_years(api) -> None:
    for i in range(365 * 8):
        day = D("2019-01-01") + dt.timedelta(days=i)
        assert api.round_ddate(day)[0] == nearest_month_end(day), day


def quarters_of(start: dt.date | None, end: dt.date) -> int:
    """AP-4, exactly."""
    if start is None:
        return 0
    ratio = Fraction((end - start).days + 1) / Fraction("91.3125")
    return int(ratio + Fraction(1, 2))


@pytest.mark.parametrize(
    ("start", "end", "qtrs"),
    [
        ("2024-11-30", "2025-08-29", 3),
        ("2023-12-02", "2024-11-29", 4),
        ("2025-05-31", "2025-08-29", 1),
        ("2016-07-02", "2016-09-30", 1),
        (None, "2025-08-29", 0),
    ],
)
def test_ap_t1_qtrs(api, start: str | None, end: str, qtrs: int) -> None:
    assert api.round_qtrs(None if start is None else D(start), D(end)) == qtrs


@pytest.mark.parametrize(
    ("days", "qtrs"), [(84, 1), (168, 2), (252, 3), (153, 2), (371, 4), (364, 4), (91, 1), (273, 3)]
)
def test_ap_t1_qtrs_of_days(api, days: int, qtrs: int) -> None:
    start = D("2024-01-01")
    end = start + dt.timedelta(days=days - 1)
    assert api.round_qtrs(start, end) == qtrs == quarters_of(start, end)


# One filing


def fact(value: int, start: str | None, end: str, **other: Any) -> dict[str, Any]:
    row: dict[str, Any] = {"end": end, "val": value, "accn": ADSH, "fy": 2026, "fp": "Q3"}
    row |= {"form": "10-Q", "filed": "2026-10-30"}
    return row | ({"start": start} if start else {}) | other


NOW = fact(110, "2026-07-01", "2026-09-30")
BEFORE = fact(100, "2025-07-01", "2025-09-30")


def companyfacts(**tags: list[dict[str, Any]]) -> dict[str, Any]:
    return {"facts": {"us-gaap": {tag: {"units": {"USD": rows}} for tag, rows in tags.items()}}}


def feed(
    form: str = "10-Q",
    report: str = "2026-09-30",
    accepted: str = "2026-10-30T20:05:10.000Z",
    adsh: str = ADSH,
    items: str = "",
) -> dict[str, Any]:
    recent = {
        "accessionNumber": [adsh],
        "form": [form],
        "filingDate": ["2026-10-30"],
        "acceptanceDateTime": [accepted],
        "reportDate": [report],
        "items": [items],
    }
    return {
        "name": "INVENTED CO",
        "fiscalYearEnd": "0103",
        "filings": {"recent": recent, "files": []},
    }


def history(
    api, tag: str = REVENUES, stored: dict[tuple[str, int], int] | None = None, fye: str = "1231"
) -> Any:
    from asfiled.load import Filing

    latest = Filing(
        adsh=OLD,
        cik=CIK,
        name="INVENTED CO",
        sic=3711,
        countryba="US",
        afs="2-ACC",
        fye=fye,
        form="10-Q",
        period=D("2026-06-30"),
        filed=D("2026-08-01"),
        accepted=dt.datetime(2026, 8, 1, 9),
        nciks=1,
    )
    if stored is None:
        stored = {("2025-09-30", 1): 100}
    values = {(D(day), qtrs): Decimal(value) for (day, qtrs), value in stored.items()}
    return api.History(latest, frozenset({tag}), values)


def plan(api, facts: dict, the_feed: dict | None = None, **other: Any) -> Any:
    options = {"history": history(api), "loaded": frozenset(), "through": THROUGH} | other
    return api.plan_company(
        CIK,
        the_feed or feed(),
        facts,
        options["history"],
        options["loaded"],
        RANKED,
        {},
        options["through"],
    )


def numbers(result: Any) -> dict[tuple, Decimal]:
    return {tuple(key): value for key, value in result.numbers.items()}


@pytest.mark.parametrize(
    ("utc", "new_york"),
    [
        ("2026-10-30T20:05:10.000Z", "2026-10-30 16:05:10"),
        ("2026-11-04T21:06:01.000Z", "2026-11-04 16:06:01"),
        ("2026-11-05T02:30:00.000Z", "2026-11-04 21:30:00"),
    ],
)
def test_ap_t2_acceptance_time(api, db, utc: str, new_york: str) -> None:
    result = plan(api, companyfacts(Revenues=[NOW, BEFORE]), feed(accepted=utc))
    assert result.filings[0].accepted == dt.datetime.fromisoformat(new_york)
    assert result.filings[0].accepted.tzinfo is None
    s.empty(db)
    api.store(db, CIK, result, b"{}", dt.datetime(2026, 12, 11, tzinfo=dt.UTC), THROUGH)
    assert db.execute(
        "select f.accepted, f.accepted_precision, b.source from raw.filing f"
        " join raw.batch b using (batch_id)"
    ).fetchall() == [(dt.datetime.fromisoformat(new_york), "s", "companyfacts")]


def test_ap_t3_frame_is_ignored(api) -> None:
    plain = plan(api, companyfacts(Revenues=[NOW, BEFORE]))
    framed = plan(
        api, companyfacts(Revenues=[NOW | {"frame": "CY2026Q3"}, BEFORE | {"frame": "CY2025Q3"}])
    )
    assert numbers(plain) == numbers(framed) != {}
    assert numbers(plain) == {
        (ADSH, REVENUES, D("2026-09-30"), 1): Decimal(110),
        (ADSH, REVENUES, D("2025-09-30"), 1): Decimal(100),
    }


def test_ap_6_fy_and_fp_are_ignored(api) -> None:
    odd = {"fy": 1999, "fp": "FY"}
    assert numbers(plan(api, companyfacts(Revenues=[NOW | odd, BEFORE | odd]))) == numbers(
        plan(api, companyfacts(Revenues=[NOW, BEFORE]))
    )


def test_ap_t4_usual_revenue_tag_is_missing(api) -> None:
    result = plan(api, companyfacts(**{RC: [NOW, BEFORE], "Assets": [fact(9, None, "2026-09-30")]}))
    assert result.filings == []
    assert numbers(result) == {}
    assert [entry.adsh for entry in result.manual] == [ADSH]


def test_ap_7_the_usual_tag_is_used_when_both_are_there(api) -> None:
    other = [NOW | {"val": 7}, BEFORE | {"val": 6}]
    result = plan(
        api,
        companyfacts(**{REVENUES: other, RC: [NOW, BEFORE]}),
        history=history(api, tag=RC),
    )
    assert result.manual == []
    assert numbers(result)[ADSH, RC, D("2026-09-30"), 1] == 110
    assert all(key[1] != REVENUES for key in numbers(result))


def test_ap_t5_comparative_differs(api) -> None:
    result = plan(api, companyfacts(Revenues=[NOW, BEFORE | {"val": 101}]))
    assert (result.filings, numbers(result)) == ([], {})
    assert [entry.adsh for entry in result.manual] == [ADSH]


@pytest.mark.parametrize(("stored", "manual"), [(390, False), (391, True)])
def test_ap_t10_comparative_of_a_year(api, stored: int, manual: bool) -> None:
    facts = companyfacts(
        Revenues=[fact(400, "2025-10-01", "2026-09-30"), fact(390, "2024-10-01", "2025-09-30")]
    )
    result = plan(
        api,
        facts,
        feed(form="10-K"),
        history=history(api, stored={("2025-09-30", 4): stored}, fye="0930"),
    )
    assert bool(result.manual) is manual
    assert bool(numbers(result)) is not manual


def test_ap_t11_only_the_cohort_of_2026_is_fetched() -> None:
    """A label that is not there has the reason not_fetched for a company outside the cohort."""
    from asfiled import panel

    row = panel_row(panel)
    common = {
        "through": THROUGH,
        "first_known": {},
        "refused": frozenset(),
        "filings": {CIK: [(D("2026-06-30"), D("2026-08-01"))]},
    }
    outside = panel.attach_label(row, panel.Outcomes(**common, fetched=frozenset({1})))
    assert (outside.label, outside.label_reason) == (None, "not_fetched")
    inside = panel.attach_label(row, panel.Outcomes(**common, fetched=frozenset({CIK})))
    assert inside.label is None
    assert inside.label_reason
    assert inside.label_reason != "not_fetched"


def panel_row(panel: Any) -> Any:
    y = tuple(100.0 + i % 4 + i for i in range(12))
    return panel.PanelRow(
        origin=D("2026-07-10"),
        cik=CIK,
        cohort=D("2025-09-30"),
        name="INVENTED CO",
        sector="trade",
        size_group="mid",
        last_quarter_end=D("2026-06-30"),
        target_end=D("2026-09-30"),
        target_fy=2026,
        target_fq=3,
        n_quarters=12,
        scale=4.0,
        last_year=y[-4],
        y=y,
        f1=0.0,
        f2=0.0,
        f3=0.0,
        f4=0.0,
        f5=0.0,
        f6=None,
        f7=None,
        f8=None,
        f9=2.0,
        f10=30.0,
        features_known=D("2026-07-01"),
        label=None,
        label_known=None,
        label_reason="",
    )


def test_ap_t11_cohort_file(api, tmp_path, monkeypatch) -> None:
    folder = tmp_path / "reports"
    folder.mkdir()
    for year, ciks in ((2025, (5, 6)), (2026, (6, 7))):
        rows = "".join(f"{cik},C,7372,technology,mid,1,x\n" for cik in ciks)
        (folder / f"cohort_{year}-09-30.csv").write_text(
            f"cik,name,sic,sector,size_group,revenue,digest\n{rows}", encoding="utf-8"
        )
    monkeypatch.setattr(api, "ROOT", tmp_path)
    assert sorted(api.cohort_ciks(D("2026-09-30"))) == [6, 7]


def test_ap_t6_already_loaded(api) -> None:
    result = plan(api, companyfacts(Revenues=[NOW, BEFORE]), loaded=frozenset({ADSH}))
    assert (result.filings, numbers(result), result.manual) == ([], {}, [])


def test_filing_after_the_information_date_is_left_out(api) -> None:
    late = feed(accepted="2026-12-11T15:00:00.000Z")
    late["filings"]["recent"]["filingDate"] = ["2026-12-11"]
    assert plan(api, companyfacts(Revenues=[NOW, BEFORE]), late).filings == []


def test_ap_t8_year_end_and_copied_fields(api) -> None:
    filing = plan(api, companyfacts(Revenues=[NOW, BEFORE])).filings[0]
    assert filing.fye == "1231"
    assert (filing.sic, filing.countryba, filing.afs, filing.nciks) == (3711, "US", "2-ACC", 1)
    assert (filing.form, filing.filed, filing.period) == (
        "10-Q",
        D("2026-10-30"),
        D("2026-09-30"),
    )


def test_ap_9_period_is_rounded_like_ddate(api) -> None:
    result = plan(
        api,
        companyfacts(
            Revenues=[
                fact(110, "2026-06-28", "2026-10-03"),
                fact(100, "2025-06-29", "2025-09-27"),
            ]
        ),
        feed(report="2026-10-03"),
    )
    assert result.filings[0].period == D("2026-09-30")
    assert {key[2] for key in numbers(result)} == {D("2026-09-30"), D("2025-09-30")}


def test_ap_t9_form_8k(api) -> None:
    """A fact of an 8-K gives no row; the form of the filing counts, not that of the fact."""
    assert plan(api, companyfacts(Revenues=[NOW, BEFORE]), feed(form="8-K")).filings == []
    other = fact(1, "2026-07-01", "2026-09-30", accn="0000000901-26-000099", form="8-K")
    result = plan(api, companyfacts(Revenues=[NOW, BEFORE], NetIncomeLoss=[other]))
    assert {key[0] for key in numbers(result)} == {ADSH}
    stated = [row | {"form": "8-K"} for row in (NOW, BEFORE)]
    assert len(numbers(plan(api, companyfacts(Revenues=stated)))) == 2


def test_ap_5_units_tags_and_taxonomy(api) -> None:
    facts = companyfacts(
        Revenues=[NOW, BEFORE], SalesRevenueGoodsNet=[NOW], Assets=[fact(9, None, "2026-09-30")]
    )
    facts["facts"]["us-gaap"]["Assets"]["units"]["EUR"] = [fact(5, None, "2025-12-31")]
    facts["facts"]["ifrs-full"] = {"Revenue": {"units": {"USD": [NOW]}}}
    facts["facts"]["dei"] = {"Assets": {"units": {"USD": [fact(1, None, "2024-12-31")]}}}
    assert set(numbers(plan(api, facts))) == {
        (ADSH, REVENUES, D("2026-09-30"), 1),
        (ADSH, REVENUES, D("2025-09-30"), 1),
        (ADSH, "Assets", D("2026-09-30"), 0),
    }


# Recorded responses


def expected_rows(
    sub: dict[str, Any], facts: dict[str, Any], revenue_tag: str
) -> dict[tuple, Decimal]:
    """AP-3 to AP-7 in plain loops, over the files as they are."""
    recent = sub["filings"]["recent"]
    forms = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "10-KT/A", "10-QT/A"}
    wanted = {
        adsh
        for adsh, form in zip(recent["accessionNumber"], recent["form"], strict=True)
        if form in forms
    }
    rows = {}
    for tag, body in facts["facts"]["us-gaap"].items():
        if tag not in s.ITEM_TAGS:
            continue
        if s.ITEM_TAGS[tag][0] == "revenue" and tag != revenue_tag:
            continue
        for row in body["units"].get("USD", []):
            if row["accn"] not in wanted:
                continue
            start = D(row["start"]) if "start" in row else None
            end = D(row["end"])
            qtrs = quarters_of(start, end)
            if qtrs <= 4 and (start is None or qtrs > 0):
                rows[row["accn"], tag, nearest_month_end(end), qtrs] = Decimal(str(row["val"]))
    return rows


@pytest.mark.needs_sec_fixture
@pytest.mark.parametrize(
    ("cik", "revenue_tag", "fye", "comparatives"),
    [
        # Microsoft's 10-Q for 2026-09-30 and Apple's 10-K for 2026-09-26.
        (789019, RC, "0630", {("2025-09-30", 1): 77_673_000_000}),
        (320193, RC, "0930", {("2025-09-30", 4): 416_161_000_000}),
    ],
)
def test_ap_t7_recorded_responses(api, cik, revenue_tag, fye, comparatives) -> None:
    folder = FIXTURES / "api_recorded"
    paths = [folder / f"CIK{cik:010d}.{kind}.json" for kind in ("submissions", "companyfacts")]
    if not all(path.exists() for path in paths):
        pytest.skip("not built yet: needs SEC_USER_AGENT")
    sub, facts = (json.loads(Path(p).read_text(encoding="utf-8"), parse_float=Decimal)
                  for p in paths)  # fmt: skip
    expected = expected_rows(sub, facts, revenue_tag)
    result = api.plan_company(
        cik,
        sub,
        facts,
        history(api, tag=revenue_tag, stored=comparatives, fye=fye),
        frozenset(),
        RANKED,
        {},
        THROUGH,
    )
    assert result.manual == []
    assert numbers(result) == expected
    assert len(expected) >= 20
    # Comparatives are included: the periods before the newest one.
    newest = max(key[2] for key in expected)
    assert any(key[2] <= s.month_end(newest, -12) for key in expected)
