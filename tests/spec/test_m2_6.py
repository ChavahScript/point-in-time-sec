"""Quarters and trailing twelve months: QT-T1 to QT-T13, TT-T1 to TT-T3 (SPEC 9 to 11).

P8 and P9 are in tests/core/test_properties.py.
"""

from __future__ import annotations

from decimal import Decimal

import psycopg
import pytest
import spec_support as s
from spec_support import ADBE, MSFT, RC, REVENUES, TOY_A, D, Q, adsh_of, doc, million

pytestmark = pytest.mark.m2_6

fixture_names = pytest.mark.parametrize(
    "name",
    [
        pytest.param(name, marks=[pytest.mark.needs_sec_fixture] if name == "fsds_2009q2" else [])
        for name in s.ALL_FIXTURES
    ],
)


@pytest.fixture
def days(load_fixtures) -> psycopg.Connection:
    """The test database with the closed days of the fixture and no filing."""
    return load_fixtures()


# Fiscal calendar


@pytest.mark.parametrize(
    ("fye", "ddate", "fy", "fq"),
    [
        ("1231", "2019-03-31", 2019, 1),
        ("1231", "2019-12-31", 2019, 4),
        ("1231", "2019-08-31", None, None),
        ("0630", "2016-09-30", 2017, 1),
        ("0630", "2017-03-31", 2017, 3),
        ("1130", "2025-08-31", 2025, 3),
        ("1130", "2025-11-30", 2025, 4),
        ("0131", "2019-04-30", 2020, 1),
        ("0131", "2020-01-31", 2020, 4),
        ("0930", "2026-12-31", 2027, 1),
        ("0228", "2024-02-29", 2024, 4),
    ],
)
def test_qt_t1_calendar(days, fye: str, ddate: str, fy: int | None, fq: int | None) -> None:
    """Each row of SPEC 9, read off a quarter of a flow item (qtrs 4 makes a Q4 visible)."""
    qtrs = 4 if fq == 4 else 1
    accepted = f"{s.month_end(D(ddate), 1)} 09:00"
    s.store(
        days,
        [doc(adsh_of(8, 1), 8, "10-Q", ddate, accepted, (REVENUES, ddate, qtrs, 5), fye=fye)],
    )
    rows = s.quarters(days, D("2027-12-31"), [8])
    assert list(rows) == [(8, "revenue", D(ddate))]
    row = rows[8, "revenue", D(ddate)]
    assert (row.fy, row.fq) == (fy, fq)
    if fq is None:
        assert row == Q(8, "revenue", None, None, D(ddate), None, None, None, False, "off_calendar")
    elif fq == 4:
        assert row.reason == "missing_ytd"
    else:
        assert (row.value, row.reason) == (5, None)


def test_fc_1_most_recent_known_filing_that_has_a_year_end(days) -> None:
    s.store(
        days,
        [
            doc(
                adsh_of(8, 1),
                8,
                "10-Q",
                "2019-03-31",
                "2019-05-06 09:00",
                (REVENUES, "2019-03-31", 1, 5),
            ),
            doc(
                adsh_of(8, 2),
                8,
                "10-Q",
                "2019-06-30",
                "2019-08-06 09:00",
                (REVENUES, "2019-06-30", 1, 6),
                fye=None,
            ),
        ],
    )
    rows = s.quarters(days, D("2019-12-31"), [8])
    assert {(q.fy, q.fq, q.value) for q in rows.values()} == {(2019, 1, 5), (2019, 2, 6)}


@pytest.mark.parametrize("fye", ["0000", "1301", "XX31"])
def test_fc_1_a_year_end_without_a_month_counts_as_none(days, fye: str) -> None:
    first = doc(
        adsh_of(8, 1), 8, "10-Q", "2019-03-31", "2019-05-06 09:00", (REVENUES, "2019-03-31", 1, 5)
    )
    second = doc(
        adsh_of(8, 2),
        8,
        "10-Q",
        "2019-06-30",
        "2019-08-06 09:00",
        (REVENUES, "2019-06-30", 1, 6),
        fye=fye,
    )
    s.store(days, [second])
    alone = s.quarters(days, D("2019-12-31"), [8])[8, "revenue", D("2019-06-30")]
    assert (alone.value, alone.reason) == (None, "no_fye")
    s.store(days, [first, second])
    rows = s.quarters(days, D("2019-12-31"), [8])
    assert {(q.fq, q.value, q.reason) for q in rows.values()} == {(1, 5, None), (2, 6, None)}


