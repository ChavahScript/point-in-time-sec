"""Cohorts and checks: CO-T1 to CO-T4, CK-T2 to CK-T7 (SPEC 17 and 18)."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import re
from decimal import Decimal

import psycopg
import pytest
import spec_support as s
from spec_support import ROOT, D, adsh_of, doc

pytestmark = pytest.mark.m2_7

S_DATE = D("2016-09-30")
FIRST = D("2013-03-31")  # 14 quarters to 2016-06-30; the last 12 start with 2013-09-30
MILLION = 1_000_000
GOOD = [30 * MILLION] * 14


@pytest.fixture
def days(load_fixtures):
    return load_fixtures()


def cohort(db, day: dt.date = S_DATE, size: int = 300) -> list[tuple]:
    return db.execute(
        "select cik, sector, size_group, revenue, digest from report.cohort(%s, %s)", (day, size)
    ).fetchall()


def failed(db, day: dt.date = S_DATE) -> dict[int, str | None]:
    return dict(
        db.execute("select cik, failed from report.cohort_candidates(%s)", (day,)).fetchall()
    )


def rule(text: str | None) -> str | None:
    """`CO-5`, however the rule is written."""
    found = re.search(r"co[-_ ]?(\d)", (text or "").lower())
    return f"CO-{found.group(1)}" if found else text


DIGESTS = {
    878927: "b375dbd4b5c4807b",
    796343: "a2d24d6ee62debfe",
    789019: "2338f46dab15eb6a",
    1668397: "823012712dea1cf6",
    9092: "b9804427a5105917",
}


@pytest.mark.parametrize(("cik", "start"), DIGESTS.items())
def test_co_t1_digest(db, cik: int, start: str) -> None:
    found = db.execute("select report.cohort_digest(%s)", (cik,)).fetchone()[0]
    assert found.startswith(start)
    assert found == hashlib.sha256(f"{cik:010d}:as-filed-cohort-v1".encode()).hexdigest()


def test_co_t2_two_of_three(days) -> None:
    small = [20 * MILLION] * 14  # 80 million over four quarters
    docs = [
        *s.revenue_history(11, GOOD, FIRST),
        *s.revenue_history(12, GOOD, FIRST),
        *s.revenue_history(13, small, FIRST),
    ]
    s.store(days, docs)
    rows = cohort(days)
    digests = {c: hashlib.sha256(f"{c:010d}:as-filed-cohort-v1".encode()).hexdigest() for c in
               (11, 12)}  # fmt: skip
    assert [row[0] for row in rows] == sorted(digests, key=digests.get)
    assert [row[4] for row in rows] == sorted(digests.values())
    assert {row[3] for row in rows} == {Decimal(120 * MILLION)}
    assert rule(failed(days)[13]) == "CO-5"
    counts = days.execute(
        "select outcome, companies from report.cohort_counts(%s)", (S_DATE,)
    ).fetchall()
    assert sum(n for outcome, n in counts if rule(outcome) == "CO-5") == 1
    assert [row[0] for row in cohort(days, size=1)] == [rows[0][0]]


def test_co_t3_a_later_filing_changes_nothing(days) -> None:
    docs = [*s.revenue_history(11, GOOD, FIRST), *s.revenue_history(12, GOOD, FIRST)]
    s.store(days, docs)
    before = cohort(days)
    assert len(before) == 2
    later = doc(
        adsh_of(11, 99),
        11,
        "10-KT",
        "2016-09-30",
        "2016-11-30 16:05",
        (s.REVENUES, "2016-09-30", 3, 1),
        fye="0930",
        sic=2834,
    )
    s.store(days, [*docs, later])
    assert cohort(days) == before
    assert 11 not in {row[0] for row in cohort(days, D("2016-12-31"))}


@pytest.mark.parametrize(
    ("docs", "expected"),
    [
        pytest.param(s.revenue_history(11, GOOD, FIRST), None, id="eligible"),
        pytest.param(
            [d for d in s.revenue_history(11, GOOD, FIRST) if d.form == "10-Q"],
            "CO-1",
            id="no 10-K",
        ),
        pytest.param(s.revenue_history(11, GOOD[:10], D("2014-03-31")), "CO-4", id="ten quarters"),
        pytest.param(s.revenue_history(11, GOOD[:13], FIRST), "CO-4", id="last quarter too old"),
        pytest.param(
            s.revenue_history(11, [*GOOD[:8], 0, *GOOD[9:]], FIRST), "CO-5", id="a zero quarter"
        ),
        pytest.param(s.revenue_history(11, GOOD, FIRST, nciks=2), "CO-6", id="two registrants"),
    ],
)
def test_co_rules(days, docs: list[s.Doc], expected: str | None) -> None:
    """The first failing rule; a filing date on a closed day moves by one day only."""
    s.store(days, docs)
    found = failed(days)
    if expected is None:
        assert found == {11: None}
        assert len(cohort(days)) == 1
    else:
        assert rule(found[11]) == expected
        assert cohort(days) == []


def test_co_3_refused_quarter(days) -> None:
    """A 10-K/A changes the year 2015 alone: its Q4 is refused, inside the last 12 quarters."""
    docs = [
        *s.revenue_history(11, [30 * MILLION] * 14, D("2013-03-31")),
        doc(
            adsh_of(11, 99),
            11,
            "10-K/A",
            "2015-12-31",
            "2016-05-20 16:05",
            (s.REVENUES, "2015-12-31", 4, 121 * MILLION),
        ),
    ]
    s.store(days, docs)
    assert s.quarter_by_label(days, S_DATE, 11, 2015, 4).reason == "basis_unknown"
    assert rule(failed(days)[11]) == "CO-3"


def test_size_groups_are_terciles(days) -> None:
    docs = []
    for i in range(9):
        docs += s.revenue_history(20 + i, [(30 + i) * MILLION] * 14, FIRST)
    s.store(days, docs)
    groups = {row[0]: row[2] for row in cohort(days)}
    assert [groups[20 + i] for i in range(9)] == ["small"] * 3 + ["mid"] * 3 + ["large"] * 3


SECTORS = {
    2834: "health",
    3571: "technology",
    7372: "technology",
    1311: "mining_construction",
    2080: "manufacturing_nondurable",
    3711: "manufacturing_durable",
    4213: "transport_utilities",
    5411: "trade",
    7011: "services_other",
    8731: "health",
}
EDGES = {
    2833: "health", 2836: "health", 2837: "manufacturing_nondurable",
    2832: "manufacturing_nondurable", 3841: "health", 3851: "health",
    3852: "manufacturing_durable", 8000: "health", 8099: "health", 8100: "services_other",
    3570: "technology", 3579: "technology", 3660: "technology", 3699: "technology",
    3700: "manufacturing_durable", 7370: "technology", 7379: "technology",
    7380: "services_other", 1000: "mining_construction", 1799: "mining_construction",
    1800: "services_other", 2000: "manufacturing_nondurable", 3199: "manufacturing_nondurable",
    3200: "manufacturing_durable", 3999: "manufacturing_durable", 4000: "transport_utilities",
    4999: "transport_utilities", 5000: "trade", 5999: "trade", 100: "services_other",
    8732: "services_other",
}  # fmt: skip


@pytest.mark.parametrize(("sic", "sector"), [*SECTORS.items(), *EDGES.items()])
def test_co_t4_sectors(db, sic: int, sector: str) -> None:
    assert db.execute("select report.sector(%s)", (sic,)).fetchone()[0] == sector


# Checks


def test_ck_t2_balance_sheets(scratch, monkeypatch, tmp_path, capsys) -> None:
    """100 and 100 tie, 100 and 99 miss by 1; in millions, so that a miss is above one dollar."""
    from asfiled import checks, cli

    assert cli.main(["db", "migrate"]) == 0
    tie, miss = adsh_of(31, 1), adsh_of(32, 1)
    with psycopg.connect(scratch.dsn) as conn:
        s.insert(
            conn,
            [
                doc(tie, 31, "10-Q", "2020-03-31", "2020-05-08 09:00",
                    ("Assets", "2020-03-31", 0, 100 * MILLION),
                    ("LiabilitiesAndStockholdersEquity", "2020-03-31", 0, 100 * MILLION)),
                doc(miss, 32, "10-Q", "2020-03-31", "2020-05-08 09:00",
                    ("Assets", "2020-03-31", 0, 100 * MILLION),
                    ("LiabilitiesAndStockholdersEquity", "2020-03-31", 0, 99 * MILLION)),
            ],
        )  # fmt: skip
        s.refresh(conn)
    monkeypatch.setattr(checks, "REPORTS", tmp_path)
    before = data_of(scratch.dsn)
    assert cli.main(["check", "identity"]) in (0, 1)
    text = (tmp_path / "identity.csv").read_text(encoding="utf-8") + capsys.readouterr().out
    assert miss in text
    assert tie not in text
    assert re.search(r"\b50(\.0+)?\b|\b1\D+2\b", text), "the share of balance sheets that tie"
    assert data_of(scratch.dsn) == before, "CK-9: a check never changes data"


def data_of(dsn: str) -> list[tuple]:
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            "select f.adsh, n.tag, n.value from raw.filing f join raw.num n using (filing_id)"
            " order by 1, 2"
        ).fetchall()


@pytest.mark.parametrize(
    ("utc", "new_york"),
    [
        ("2026-10-28T12:57:35.000Z", "2026-10-28 08:57:35"),
        ("2026-11-04T21:06:01.000Z", "2026-11-04 16:06:01"),
        ("2026-02-04T13:35:12.000Z", "2026-02-04 08:35:12"),
    ],
)
def test_ck_t3_new_york(utc: str, new_york: str) -> None:
    from asfiled.api import new_york as convert

    assert convert(utc) == dt.datetime.fromisoformat(new_york)


@pytest.mark.parametrize(
    ("index_time", "file_time", "agree"),
    [
        ("21:16:46", "21:17:00", True),
        ("21:16:46", "21:16:00", False),
        ("17:51:39", "17:52:00", True),
        ("18:50:18", "18:50:00", True),
    ],
)
def test_ck_t4_rounded_minute(index_time: str, file_time: str, agree: bool) -> None:
    from asfiled.checks import to_minute

    day = "2009-06-25"
    found = to_minute(dt.datetime.fromisoformat(f"{day} {index_time}"))
    assert (found == dt.datetime.fromisoformat(f"{day} {file_time}")) is agree


STORED = ("revenue", "0000000001-20-000001", s.REVENUES, D("2020-03-31"), 1, Decimal(5))
FACT = {"accn": STORED[1], "start": "2020-01-01", "end": "2020-03-31", "val": 5}


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ([FACT], "equal"),
        ([], "only_fsds"),
        ([FACT | {"val": 6}], "value"),
        ([FACT | {"start": "2020-04-01", "end": "2020-06-30"}], "period"),
    ],
)
def test_ck_t5_two_feeds(facts: list[dict], expected: str) -> None:
    from asfiled.checks import compare_value

    assert compare_value(STORED, facts)[0] == expected


def test_ck_t6_open_day_without_a_filing() -> None:
    from asfiled.checks import compare_days

    wednesday = D("2025-03-12")
    assert wednesday.isoweekday() == 3
    filings = {
        day: 1
        for i in range(90)
        if (day := D("2025-01-01") + dt.timedelta(days=i)).isoweekday() <= 5
    }
    closed = {D(d): "" for d in ["2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17"]}
    for day in closed:
        del filings[day]
    quiet = compare_days(closed, filings, ["2025q1"])
    assert wednesday not in {row[0] for row in quiet}
    del filings[wednesday]
    found = compare_days(closed, filings, ["2025q1"])
    assert [row for row in found if row not in quiet] != []
    assert {row[0] for row in found if row not in quiet} == {wednesday}


REPORTS = ("counts", "identity", "tz", "feed2", "tags", "days", "quarters", "cohort_counts")


@pytest.mark.parametrize("name", REPORTS)
def test_ck_t7_reports(name: str) -> None:
    """Each file exists and carries the git commit that made it."""
    path = ROOT / "reports" / f"{name}.csv"
    assert path.exists(), f"reports/{name}.csv does not exist yet"
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    assert len(rows) > 1
    header = rows[0]
    columns = [i for i, text in enumerate(header) if "commit" in text.lower()]
    assert columns, f"reports/{name}.csv has no commit column: {header}"
    assert all(re.fullmatch(r"[0-9a-f]{7,40}", row[columns[0]]) for row in rows[1:])
