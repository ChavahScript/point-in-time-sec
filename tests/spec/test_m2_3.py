"""Known-at rule and as_of: KA-T1 to KA-T13, AO-T1 to AO-T14 (SPEC 7 and 8)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import psycopg
import pytest
import spec_support as s
from spec_support import ADBE, MSFT, REVENUES, D, adsh_of, doc, million

pytestmark = pytest.mark.m2_3

KNOWN = [
    pytest.param("2009-05-07 17:17", "2009-05-07", "2009-05-07", id="KA-T1"),
    pytest.param("2009-06-25 21:17", "2009-06-26", "2009-06-26", id="KA-T2"),
    pytest.param("2009-05-01 18:50", "2009-05-04", "2009-05-04", id="KA-T3"),
    pytest.param("2009-04-28 17:52", "2009-04-29", "2009-04-29", id="KA-T4"),
    pytest.param("2009-05-05 17:15", "2009-05-05", "2009-05-05", id="KA-T5"),
    pytest.param("2026-07-02 18:00", "2026-07-02", "2026-07-06", id="KA-T6"),
    pytest.param("2027-01-15 18:00", "2027-01-15", "2027-01-19", id="KA-T7"),
    pytest.param("2026-11-04 17:29", "2026-11-04", "2026-11-04", id="KA-T8"),
    pytest.param("2026-11-04 17:30", "2026-11-04", "2026-11-05", id="KA-T9"),
    pytest.param("2026-11-06 17:31", "2026-11-06", "2026-11-09", id="KA-T10"),
    pytest.param("2026-11-04 09:00", "2026-11-02", "2026-11-04", id="KA-T11"),
]


@pytest.fixture
def days(load_fixtures) -> psycopg.Connection:
    """The test database with the closed days of the fixture and no filing."""
    return load_fixtures()


def known(db: psycopg.Connection, accepted: str | None, filed: str | None) -> dt.date | None:
    return db.execute(
        "select core.known_date(%s::timestamp, %s::date)", (accepted, filed)
    ).fetchone()[0]


@pytest.mark.parametrize(("accepted", "filed", "expected"), KNOWN)
def test_ka_t1_to_t11(days, accepted: str, filed: str, expected: str) -> None:
    assert known(days, accepted, filed) == D(expected)


def test_ka_t12_null_arguments(days) -> None:
    assert known(days, None, "2026-11-04") is None
    assert known(days, "2026-11-04 09:00", None) is None
    assert known(days, None, None) is None


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("2026-07-02", "2026-07-06"),
        ("2026-07-03", "2026-07-06"),
        ("2026-11-06", "2026-11-09"),
        ("2027-01-15", "2027-01-19"),
    ],
)
def test_ka_t13_next_open_day(days, day: str, expected: str) -> None:
    found = days.execute("select core.next_open_day(%s::date)", (day,)).fetchone()[0]
    assert found == D(expected)


def test_ka_4_seconds_before_the_cut_off(days) -> None:
    assert known(days, "2026-11-04 17:29:59", "2026-11-04") == D("2026-11-04")
    assert known(days, "2026-11-04 17:30:00", "2026-11-04") == D("2026-11-05")


def test_ka_2_accepted_on_a_day_that_is_not_open(days) -> None:
    assert known(days, "2026-07-03 09:00", "2026-07-03") == D("2026-07-06")
    assert known(days, "2026-11-07 09:00", "2026-11-07") == D("2026-11-09")


def test_ka_3_filing_date_later_than_the_candidate(days) -> None:
    assert known(days, "2026-11-04 09:00", "2026-11-10") == D("2026-11-10")


def test_ka_5_reads_only_its_arguments_and_the_closed_days(days) -> None:
    days.execute("delete from ref.closed_day where day = '2026-07-03'")
    assert known(days, "2026-07-02 18:00", "2026-07-02") == D("2026-07-03")


@pytest.mark.needs_sec_fixture
def test_ao_t1_versions_of_the_real_fixture(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")
    rows = db.execute("select item, count(*) from core.fact_version group by item").fetchall()
    assert dict(rows) == {
        "capex": 35,
        "cash": 68,
        "cost_of_revenue": 19,
        "inventory": 14,
        "liabilities_and_equity": 32,
        "net_income": 39,
        "operating_cash_flow": 35,
        "operating_income": 32,
        "receivables": 22,
        "revenue": 37,
        "stockholders_equity": 34,
        "total_assets": 32,
    }
    assert sum(count for _, count in rows) == 399


@pytest.mark.needs_sec_fixture
def test_spec_15_filings_without_revenue_and_balance_sheets(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")
    missing = db.execute(
        "select f.name from raw.filing f where not exists (select 1 from core.fact_version v"
        " where v.filing_id = f.filing_id and v.item = 'revenue') order by 1"
    ).fetchall()
    assert len(missing) == 2
    assert "FREEPORT" in missing[0][0].upper()
    assert "XEROX" in missing[1][0].upper()
    pairs = db.execute(
        "select a.value, l.value from core.fact_version a join core.fact_version l"
        " on l.filing_id = a.filing_id and l.ddate = a.ddate and l.qtrs = a.qtrs"
        " where a.item = 'total_assets' and l.item = 'liabilities_and_equity'"
    ).fetchall()
    assert len(pairs) == 32
    assert all(a == b for a, b in pairs)


def revenue(db, t: str, cik: int, ddate: str, qtrs: int) -> Decimal | None:
    answer = s.as_of(db, D(t), [cik]).get((cik, "revenue", D(ddate), qtrs))
    return None if answer is None else answer[0]


@pytest.mark.needs_sec_fixture
def test_ao_t2_tag_rank(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")
    assert revenue(db, "2009-12-31", ADBE, "2009-05-31", 1) == 704_673_000
    assert revenue(db, "2009-12-31", ADBE, "2009-05-31", 2) == 1_491_063_000
    assert revenue(db, "2009-12-31", 38074, "2009-03-31", 4) == 3_922_782_000


@pytest.mark.needs_sec_fixture
def test_ao_t3_adobe_the_evening_and_the_day_after(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")

    def rows(t: str) -> list:
        return [k for k in s.as_of(db, D(t), [ADBE]) if k[2] == D("2009-05-31")]

    assert len(rows("2009-06-25")) == 0
    assert len(rows("2009-06-26")) == 15
    assert len(s.as_of(db, D("2009-06-26"), [ADBE])) == 32


@pytest.mark.needs_sec_fixture
def test_ao_t4_western_union(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")
    assert s.as_of(db, D("2009-05-03"), [1365135]) == {}
    assert revenue(db, "2009-05-04", 1365135, "2009-03-31", 1) == 1_201_200_000


def test_ao_t5_value_since_of_a_repeat(load_fixtures) -> None:
    db = load_fixtures("toy_a")
    answer = s.as_of(db, D("2020-05-07"), [1])[1, "operating_cash_flow", D("2019-03-31"), 1]
    assert answer == (
        Decimal(10),
        "0000000001-19-000005",
        D("2020-05-07"),
        D("2019-05-06"),
        D("2019-05-06"),
        2,
    )


@pytest.mark.parametrize(
    ("t", "expected"),
    [
        ("2016-10-19", None),
        ("2016-10-20", (20453, "2016-10-20", "2016-10-20", "2016-10-20", 1)),
        ("2017-10-25", (20453, "2016-10-20", "2016-10-20", "2016-10-20", 1)),
        ("2017-10-26", (21928, "2017-10-26", "2017-10-26", "2016-10-20", 2)),
        ("2018-08-03", (21928, "2017-10-26", "2017-10-26", "2016-10-20", 2)),
    ],
)
def test_ao_t6_microsoft(load_fixtures, t: str, expected: tuple | None) -> None:
    db = load_fixtures("msft_fy2017")
    answer = s.as_of(db, D(t), [MSFT]).get((MSFT, "revenue", D("2016-09-30"), 1))
    if expected is None:
        assert answer is None
        return
    value, known_on, since, first, n = expected
    assert (answer[0], *answer[2:]) == (million(value), D(known_on), D(since), D(first), n)


def test_ao_t7_tag_change_and_restated_year(load_fixtures) -> None:
    db = load_fixtures("msft_fy2017")
    assert revenue(db, "2018-08-02", MSFT, "2017-06-30", 4) == million(89950)
    assert revenue(db, "2018-08-03", MSFT, "2017-06-30", 4) == million(96571)


@pytest.mark.needs_sec_fixture
def test_ao_t8_first_energy(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")
    assert revenue(db, "2009-05-07", 1031296, "2009-03-31", 1) == 3_334_000_000


def one(value: int | str) -> tuple[str, str, int, int | str]:
    return (REVENUES, "2020-03-31", 1, value)


KEY = (7, "revenue", D("2020-03-31"), 1)


def filed(number: int, accepted: str, value: int | str, **other) -> s.Doc:
    return doc(adsh_of(7, number), 7, "10-Q", "2020-03-31", accepted, one(value), **other)


def test_ao_t9_later_acceptance_wins(days) -> None:
    s.store(days, [filed(2, "2020-05-08 09:00", 1), filed(1, "2020-05-08 15:00", 2)])
    answer = s.as_of(days, D("2020-05-08"), [7])[KEY]
    assert answer[0] == 2
    assert answer[1] == adsh_of(7, 1)


def test_ao_t10_larger_accession_number_wins(days) -> None:
    s.store(days, [filed(2, "2020-05-08 09:00", 2), filed(1, "2020-05-08 09:00", 1)])
    assert s.as_of(days, D("2020-05-08"), [7])[KEY][0] == 2


def test_ao_t9_known_date_goes_before_acceptance(days) -> None:
    """Versions are ordered by known_date first: the earlier filing has a later filing date."""
    s.store(
        days,
        [
            filed(1, "2020-05-08 09:00", 1, filed=D("2020-05-20")),
            filed(2, "2020-05-11 09:00", 2),
        ],
    )
    assert s.as_of(days, D("2020-05-19"), [7])[KEY][0] == 2
    assert s.as_of(days, D("2020-05-20"), [7])[KEY][0] == 1


def test_ao_t11_run_of_equal_values(days) -> None:
    s.store(
        days,
        [
            filed(1, "2020-05-08 09:00", 100),
            filed(2, "2020-06-08 09:00", 98),
            filed(3, "2020-07-08 09:00", 100),
        ],
    )
    assert s.as_of(days, D("2020-07-31"), [7])[KEY] == (
        Decimal(100),
        adsh_of(7, 3),
        D("2020-07-08"),
        D("2020-07-08"),
        D("2020-05-08"),
        3,
    )


def test_ao_t12_numerically_equal(days) -> None:
    s.store(days, [filed(1, "2020-05-08 09:00", "100"), filed(2, "2020-06-08 09:00", "100.0000")])
    answer = s.as_of(days, D("2020-06-08"), [7])[KEY]
    assert answer[2:] == (D("2020-06-08"), D("2020-05-08"), D("2020-05-08"), 2)


def test_ao_5_run_inside_a_longer_history(days) -> None:
    values = [100, 98, 98, 100, 98, 98, 98]
    s.store(
        days,
        [filed(i, f"2020-{5 + i:02d}-04 09:00", value) for i, value in enumerate(values)],
    )
    answer = s.as_of(days, D("2020-11-30"), [7])[KEY]
    assert answer[2:] == (D("2020-11-04"), D("2020-09-04"), D("2020-05-04"), 7)
    answer = s.as_of(days, D("2020-07-31"), [7])[KEY]
    assert answer[2:] == (D("2020-07-06"), D("2020-06-04"), D("2020-05-04"), 3)


def test_ao_t13_array_of_companies(load_fixtures) -> None:
    db = load_fixtures(*s.TOY_FIXTURES)
    t = D("2026-01-15")
    both = s.as_of(db, t, [MSFT, ADBE])
    assert both == s.as_of(db, t, [MSFT]) | s.as_of(db, t, [ADBE])
    assert s.as_of(db, t, [MSFT, MSFT]) == s.as_of(db, t, [MSFT])
    everything = s.as_of(db, t, s.all_ciks(db))
    assert both == {k: v for k, v in everything.items() if k[0] in (MSFT, ADBE)}
    assert s.as_of(db, t, []) == {}
    assert s.as_of(db, t, None) == {}
    assert s.as_of(db, None, [MSFT]) == {}


def test_ao_t14_filing_date_before_acceptance(days) -> None:
    s.store(
        days,
        [
            doc(
                adsh_of(7, 1),
                7,
                "10-Q",
                "2026-09-30",
                "2026-11-04 09:00",
                (REVENUES, "2026-09-30", 1, 5),
                filed=D("2026-11-02"),
            )
        ],
    )
    assert s.as_of(days, D("2026-11-03"), [7]) == {}
    assert len(s.as_of(days, D("2026-11-04"), [7])) == 1


def test_it_1_tag_is_chosen_inside_one_filing(days) -> None:
    s.store(
        days,
        [
            doc(
                adsh_of(7, 1),
                7,
                "10-Q",
                "2020-03-31",
                "2020-05-08 09:00",
                (REVENUES, "2020-03-31", 1, 10),
                (s.SALES, "2020-03-31", 1, 9),
                (s.SALES, "2020-03-31", 2, 19),
            ),
            doc(
                adsh_of(7, 2),
                7,
                "10-Q",
                "2020-06-30",
                "2020-08-07 09:00",
                (s.RC, "2020-03-31", 1, 8),
                (s.RC_INCL, "2020-03-31", 1, 7),
            ),
        ],
    )
    first = s.as_of(days, D("2020-05-08"), [7])
    assert first[KEY][0] == 10
    assert first[7, "revenue", D("2020-03-31"), 2][0] == 19
    assert s.as_of(days, D("2020-08-07"), [7])[KEY][0] == 8


def test_dm_4_unique_index(days) -> None:
    rows = days.execute(
        "select indexdef from pg_indexes where schemaname = 'core' and tablename = 'fact_version'"
    ).fetchall()
    wanted = "(cik, item, ddate, qtrs, known_date, accepted, adsh)"
    assert any("UNIQUE" in row[0] and wanted in row[0] for row in rows)


@pytest.mark.parametrize("function", ["as_of", "quarters", "ttm"])
def test_ao_8_function_is_not_strict_and_not_volatile(days, function: str) -> None:
    strict, volatile = days.execute(
        "select p.proisstrict, p.provolatile from pg_proc p join pg_namespace n"
        " on n.oid = p.pronamespace where n.nspname = 'core' and p.proname = %s",
        (function,),
    ).fetchone()
    assert not strict
    assert volatile != "v"