def test_fc_4_no_year_end(days) -> None:
    s.store(
        days,
        [
            doc(
                adsh_of(8, 1),
                8,
                "10-Q",
                "2019-03-31",
                "2019-05-06 09:00",
                (REVENUES, "2019-03-31", 1, 5),
                fye=None,
            )
        ],
    )
    row = s.quarters(days, D("2019-12-31"), [8])[8, "revenue", D("2019-03-31")]
    assert row == Q(8, "revenue", None, None, D("2019-03-31"), None, None, None, False, "no_fye")


def two_year_ends(first_period: str, form: str = "10-Q", fye: str = "0930") -> list[s.Doc]:
    """An old filing (year end December) and a new one whose period is 2021-03-31."""
    return [
        doc(
            adsh_of(8, 1),
            8,
            "10-Q",
            first_period,
            f"{s.month_end(D(first_period), 1)} 09:00",
            (REVENUES, first_period, 1, 5),
        ),
        doc(
            adsh_of(8, 2),
            8,
            form,
            "2021-03-31",
            "2021-05-06 09:00",
            (REVENUES, "2021-03-31", 1, 6),
            fye=fye,
        ),
    ]


def test_fc_4_year_end_change_inside_24_months(days) -> None:
    """24 months before 2021-03-31 is 2019-03-31: later periods count, that one does not."""
    s.store(days, two_year_ends("2019-06-30"))
    assert {q.reason for q in s.quarters(days, D("2021-12-31"), [8]).values()} == {"fye_changed"}
    s.store(days, two_year_ends("2019-03-31"))
    rows = s.quarters(days, D("2021-12-31"), [8])
    assert {q.reason for q in rows.values()} == {None}
    assert rows[8, "revenue", D("2021-03-31")].fq == 2


@pytest.mark.parametrize("form", ["10-KT", "10-QT", "10-KT/A", "10-QT/A"])
def test_fc_4_transition_report(days, form: str) -> None:
    s.store(days, two_year_ends("2020-09-30", form=form, fye="1231"))
    assert {q.reason for q in s.quarters(days, D("2021-12-31"), [8]).values()} == {"fye_changed"}
    assert {q.reason for q in s.quarters(days, D("2021-05-05"), [8]).values()} == {None}


def test_fc_4_priority(days) -> None:
    """fye_changed comes before off_calendar."""
    s.store(days, two_year_ends("2020-08-31"))
    assert {q.reason for q in s.quarters(days, D("2021-12-31"), [8]).values()} == {"fye_changed"}


# Discrete quarters


def test_qt_t2_toy_a(load_fixtures) -> None:
    db = load_fixtures("toy_a")
    table = {
        "2019-08-05": ([100], [10]),
        "2019-08-06": ([100, 110], [10, 15]),
        "2019-11-11": ([100, 110], [10, 15]),
        "2019-11-12": ([100, 110, 120], [10, 15, 20]),
        "2020-02-19": ([100, 110, 120], [10, 15, 20]),
        "2020-02-20": ([100, 110, 120, 140], [10, 15, 20, 25]),
        "2020-05-07": ([98, 110, 120, 140, 90], [10, 15, 20, 25, 8]),
        "2020-06-15": ([98, 110, 120, None, 90], [10, 15, 20, 25, 8]),
    }
    ends = [D(d) for d in ["2019-03-31", "2019-06-30", "2019-09-30", "2019-12-31", "2020-03-31"]]
    for t, (revenue, cash) in table.items():
        rows = s.quarters(db, D(t), [TOY_A])
        for item, expected in (("revenue", revenue), ("operating_cash_flow", cash)):
            found = {end: rows[TOY_A, item, end] for end in ends if (TOY_A, item, end) in rows}
            assert {end: q.value for end, q in found.items()} == dict(
                zip(ends, expected, strict=False)
            ), (t, item)
            for number, end in enumerate(found):
                assert (found[end].fy, found[end].fq) == (2019 + number // 4, number % 4 + 1)
        assert len(rows) == len(revenue) + len(cash)
    last = s.quarters(db, D("2020-06-15"), [TOY_A])
    assert last[TOY_A, "revenue", D("2019-12-31")] == Q(
        TOY_A,
        "revenue",
        2019,
        4,
        D("2019-12-31"),
        None,
        "fy_minus_ytd3",
        D("2020-06-15"),
        False,
        "basis_unknown",
    )
    methods = {q.ddate: q.method for q in last.values() if q.item == "operating_cash_flow"}
    assert methods == {
        D("2019-03-31"): "reported",
        D("2019-06-30"): "ytd_diff",
        D("2019-09-30"): "ytd_diff",
        D("2019-12-31"): "fy_minus_ytd3",
        D("2020-03-31"): "reported",
    }


def test_qt_t3_refused_calendars(load_fixtures) -> None:
    db = load_fixtures("toy_cal")
    t = D("2020-12-31")
    two = s.quarters(db, t, [2])
    assert two == {
        (2, "revenue", D("2019-04-30")): Q(
            2, "revenue", 2020, 1, D("2019-04-30"), Decimal(50), "reported", D("2019-06-06"),
            False, None,
        ),
        (2, "revenue", D("2020-01-31")): Q(
            2, "revenue", 2020, 4, D("2020-01-31"), None, "fy_minus_ytd3", D("2020-03-20"),
            False, "missing_ytd",
        ),
    }  # fmt: skip
    three = s.quarters(db, t, [3])
    assert {k[2]: (q.value, q.fq, q.reason) for k, q in three.items()} == {
        D("2019-03-31"): (12, 1, None),
        D("2019-06-30"): (12, 2, None),
        D("2019-08-31"): (None, None, "off_calendar"),
    }
    four = s.quarters(db, t, [4])
    assert four == {
        (4, "revenue", end): Q(
            4, "revenue", None, None, end, None, None, None, False, "fye_changed"
        )
        for end in (D("2020-06-30"), D("2020-09-30"))
    }


def test_qt_t4_microsoft(load_fixtures) -> None:
    db = load_fixtures("msft_fy2017")
    table = [
        ("2017-08-02", 2016, 20614, "2017-08-02", False, None),
        ("2018-02-15", 2017, 23317, "2017-08-02", False, None),
        ("2018-05-15", 2017, 23317, "2017-08-02", True, None),
        ("2018-08-02", 2017, 23317, "2017-08-02", True, None),
        ("2018-08-03", 2017, 25605, "2018-08-03", False, None),
        ("2018-08-03", 2018, 30085, "2018-08-03", False, None),
        ("2018-08-03", 2016, None, "2018-08-03", False, "basis_unknown"),
    ]
    for t, fy, value, since, mixed, reason in table:
        row = s.quarter_by_label(db, D(t), MSFT, fy, 4)
        assert row is not None, (t, fy)
        assert row == Q(
            MSFT,
            "revenue",
            fy,
            4,
            D(f"{fy}-06-30"),
            million(value),
            "fy_minus_ytd3",
            D(since),
            mixed,
            reason,
        ), (t, fy)


@pytest.mark.parametrize(
    ("t", "fy", "expected"),
    [
        ("2025-01-12", 2024, None),
        ("2025-01-13", 2024, 5606),
        ("2026-01-14", 2025, None),
        ("2026-01-15", 2025, 6194),
        ("2026-01-15", 2024, 5606),
        ("2025-12-31", 2024, 5606),
    ],
)
def test_qt_t5_adobe(load_fixtures, t: str, fy: int, expected: int | None) -> None:
    db = load_fixtures("adbe_fy2025")
    row = s.quarter_by_label(db, D(t), ADBE, fy, 4)
    if expected is None:
        assert row is None
    else:
        assert (row.value, row.method, row.reason) == (million(expected), "fy_minus_ytd3", None)


@pytest.mark.needs_sec_fixture
def test_qt_t6_stock_item(load_fixtures) -> None:
    db = load_fixtures("fsds_2009q2")
    t = D("2009-06-30")
    stocks = {item for item, (kind, _, _) in s.ITEMS.items() if kind == "S"}
    ciks = s.all_ciks(db)
    answers = s.as_of(db, t, ciks)
    rows = [q for q in s.quarters(db, t, ciks).values() if q.item in stocks and q.fq]
    assert rows
    for q in rows:
        answer = answers[q.cik, q.item, q.ddate, 0]
        assert q == Q(
            q.cik, q.item, q.fy, q.fq, q.ddate, answer[0], "reported", answer[3], False, None
        )
    keys = {(q.cik, q.item, q.ddate) for q in s.quarters(db, t, ciks).values()}
    assert {k[:3] for k in answers if k[1] in stocks and k[3] == 0} <= keys


def year_of_company(*more: tuple, year: int = 400, ytd: int = 300) -> list[s.Doc]:
    return [
        doc(
            adsh_of(8, 1),
            8,
            "10-Q",
            "2019-09-30",
            "2019-11-05 09:00",
            (REVENUES, "2019-09-30", 1, 100),
            (REVENUES, "2019-09-30", 3, ytd),
        ),
        doc(
            adsh_of(8, 2),
            8,
            "10-K",
            "2019-12-31",
            "2020-02-20 09:00",
            (REVENUES, "2019-12-31", 4, year),
            *more,
        ),
    ]


def test_qt_t7_printed_fourth_quarter_is_ignored(days) -> None:
    s.store(days, year_of_company((REVENUES, "2019-12-31", 1, 999)))
    row = s.quarter_by_label(days, D("2020-02-20"), 8, 2019, 4)
    assert (row.value, row.method) == (100, "fy_minus_ytd3")


def test_qt_2_printed_fourth_quarter_alone_gives_no_row(days) -> None:
    """On an accepted calendar only numbers that 10.1 names make a row."""
    s.store(
        days,
        [
            doc(
                adsh_of(8, 1),
                8,
                "10-K",
                "2019-12-31",
                "2020-02-20 09:00",
                (REVENUES, "2019-12-31", 1, 999),
            )
        ],
    )
    assert s.quarters(days, D("2020-02-20"), [8]) == {}


def test_qt_t8_nine_months_known_too_late(days) -> None:
    docs = year_of_company()
    late = doc(
        adsh_of(8, 3),
        8,
        "10-Q/A",
        "2019-09-30",
        "2020-03-20 09:00",
        (REVENUES, "2019-09-30", 3, 300),
    )
    s.store(days, [docs[1], late])
    row = s.quarter_by_label(days, D("2020-12-31"), 8, 2019, 4)
    assert row == Q(
        8,
        "revenue",
        2019,
        4,
        D("2019-12-31"),
        None,
        "fy_minus_ytd3",
        D("2020-02-20"),
        False,
        "missing_ytd",
    )


def test_qt_t9_repeat_does_not_change_the_vintage(load_fixtures) -> None:
    db = load_fixtures("msft_fy2017")
    s.insert(
        db,
        [
            doc(
                "0001564590-18-099999",
                MSFT,
                "10-K/A",
                "2017-06-30",
                "2018-05-01 16:05",
                (s.SALES, "2017-06-30", 4, 89_950_000_000),
                fye="0630",
            )
        ],
    )
    s.refresh(db)
    row = s.quarter_by_label(db, D("2018-05-15"), MSFT, 2017, 4)
    assert (row.value, row.value_since, row.reason) == (million(23317), D("2017-08-02"), None)


@fixture_names
def test_qt_t10_equals_the_oracle(load_fixtures, name: str) -> None:
    from asfiled.core import oracle

    db = load_fixtures(name)
    filings, facts = s.read_fixture_docs(name)
    reference = oracle.Oracle(filings, facts, s.ITEM_TAGS, s.closed_days())
    ciks = s.all_ciks(db)
    compared = 0
    for t in s.known_dates(db):
        expected = s.oracle_quarters(reference.quarters(t, ciks))
        assert s.quarters(db, t, ciks) == expected, t
        compared += len(expected)
    assert compared > 0


def check_identities(db, t, ciks) -> int:
    """QT-3, QT-7: every derived value comes from the pair of one vintage."""
    answers = s.as_of(db, t, ciks)
    derived = 0
    for q in s.quarters(db, t, ciks).values():
        if q.value is None or q.method == "reported":
            continue
        longer = {"fy_minus_ytd3": 4, "ytd_diff": q.fq}[q.method]
        year = answers[q.cik, q.item, q.ddate, longer]
        shorter = (q.cik, q.item, s.month_end(q.ddate, -3), longer - 1)
        used = s.as_of(db, year[3], [q.cik])[shorter]
        assert q.value_since == year[3]
        assert q.value + used[0] == year[0]
        derived += 1
    return derived


@fixture_names
def test_qt_t11_identity(load_fixtures, name: str) -> None:
    db = load_fixtures(name)
    ciks = s.all_ciks(db)
    derived = sum(check_identities(db, t, ciks) for t in s.known_dates(db))
    expected_some = {"toy_a", "toy_cal", "msft_fy2017", "adbe_fy2025"}
    assert (derived > 0) or name not in expected_some


def test_qt_t12_sold_division(load_fixtures) -> None:
    db = load_fixtures("toy_cal")
    ends = [D(d) for d in ["2019-09-30", "2019-12-31", "2020-09-30", "2020-12-31", "2021-09-30"]]
    table = {
        "2020-02-20": [100, 100, None, None, None],
        "2021-02-18": [100, 100, 110, None, None],
        "2021-02-19": [100, "basis_unknown", 110, "basis_unknown", None],
        "2021-11-05": [100, "basis_unknown", 60, "basis_unknown", 60],
    }
    for t, expected in table.items():
        rows = s.quarters(db, D(t), [5])
        found = []
        for end in ends:
            row = rows.get((5, "revenue", end))
            found.append(None if row is None else row.reason or row.value)
            if row is not None and row.reason:
                assert (row.value, row.mixed_basis) == (None, False)
                assert row.method == "fy_minus_ytd3"
        assert found == expected, t


def test_qt_t13_restated_pair_passes(load_fixtures) -> None:
    db = load_fixtures("msft_fy2017")
    s.insert(
        db,
        [
            doc(
                "0001564590-18-099998",
                MSFT,
                "10-Q/A",
                "2016-03-31",
                "2018-08-01 16:05",
                (s.SALES, "2016-03-31", 3, 69_000_000_000),
                fye="0630",
            )
        ],
    )
    s.refresh(db)
    row = s.quarter_by_label(db, D("2018-08-03"), MSFT, 2016, 4)
    assert (row.value, row.reason) == (million(22154), None)


def test_qt_8_restated_half_year(days) -> None:
    """QT-8 holds for the second and third quarter too."""
    docs = [
        doc(
            adsh_of(8, 1),
            8,
            "10-Q",
            "2019-03-31",
            "2019-05-06 09:00",
            (s.CASH_FLOW, "2019-03-31", 1, 10),
        ),
        doc(
            adsh_of(8, 2),
            8,
            "10-Q",
            "2019-06-30",
            "2019-08-06 09:00",
            (s.CASH_FLOW, "2019-06-30", 2, 25),
        ),
        doc(
            adsh_of(8, 3),
            8,
            "10-Q/A",
            "2019-06-30",
            "2019-09-10 09:00",
            (s.CASH_FLOW, "2019-06-30", 2, 24),
        ),
    ]
    s.store(days, docs)
    key = (8, "operating_cash_flow", D("2019-06-30"))
    before = s.quarters(days, D("2019-09-09"), [8])[key]
    assert (before.value, before.method, before.fq) == (15, "ytd_diff", 2)
    after = s.quarters(days, D("2019-09-10"), [8])[key]
    assert (after.value, after.reason, after.method) == (None, "basis_unknown", "ytd_diff")
    assert after.value_since == D("2019-09-10")


def test_qt_8_refusal_ends_when_the_year_changes_again(days) -> None:
    """SPEC 10.2: a later change of the nine months alone does not end it, a new year does."""
    docs = [
        *year_of_company(),
        doc(
            adsh_of(8, 3),
            8,
            "10-K/A",
            "2019-12-31",
            "2020-06-15 09:00",
            (REVENUES, "2019-12-31", 4, 380),
        ),
        doc(
            adsh_of(8, 4),
            8,
            "10-Q",
            "2020-09-30",
            "2020-11-05 09:00",
            (REVENUES, "2019-09-30", 3, 285),
        ),
        doc(
            adsh_of(8, 5),
            8,
            "10-K",
            "2020-12-31",
            "2021-02-19 09:00",
            (REVENUES, "2019-12-31", 4, 375),
        ),
    ]
    s.store(days, docs)

    def row(t: str) -> Q:
        return s.quarter_by_label(days, D(t), 8, 2019, 4)

    assert (row("2020-06-14").value, row("2020-06-14").reason) == (100, None)
    assert row("2020-06-15").reason == "basis_unknown"
    assert row("2020-11-05").reason == "basis_unknown"
    last = row("2021-02-19")
    assert (last.value, last.reason, last.value_since) == (90, None, D("2021-02-19"))


def test_qt_5_direct_number_comes_first(days) -> None:
    """A printed quarter wins over the subtraction (10.1)."""
    s.store(
        days,
        [
            doc(
                adsh_of(8, 1),
                8,
                "10-Q",
                "2019-03-31",
                "2019-05-06 09:00",
                (REVENUES, "2019-03-31", 1, 10),
            ),
            doc(
                adsh_of(8, 2),
                8,
                "10-Q",
                "2019-06-30",
                "2019-08-06 09:00",
                (REVENUES, "2019-06-30", 1, 14),
                (REVENUES, "2019-06-30", 2, 25),
            ),
        ],
    )
    row = s.quarters(days, D("2019-12-31"), [8])[8, "revenue", D("2019-06-30")]
    assert (row.value, row.method) == (14, "reported")


def test_period_ends_step_by_calendar_months(days) -> None:
    """10.1: three months before 2025-05-31 is 2025-02-28."""
    s.store(
        days,
        [
            doc(
                adsh_of(8, 1),
                8,
                "10-Q",
                "2025-02-28",
                "2025-04-07 09:00",
                (REVENUES, "2025-02-28", 1, 10),
                fye="1130",
            ),
            doc(
                adsh_of(8, 2),
                8,
                "10-Q",
                "2025-05-31",
                "2025-07-07 09:00",
                (REVENUES, "2025-05-31", 2, 25),
                fye="1130",
            ),
        ],
    )
    row = s.quarters(days, D("2025-12-31"), [8])[8, "revenue", D("2025-05-31")]
    assert (row.value, row.method) == (15, "ytd_diff")


def test_ao_8_null_and_empty_arguments(load_fixtures) -> None:
    db = load_fixtures("toy_a")
    t = D("2020-05-07")
    assert s.quarters(db, None, [1]) == {}
    assert s.quarters(db, t, None) == {}
    assert s.quarters(db, t, []) == {}
    assert s.ttm(db, None, [1], "revenue") == {}
    assert s.ttm(db, t, None, "revenue") == {}
    assert s.ttm(db, t, [], "revenue") == {}
    assert s.ttm(db, t, [1], None) == {}


# Trailing twelve months

TTM_ROWS = [
    ("toy_a", TOY_A, "2019-11-12", "2019-09-30", None, None, None, None, "missing_quarter"),
    ("toy_a", TOY_A, "2020-02-20", "2019-12-31", 470, "fy", None, False, None),
    ("toy_a", TOY_A, "2020-05-07", "2020-03-31", 460, "sum4", 462, True, None),
    ("toy_a", TOY_A, "2020-06-15", "2020-03-31", None, None, None, None, "missing_quarter"),
    ("toy_cal", 2, "2020-12-31", "2020-01-31", 230, "fy", None, False, None),
    ("msft_fy2017", MSFT, "2018-02-15", "2017-12-31", 98863, "sum4", 95652, True, None),
    ("msft_fy2017", MSFT, "2018-05-15", "2018-03-31", 103592, "sum4", 99259, True, None),
    ("msft_fy2017", MSFT, "2018-08-03", "2018-06-30", 110360, "fy", None, False, None),
    ("adbe_fy2025", ADBE, "2025-12-31", "2025-08-31", 23181, "sum4", 23181, False, None),
    ("adbe_fy2025", ADBE, "2026-01-15", "2025-11-30", 23769, "fy", None, False, None),
]


@pytest.mark.parametrize("row", TTM_ROWS, ids=lambda r: f"{r[0]}-{r[2]}")
def test_tt_t1(load_fixtures, row: tuple) -> None:
    name, cik, t, ddate, value, method, rollforward, basis_break, reason = row
    db = load_fixtures(name)
    amount = million if cik in (MSFT, ADBE) else lambda v: None if v is None else Decimal(v)
    expected = s.T12(cik, D(ddate), amount(value), method, amount(rollforward), basis_break, reason)
    assert s.ttm(db, D(t), [cik], "revenue") == {cik: expected}


def test_tt_t2_stock_item(load_fixtures) -> None:
    db = load_fixtures(*s.TOY_FIXTURES)
    ciks = s.all_ciks(db)
    for item, (kind, _, _) in s.ITEMS.items():
        if kind == "S":
            assert s.ttm(db, D("2020-05-07"), ciks, item) == {}


@fixture_names
def test_tt_t3_equals_the_oracle(load_fixtures, name: str) -> None:
    from asfiled.core import oracle

    db = load_fixtures(name)
    filings, facts = s.read_fixture_docs(name)
    reference = oracle.Oracle(filings, facts, s.ITEM_TAGS, s.closed_days())
    ciks = s.all_ciks(db)
    for t in s.known_dates(db):
        for item in s.ITEMS:
            expected = {
                cik: row
                for cik in ciks
                if (row := s.oracle_ttm(reference.ttm(t, cik, item))) is not None
            }
            assert s.ttm(db, t, ciks, item) == expected, (t, item)


def test_ttm_never_shows_an_older_quarter_for_a_refused_newer_one(load_fixtures) -> None:
    """Company 5 at 2021-02-19: the latest quarter is the refused Q4 2020; TT-1 gives the year."""
    db = load_fixtures("toy_cal")
    row = s.ttm(db, D("2021-02-19"), [5], "revenue")[5]
    assert row == s.T12(5, D("2020-12-31"), Decimal(240), "fy", None, False, None)


def test_ttm_has_no_row_without_an_accepted_quarter(load_fixtures) -> None:
    """Company 4 is refused by fye_changed everywhere; company 3 keeps 2019-06-30."""
    db = load_fixtures("toy_cal")
    rows = s.ttm(db, D("2020-12-31"), [3, 4], "revenue")
    assert rows == {3: s.T12(3, D("2019-06-30"), None, None, None, None, "missing_quarter")}


def test_tt_4_rollforward_is_null_when_a_part_is_missing(days) -> None:
    """Four quarters are known, but no prior year-to-date number."""
    quarters = ["2019-03-31", "2019-06-30", "2019-09-30"]
    docs = [
        doc(
            adsh_of(8, i),
            8,
            "10-Q",
            end,
            f"{s.month_end(D(end), 1)} 09:00",
            (RC, end, 1, 10 + i),
            (RC, end, i, 10 * i + i * (i + 1) // 2),
        ) if i > 1 else doc(
            adsh_of(8, i), 8, "10-Q", end, f"{s.month_end(D(end), 1)} 09:00", (RC, end, 1, 11)
        )
        for i, end in enumerate(quarters, start=1)
    ]  # fmt: skip
    docs += [
        doc(
            adsh_of(8, 4),
            8,
            "10-K",
            "2019-12-31",
            "2020-02-20 09:00",
            (RC, "2019-12-31", 4, 50),
        ),
        doc(
            adsh_of(8, 5),
            8,
            "10-Q",
            "2020-06-30",
            "2020-08-06 09:00",
            (RC, "2020-06-30", 1, 16),
            (RC, "2020-03-31", 1, 15),
        ),
    ]
    s.store(days, docs)
    # Quarters 2019 Q3 = 13, Q4 = 50 - 36 = 14, 2020 Q1 = 15, Q2 = 16; no half-year of 2020.
    assert s.ttm(days, D("2020-08-31"), [8], "revenue")[8] == s.T12(
        8, D("2020-06-30"), Decimal(58), "sum4", None, False, None
    )
