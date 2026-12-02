"""Oracle (SPEC 12): the worked examples of SPEC 7 to 11, and the comparison with the SQL."""

from __future__ import annotations

import ast
import csv
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from asfiled.core.oracle import Fact, Filing, Oracle, Quarter, read_fsds

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
NAMES = ["fsds_2009q2", "toy_a", "toy_cal", "leak_toy", "msft_fy2017", "adbe_fy2025"]
MSFT, ADBE = 789019, 796343
MILLION = 1_000_000
DAY = timedelta(days=1)
FLOWS = (
    "revenue",
    "cost_of_revenue",
    "operating_income",
    "net_income",
    "operating_cash_flow",
    "capex",
)

m2_4 = pytest.mark.m2_4
m2_6 = pytest.mark.m2_6
needs_sec_fixture = pytest.mark.needs_sec_fixture


def item_tags() -> dict[str, tuple[str, int]]:
    with (ROOT / "reference" / "items.csv").open(encoding="utf-8", newline="") as file:
        return {row["tag"]: (row["item"], int(row["rank"])) for row in csv.DictReader(file)}


def closed_days() -> set[date]:
    with (FIXTURES / "closed_days.csv").open(encoding="utf-8", newline="") as file:
        return {date.fromisoformat(row["day"]) for row in csv.DictReader(file)}


def rows_of(*names: str) -> tuple[list[Filing], list[Fact]]:
    filings: list[Filing] = []
    facts: list[Fact] = []
    for name in names:
        more_filings, more_facts = read_fsds(FIXTURES / name, item_tags())
        filings += more_filings
        facts += more_facts
    return filings, facts


def make(filings, facts) -> Oracle:
    return Oracle(filings, facts, item_tags(), closed_days())


def from_fixtures(*names: str) -> Oracle:
    return make(*rows_of(*names))


def d(text: str) -> date:
    return date.fromisoformat(text)


def filing(number: int, accepted: str, period: str, **changes) -> Filing:
    """A filing of company 9 with the accession number 0000000009-19-00000N."""
    at = datetime.fromisoformat(accepted)
    fields = {
        "adsh": f"0000000009-19-{number:06d}",
        "cik": 9,
        "form": "10-Q",
        "period": d(period),
        "fye": "1231",
        "filed": at.date(),
        "accepted": at,
    }
    return Filing(**(fields | changes))


def fact(source: Filing, ddate: str, qtrs: int, value: str | int, tag: str = "Revenues") -> Fact:
    return Fact(source.adsh, tag, d(ddate), qtrs, Decimal(value))


def revenue_rows(oracle: Oracle, t: str, cik: int, item: str = "revenue") -> dict[date, Quarter]:
    return {row.ddate: row for row in oracle.quarters(d(t), [cik]) if row.item == item}


# Known-at rule (OR-T2, SPEC 7)


KNOWN = [
    ("A", "2009-05-07 17:17", "2009-05-07", "2009-05-07"),
    ("B", "2009-06-25 21:17", "2009-06-26", "2009-06-26"),
    ("C", "2009-05-01 18:50", "2009-05-04", "2009-05-04"),
    ("D", "2009-04-28 17:52", "2009-04-29", "2009-04-29"),
    ("E", "2009-05-05 17:15", "2009-05-05", "2009-05-05"),
    ("F", "2026-07-02 18:00", "2026-07-02", "2026-07-06"),
    ("G", "2027-01-15 18:00", "2027-01-15", "2027-01-19"),
    ("H", "2026-11-04 17:29", "2026-11-04", "2026-11-04"),
    ("I", "2026-11-04 17:30", "2026-11-04", "2026-11-05"),
    ("J", "2026-11-06 17:31", "2026-11-06", "2026-11-09"),
    ("K", "2026-11-04 09:00", "2026-11-02", "2026-11-04"),
    ("closed day, morning", "2026-07-03 09:00", "2026-07-03", "2026-07-06"),
    ("Saturday, morning", "2026-11-07 09:00", "2026-11-07", "2026-11-09"),
    ("one second before", "2026-11-04 17:29:59", "2026-11-04", "2026-11-04"),
    ("filed much later", "2026-11-04 09:00", "2026-11-20", "2026-11-20"),
    ("filed on a Saturday", "2026-11-04 09:00", "2026-11-07", "2026-11-07"),
]


@m2_4
@pytest.mark.parametrize(("accepted", "filed", "expected"), [k[1:] for k in KNOWN])
def test_or_t2_known_date(accepted: str, filed: str, expected: str) -> None:
    one = filing(1, accepted, "2020-03-31", filed=d(filed))
    assert make([one], []).known_date(one.adsh) == d(expected)


# Reading the raw files (OR-T1, OR-1, LD-1 to LD-3)


@m2_4
@needs_sec_fixture
def test_or_t1_counts() -> None:
    filings, facts = rows_of("fsds_2009q2")
    assert (len(filings), len(facts)) == (19, 405)
    first = next(f for f in filings if f.cik == 1031296)
    assert first.accepted == datetime(2009, 5, 7, 17, 17)
    assert first.filed == date(2009, 5, 7)
    assert first.period == date(2009, 3, 31)
    assert first.fye == "1231"


@m2_4
@needs_sec_fixture
def test_or_t1_versions_by_item() -> None:
    filings, facts = rows_of("fsds_2009q2")
    tags = item_tags()
    companies = {f.adsh: f.cik for f in filings}
    keys = {(f.adsh, tags[f.tag][0], f.ddate, f.qtrs) for f in facts}
    assert len(keys) == 399
    count: dict[str, int] = {}
    for key in keys:
        count[key[1]] = count.get(key[1], 0) + 1
    assert count == {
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
    assert len({adsh for adsh, item, _, _ in keys if item == "revenue"}) == 17
    assert len(companies) == 19
    values = {(f.adsh, tags[f.tag][0], f.ddate): f.value for f in facts}
    sheets = [key for key in values if key[1] == "total_assets"]
    assert len(sheets) == 32
    for adsh, _, ddate in sheets:
        key = (adsh, "liabilities_and_equity", ddate)
        assert values[key] == values[(adsh, "total_assets", ddate)]


SUB = ["adsh", "cik", "name", "sic", "countryba", "afs", "fye", "form", "period"]
SUB += ["filed", "accepted", "prevrpt", "nciks"]
NUM = ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value", "footnote"]
A = "0000000901-20-000001"


def sub_row(adsh: str = A, **changes: str) -> dict[str, str]:
    row = dict.fromkeys(SUB, "")
    row |= {"adsh": adsh, "cik": "901", "name": "TEST", "sic": "7372", "countryba": "US"}
    row |= {"fye": "1231", "form": "10-Q", "period": "20200331", "filed": "20200506"}
    row |= {"accepted": "2020-05-06 16:05:00.0", "prevrpt": "1", "nciks": "1"}
    return row | changes


def num_row(value: str = "100.0000", **changes: str) -> dict[str, str]:
    row = dict.fromkeys(NUM, "")
    row |= {"adsh": A, "tag": "Revenues", "version": "us-gaap/2019", "ddate": "20200331"}
    row |= {"qtrs": "1", "uom": "USD", "value": value}
    return row | changes


def write(folder: Path, subs: list[dict[str, str]], nums: list[dict[str, str]]) -> Path:
    for name, columns, rows in (("sub.txt", SUB, subs), ("num.txt", NUM, nums)):
        lines = ["\t".join(columns), *("\t".join(row.values()) for row in rows)]
        (folder / name).write_bytes(("\n".join(lines) + "\n").encode())
    return folder


@m2_4
def test_read_filing_filter(tmp_path: Path) -> None:
    forms = ["10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "10-KT/A", "10-QT/A"]
    good = [sub_row(f"0000000901-20-{i:06d}", form=form) for i, form in enumerate(forms)]
    bad = [
        sub_row("0000000902-20-000001", form="8-K"),
        sub_row("0000000902-20-000002", form="10-K405"),
        sub_row("0000000902-20-000003", countryba="CA"),
        sub_row("0000000902-20-000004", countryba=""),
        sub_row("0000000902-20-000005", sic=""),
        sub_row("0000000902-20-000006", sic="6000"),
        sub_row("0000000902-20-000007", sic="6799"),
    ]
    edges = [
        sub_row("0000000903-20-000001", sic="5999"),
        sub_row("0000000903-20-000002", sic="6800"),
        sub_row("0000000903-20-000003", fye="", name='O\'NEIL "Q" \x85 \x0c \r CO'),
    ]
    filings, facts = read_fsds(write(tmp_path, good + bad + edges, []), item_tags())
    assert facts == []
    assert {f.adsh for f in filings} == {row["adsh"] for row in good + edges}
    assert filings[-1].fye is None


@m2_4
def test_read_number_filter(tmp_path: Path) -> None:
    nums = [
        num_row("1", tag="Assets", qtrs="0"),
        num_row("2", tag="Revenues", qtrs="4", footnote='a "quote that never closes'),
        num_row("3", adsh="0000000999-20-000001"),
        num_row("4", tag="SalesRevenueGoodsNet"),
        num_row("5", version=A),
        num_row("6", uom="shares"),
        num_row("7", segments="ProductOrService=Product;"),
        num_row("8", coreg="Parent"),
        num_row("", qtrs="2"),
        num_row("9", qtrs="5"),
        num_row("12345678901234567890.1234", ddate="20191231"),
        num_row("-0.5000", ddate="20181231"),
    ]
    filings, facts = read_fsds(write(tmp_path, [sub_row()], nums), item_tags())
    assert len(filings) == 1
    assert facts == [
        Fact(A, "Assets", date(2020, 3, 31), 0, Decimal("1")),
        Fact(A, "Revenues", date(2020, 3, 31), 4, Decimal("2")),
        Fact(A, "Revenues", date(2019, 12, 31), 1, Decimal("12345678901234567890.1234")),
        Fact(A, "Revenues", date(2018, 12, 31), 1, Decimal("-0.5")),
    ]


@m2_4
def test_read_surplus_tab_in_segment(tmp_path: Path) -> None:
    nums = [num_row("1", segments='Axis="A\tB";'), num_row("2", footnote="a\tb")]
    _, facts = read_fsds(write(tmp_path, [sub_row()], nums), item_tags())
    assert [f.value for f in facts] == [Decimal(2)]


@m2_4
def test_read_short_row_and_missing_column(tmp_path: Path) -> None:
    folder = write(tmp_path, [sub_row()], [num_row()])
    (folder / "num.txt").write_text("\t".join(NUM) + "\n" + A + "\tRevenues\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"num\.txt"):
        read_fsds(folder, item_tags())
    (folder / "num.txt").write_text("adsh\ttag\n", encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        read_fsds(folder, item_tags())


@m2_4
def test_read_same_key_twice(tmp_path: Path) -> None:
    same = [num_row("100.0000"), num_row("100", version="us-gaap/2020")]
    _, facts = read_fsds(write(tmp_path, [sub_row()], same), item_tags())
    assert len(facts) == 1
    other = [num_row("100.0000"), num_row("101", version="us-gaap/2020"), num_row("100")]
    _, facts = read_fsds(write(tmp_path, [sub_row()], other), item_tags())
    assert facts == []


# Errors and imports (OR-T5, OR-T6)


@m2_4
def test_or_t5_duplicates_and_unknown_filing() -> None:
    one = filing(1, "2020-05-06 16:05", "2020-03-31")
    first = fact(one, "2020-03-31", 1, 100)
    other = fact(one, "2020-03-31", 1, 101)
    assert make([one], [first, other, first]).as_of(d("2020-12-31"), [9]) == {}
    kept = make([one], [first, fact(one, "2020-03-31", 1, "100.0000")])
    assert kept.as_of(d("2020-12-31"), [9])[(9, "revenue", d("2020-03-31"), 1)][5] == 1
    with pytest.raises(KeyError, match="0000000008-19-000001"):
        make([one], [first, Fact("0000000008-19-000001", "Revenues", d("2020-03-31"), 1, 1)])


@m2_4
def test_or_t6_imports_only_the_standard_library() -> None:
    path = ROOT / "src" / "asfiled" / "core" / "oracle.py"
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names.add((node.module or "").split(".")[0])
    assert names <= sys.stdlib_module_names
    assert not names & {"sqlite3", "importlib", "ctypes", "subprocess"}


# as_of (OR-T3, SPEC 8)


@m2_4
@needs_sec_fixture
def test_ao_t2_tag_order_and_values() -> None:
    oracle = from_fixtures("fsds_2009q2")
    answer = oracle.as_of(d("2009-12-31"), [ADBE, 38074])
    assert answer[(ADBE, "revenue", d("2009-05-31"), 1)][0] == 704_673_000
    assert answer[(ADBE, "revenue", d("2009-05-31"), 2)][0] == 1_491_063_000
    assert answer[(38074, "revenue", d("2009-03-31"), 4)][0] == 3_922_782_000


@m2_4
@needs_sec_fixture
def test_ao_t3_t4_t8_evening_and_weekend() -> None:
    oracle = from_fixtures("fsds_2009q2")
    assert oracle.as_of(d("2009-06-25"), [ADBE]) == {}
    adobe = oracle.as_of(d("2009-06-26"), [ADBE])
    assert len(adobe) == 32
    assert sum(key[2] == d("2009-05-31") for key in adobe) == 15
    assert oracle.as_of(d("2009-05-03"), [1365135]) == {}
    union = oracle.as_of(d("2009-05-04"), [1365135])
    assert union[(1365135, "revenue", d("2009-03-31"), 1)][0] == 1_201_200_000
    first = oracle.as_of(d("2009-05-07"), [1031296])
    assert first[(1031296, "revenue", d("2009-03-31"), 1)][0] == 3_334_000_000


@m2_4
def test_ao_t5_repeat_keeps_value_since() -> None:
    answer = from_fixtures("toy_a").as_of(d("2020-05-07"), [1])
    assert answer[(1, "operating_cash_flow", d("2019-03-31"), 1)] == (
        Decimal(10),
        "0000000001-19-000005",
        d("2020-05-07"),
        d("2019-05-06"),
        d("2019-05-06"),
        2,
    )


MSFT_ANSWERS = [
    ("2016-10-19", None),
    ("2016-10-20", (20_453, "2016-10-20", "2016-10-20", "2016-10-20", 1)),
    ("2017-10-25", (20_453, "2016-10-20", "2016-10-20", "2016-10-20", 1)),
    ("2017-10-26", (21_928, "2017-10-26", "2017-10-26", "2016-10-20", 2)),
    ("2018-08-03", (21_928, "2017-10-26", "2017-10-26", "2016-10-20", 2)),
]


@m2_4
@pytest.mark.parametrize(("t", "expected"), MSFT_ANSWERS)
def test_ao_t6_microsoft_quarter(t: str, expected) -> None:
    key = (MSFT, "revenue", d("2016-09-30"), 1)
    answer = from_fixtures("msft_fy2017").as_of(d(t), [MSFT]).get(key)
    if expected is None:
        assert answer is None
        return
    value, known, since, first, versions = expected
    assert answer is not None
    assert answer[0] == value * MILLION
    assert answer[2:] == (d(known), d(since), d(first), versions)


@m2_4
def test_ao_t7_microsoft_year_changes_tag() -> None:
    oracle = from_fixtures("msft_fy2017")
    key = (MSFT, "revenue", d("2017-06-30"), 4)
    assert oracle.as_of(d("2018-08-02"), [MSFT])[key][0] == 89_950 * MILLION
    assert oracle.as_of(d("2018-08-03"), [MSFT])[key][0] == 96_571 * MILLION


@m2_4
def test_ao_t9_t10_ties() -> None:
    late = filing(1, "2020-05-06 15:00", "2020-03-31")
    early = filing(2, "2020-05-06 09:00", "2020-03-31")
    key = (9, "revenue", d("2020-03-31"), 1)
    facts = [fact(late, "2020-03-31", 1, 2), fact(early, "2020-03-31", 1, 1)]
    answer = make([late, early], facts).as_of(d("2020-05-06"), [9])[key]
    assert (answer[0], answer[1], answer[5]) == (2, late.adsh, 2)
    same = filing(2, "2020-05-06 15:00", "2020-03-31")
    facts = [fact(same, "2020-03-31", 1, 2), fact(late, "2020-03-31", 1, 1)]
    answer = make([same, late], facts).as_of(d("2020-05-06"), [9])[key]
    assert (answer[0], answer[1]) == (2, same.adsh)


def three_versions(*values: str) -> dict:
    days = ["2020-05-06", "2020-06-03", "2020-07-08"]
    filings = [filing(i, f"{day} 16:05", "2020-03-31") for i, day in enumerate(days, 1)]
    facts = [fact(f, "2020-03-31", 1, v) for f, v in zip(filings, values, strict=False)]
    return make(filings, facts).as_of(d("2020-12-31"), [9])[(9, "revenue", d("2020-03-31"), 1)]


@m2_4
def test_ao_t11_t12_runs_of_equal_values() -> None:
    answer = three_versions("100", "98", "100")
    assert answer[0] == 100
    assert answer[2:] == (d("2020-07-08"), d("2020-07-08"), d("2020-05-06"), 3)
    answer = three_versions("100", "100.0000")
    assert answer[2:] == (d("2020-06-03"), d("2020-05-06"), d("2020-05-06"), 2)
    answer = three_versions("98", "100", "100.00")
    assert answer[2:] == (d("2020-07-08"), d("2020-06-03"), d("2020-05-06"), 3)


@m2_4
def test_ao_t13_companies_and_missing_arguments() -> None:
    oracle = from_fixtures("toy_a", "toy_cal")
    t = d("2020-12-31")
    both = oracle.as_of(t, [1, 2])
    assert both == oracle.as_of(t, [1]) | oracle.as_of(t, [2])
    assert both == oracle.as_of(t, [2, 1, 1])
    assert len(both) == len(oracle.as_of(t, [1])) + len(oracle.as_of(t, [2])) > 2
    assert oracle.as_of(t, []) == oracle.as_of(t, None) == oracle.as_of(None, [1]) == {}
    assert oracle.quarters(t, []) == oracle.quarters(t, None) == oracle.quarters(None, [1]) == []
    assert oracle.ttm(None, 1, "revenue") is None
    assert oracle.ttm(t, None, "revenue") is None
    assert oracle.ttm(t, 1, None) is None


@m2_4
def test_ao_t14_filing_date_before_acceptance() -> None:
    one = filing(1, "2026-11-04 09:00", "2026-09-30", filed=d("2026-11-02"))
    oracle = make([one], [fact(one, "2026-09-30", 1, 5)])
    assert oracle.as_of(d("2026-11-03"), [9]) == {}
    assert len(oracle.as_of(d("2026-11-04"), [9])) == 1


@m2_4
def test_it_1_tag_is_chosen_inside_one_filing() -> None:
    one = filing(1, "2020-05-06 16:05", "2020-03-31")
    two = filing(2, "2020-06-03 16:05", "2020-03-31", form="10-Q/A")
    facts = [
        fact(one, "2020-03-31", 1, 7, "SalesRevenueNet"),
        fact(one, "2020-03-31", 1, 8, "Revenues"),
        fact(two, "2020-03-31", 1, 9, "SalesRevenueNet"),
    ]
    oracle = make([one, two], facts)
    key = (9, "revenue", d("2020-03-31"), 1)
    assert oracle.as_of(d("2020-05-06"), [9])[key][0] == 8
    assert oracle.as_of(d("2020-06-03"), [9])[key][0] == 9
    assert oracle.as_of(d("2020-06-03"), [9])[key][5] == 2


# Quarters (SPEC 9 and 10)


CALENDAR = [
    ("1231", "2019-03-31", 1, 2019, 1),
    ("1231", "2019-12-31", 4, 2019, 4),
    ("1231", "2019-08-31", 1, None, None),
    ("0630", "2016-09-30", 1, 2017, 1),
    ("0630", "2017-03-31", 1, 2017, 3),
    ("1130", "2025-08-31", 1, 2025, 3),
    ("1130", "2025-11-30", 4, 2025, 4),
    ("0131", "2019-04-30", 1, 2020, 1),
    ("0131", "2020-01-31", 4, 2020, 4),
    ("0930", "2026-12-31", 1, 2027, 1),
    ("0228", "2024-02-29", 4, 2024, 4),
]


@m2_4
@pytest.mark.parametrize(("fye", "ddate", "qtrs", "fy", "fq"), CALENDAR)
def test_qt_t1_fiscal_calendar(fye: str, ddate: str, qtrs: int, fy, fq) -> None:
    accepted = (d(ddate) + timedelta(days=40)).isoformat() + " 16:05"
    one = filing(1, accepted, ddate, fye=fye)
    facts = [fact(one, ddate, qtrs, 12)]
    (row,) = make([one], facts).quarters(d(ddate) + timedelta(days=60), [9])
    assert (row.fy, row.fq) == (fy, fq)
    if fy is None:
        assert (row.value, row.reason, row.method, row.value_since, row.mixed_basis) == (
            None,
            "off_calendar",
            None,
            None,
            False,
        )
    elif fq == 4:
        assert (row.value, row.reason) == (None, "missing_ytd")
    else:
        assert (row.value, row.method, row.reason) == (12, "reported", None)


@m2_4
@pytest.mark.parametrize("fye", ["0000", "1301", "XX31"])
def test_fc_1_a_year_end_without_a_month_counts_as_none(fye: str) -> None:
    """FC-1: such a fye is no year end. Alone it gives no_fye; an earlier fye still counts."""
    first = filing(1, "2019-05-06 16:05", "2019-03-31", fye="1231")
    second = filing(2, "2019-08-06 16:05", "2019-06-30", fye=fye)
    facts = [fact(first, "2019-03-31", 1, 5), fact(second, "2019-06-30", 1, 6)]
    rows = make([first, second], facts).quarters(d("2019-12-31"), [9])
    assert {(row.fq, row.value, row.reason) for row in rows} == {(1, 5, None), (2, 6, None)}
    (alone,) = make([second], facts[1:]).quarters(d("2019-12-31"), [9])
    assert (alone.value, alone.reason) == (None, "no_fye")


@m2_4
def test_fc_1_a_year_end_that_starts_with_a_month_counts() -> None:
    one = filing(1, "2019-05-06 16:05", "2019-03-31", fye="12")
    (row,) = make([one], [fact(one, "2019-03-31", 1, 5)]).quarters(d("2019-12-31"), [9])
    assert (row.fy, row.fq, row.value) == (2019, 1, 5)


TOY_A = {
    "revenue": [
        ("2019-08-05", [100]),
        ("2019-08-06", [100, 110]),
        ("2019-11-11", [100, 110]),
        ("2019-11-12", [100, 110, 120]),
        ("2020-02-19", [100, 110, 120]),
        ("2020-02-20", [100, 110, 120, 140]),
        ("2020-05-07", [98, 110, 120, 140, 90]),
        ("2020-06-15", [98, 110, 120, "basis_unknown", 90]),
    ],
    "operating_cash_flow": [
        ("2019-08-05", [10]),
        ("2019-08-06", [10, 15]),
        ("2019-11-11", [10, 15]),
        ("2019-11-12", [10, 15, 20]),
        ("2020-02-19", [10, 15, 20]),
        ("2020-02-20", [10, 15, 20, 25]),
        ("2020-05-07", [10, 15, 20, 25, 8]),
        ("2020-06-15", [10, 15, 20, 25, 8]),
    ],
}


@m2_4
@pytest.mark.parametrize("item", list(TOY_A))
def test_qt_t2_toy_a(item: str) -> None:
    oracle = from_fixtures("toy_a")
    labels = [(2019, 1), (2019, 2), (2019, 3), (2019, 4), (2020, 1)]
    for t, expected in TOY_A[item]:
        rows = list(revenue_rows(oracle, t, 1, item).values())
        assert [row.reason or row.value for row in rows] == expected, t
        assert [(row.fy, row.fq) for row in rows] == labels[: len(expected)]
        assert all((row.value is None) == (row.reason is not None) for row in rows)


@m2_4
def test_qt_t2_methods_and_dates() -> None:
    rows = from_fixtures("toy_a").quarters(d("2020-05-07"), [1])
    seen = {(row.item, row.fy, row.fq): row for row in rows}
    assert seen[("operating_cash_flow", 2019, 2)].method == "ytd_diff"
    assert seen[("operating_cash_flow", 2019, 2)].value_since == d("2019-08-06")
    assert seen[("operating_cash_flow", 2019, 3)].method == "ytd_diff"
    assert seen[("operating_cash_flow", 2019, 4)].method == "fy_minus_ytd3"
    assert seen[("revenue", 2019, 2)].method == "reported"
    assert seen[("revenue", 2019, 1)].value_since == d("2020-05-07")
    assert [(r.cik, r.item, r.ddate) for r in rows] == sorted((1, r.item, r.ddate) for r in rows)


@m2_4
def test_qt_t3_toy_calendar_companies() -> None:
    oracle = from_fixtures("toy_cal")
    t = "2020-12-31"
    two = list(revenue_rows(oracle, t, 2).values())
    assert [(r.fy, r.fq, r.value, r.reason) for r in two] == [
        (2020, 1, 50, None),
        (2020, 4, None, "missing_ytd"),
    ]
    assert (two[1].method, two[1].value_since) == ("fy_minus_ytd3", d("2020-03-20"))
    assert two[1].mixed_basis is False
    three = list(revenue_rows(oracle, t, 3).values())
    assert [(r.fq, r.value, r.reason) for r in three] == [
        (1, 12, None),
        (2, 12, None),
        (None, None, "off_calendar"),
    ]
    four = list(revenue_rows(oracle, t, 4).values())
    assert [r.ddate for r in four] == [d("2020-06-30"), d("2020-09-30")]
    for row in four:
        assert row.reason == "fye_changed"
        assert row.mixed_basis is False
        assert {row.fy, row.fq, row.value, row.method, row.value_since} == {None}


MSFT_ROWS = [
    ("2017-08-02", 2016, 20_614, "2017-08-02", False),
    ("2018-02-15", 2017, 23_317, "2017-08-02", False),
    ("2018-05-15", 2017, 23_317, "2017-08-02", True),
    ("2018-08-02", 2017, 23_317, "2017-08-02", True),
    ("2018-08-03", 2017, 25_605, "2018-08-03", False),
    ("2018-08-03", 2018, 30_085, "2018-08-03", False),
    ("2018-08-03", 2016, None, "2018-08-03", False),
]


@m2_4
@pytest.mark.parametrize(("t", "fy", "value", "since", "mixed"), MSFT_ROWS)
def test_qt_t4_microsoft(t: str, fy: int, value, since: str, mixed: bool) -> None:
    row = revenue_rows(from_fixtures("msft_fy2017"), t, MSFT)[date(fy, 6, 30)]
    assert (row.fy, row.fq, row.method) == (fy, 4, "fy_minus_ytd3")
    assert row.value == (None if value is None else value * MILLION)
    assert row.reason == ("basis_unknown" if value is None else None)
    assert (row.value_since, row.mixed_basis) == (d(since), mixed)


@m2_4
def test_qt_t5_adobe_fourth_quarters() -> None:
    oracle = from_fixtures("adbe_fy2025")
    for t, ddate, expected in [
        ("2025-01-12", "2024-11-30", None),
        ("2025-01-13", "2024-11-30", 5_606),
        ("2026-01-15", "2024-11-30", 5_606),
        ("2026-12-31", "2024-11-30", 5_606),
        ("2025-12-31", "2025-11-30", None),
        ("2026-01-14", "2025-11-30", None),
        ("2026-01-15", "2025-11-30", 6_194),
    ]:
        row = revenue_rows(oracle, t, ADBE).get(d(ddate))
        assert (row and row.value) == (expected and expected * MILLION), (t, ddate)
        assert row is None or row.reason is None


@m2_4
def test_qt_t6_stock_item() -> None:
    one = filing(1, "2020-05-06 16:05", "2020-03-31")
    oracle = make([one], [fact(one, "2020-03-31", 0, 70, "Assets")])
    (row,) = oracle.quarters(d("2020-05-06"), [9])
    assert row == Quarter(
        9,
        "total_assets",
        2020,
        1,
        d("2020-03-31"),
        Decimal(70),
        "reported",
        d("2020-05-06"),
        False,
        None,
    )


def microsoft_with(extra: Filing, *facts: Fact) -> Oracle:
    filings, more = rows_of("msft_fy2017")
    return make([*filings, extra], [*more, *facts])


@m2_4
def test_qt_t7_printed_fourth_quarter_is_ignored() -> None:
    filings, facts = rows_of("toy_a")
    annual = next(f for f in filings if f.form == "10-K")
    oracle = make(filings, [*facts, fact(annual, "2019-12-31", 1, 999)])
    assert revenue_rows(oracle, "2020-02-20", 1)[d("2019-12-31")].value == 140
    alone = filing(1, "2020-02-20 16:05", "2019-12-31", form="10-K")
    assert make([alone], [fact(alone, "2019-12-31", 1, 999)]).quarters(d("2020-03-01"), [9]) == []


@m2_4
def test_qt_t8_nine_months_after_the_year() -> None:
    year = filing(1, "2020-02-20 16:05", "2019-12-31", form="10-K")
    nine = filing(2, "2020-03-20 16:05", "2019-09-30", form="10-Q/A")
    oracle = make([year, nine], [fact(year, "2019-12-31", 4, 40), fact(nine, "2019-09-30", 3, 30)])
    row = revenue_rows(oracle, "2020-12-31", 9)[d("2019-12-31")]
    assert (row.value, row.reason, row.fq) == (None, "missing_ytd", 4)
    assert (row.method, row.value_since) == ("fy_minus_ytd3", d("2020-02-20"))
    three = revenue_rows(oracle, "2020-12-31", 9)[d("2019-09-30")]
    assert (three.value, three.reason, three.method) == (None, "missing_ytd", "ytd_diff")


@m2_4
def test_qt_t9_repeated_year() -> None:
    extra = Filing(
        "0001564590-18-009999",
        MSFT,
        "10-K/A",
        d("2017-06-30"),
        "0630",
        d("2018-05-01"),
        datetime(2018, 5, 1, 16, 5),
    )
    oracle = microsoft_with(extra, fact(extra, "2017-06-30", 4, 89_950 * MILLION))
    row = revenue_rows(oracle, "2018-05-15", MSFT)[d("2017-06-30")]
    assert (row.value, row.value_since) == (23_317 * MILLION, d("2017-08-02"))


@m2_4
def test_qt_t13_restated_pair_passes() -> None:
    extra = Filing(
        "0001564590-18-009998",
        MSFT,
        "10-Q/A",
        d("2016-03-31"),
        "0630",
        d("2018-08-01"),
        datetime(2018, 8, 1, 16, 5),
    )
    oracle = microsoft_with(extra, fact(extra, "2016-03-31", 3, 69_000 * MILLION))
    row = revenue_rows(oracle, "2018-08-03", MSFT)[d("2016-06-30")]
    assert (row.value, row.reason) == (22_154 * MILLION, None)


COMPANY_5 = [
    ("2020-02-20", [100, 100]),
    ("2021-02-18", [100, 100, 110]),
    ("2021-02-19", [100, "basis_unknown", 110, "basis_unknown"]),
    ("2021-11-05", [100, "basis_unknown", 60, "basis_unknown", 60]),
]


@m2_4
def test_qt_t12_sold_division() -> None:
    oracle = from_fixtures("toy_cal")
    for t, expected in COMPANY_5:
        rows = list(revenue_rows(oracle, t, 5).values())
        assert [row.reason or row.value for row in rows] == expected, t


@m2_4
@needs_sec_fixture
def test_qt_t11_year_identity() -> None:
    filings, facts = rows_of(*NAMES)
    oracle = make(filings, facts)
    ciks = {f.cik for f in filings}
    seen = 0
    for t in sorted({oracle.known_date(f.adsh) for f in filings}):
        known = oracle.as_of(t, ciks)
        for row in oracle.quarters(t, ciks):
            if row.method != "fy_minus_ytd3" or row.value is None:
                continue
            nine = date(row.ddate.year, row.ddate.month, 1)
            for _ in range(2):
                nine = date((nine - DAY).year, (nine - DAY).month, 1)
            key = (row.cik, row.item, nine - DAY, 3)
            used = oracle.as_of(row.value_since, [row.cik])[key][0]
            assert row.value + used == known[(row.cik, row.item, row.ddate, 4)][0]
            seen += 1
    assert seen > 10


@m2_4
def test_qt_8_applies_to_half_years() -> None:
    q1 = filing(1, "2020-05-06 16:05", "2020-03-31")
    q2 = filing(2, "2020-08-05 16:05", "2020-06-30")
    again = filing(3, "2020-09-16 16:05", "2020-06-30", form="10-Q/A")
    facts = [fact(q1, "2020-03-31", 1, 10), fact(q2, "2020-06-30", 2, 25)]
    changed = [*facts, fact(again, "2020-06-30", 2, 24)]
    oracle = make([q1, q2, again], changed)
    assert revenue_rows(oracle, "2020-09-15", 9)[d("2020-06-30")].value == 15
    row = revenue_rows(oracle, "2020-09-16", 9)[d("2020-06-30")]
    assert (row.value, row.reason, row.method) == (None, "basis_unknown", "ytd_diff")
    both = [*changed, fact(again, "2020-03-31", 1, 9)]
    row = revenue_rows(make([q1, q2, again], both), "2020-09-16", 9)[d("2020-06-30")]
    assert (row.value, row.reason) == (15, None)


@m2_4
def test_qt_8_short_number_not_known_before_counts_as_different() -> None:
    year = filing(1, "2020-02-20 16:05", "2019-12-31", form="10-K")
    nine = filing(2, "2020-03-20 16:05", "2019-09-30", form="10-Q/A")
    amended = filing(3, "2020-06-15 09:00", "2019-12-31", form="10-K/A")
    facts = [
        fact(year, "2019-12-31", 4, 40),
        fact(nine, "2019-09-30", 3, 30),
        fact(amended, "2019-12-31", 4, 41),
    ]
    row = revenue_rows(make([year, nine, amended], facts), "2020-06-15", 9)[d("2019-12-31")]
    assert (row.value, row.reason) == (11, None)


@m2_4
def test_qt_8_change_and_change_back_on_one_day() -> None:
    """On the day before, the year had the same value, so it was not restated."""
    nine = filing(1, "2019-11-06 16:05", "2019-09-30")
    year = filing(2, "2020-02-20 16:05", "2019-12-31", form="10-K")
    wrong = filing(3, "2020-06-15 09:00", "2019-12-31", form="10-K/A")
    right = filing(4, "2020-06-15 15:00", "2019-12-31", form="10-K/A")
    facts = [
        fact(nine, "2019-09-30", 3, 30),
        fact(year, "2019-12-31", 4, 40),
        fact(wrong, "2019-12-31", 4, 41),
        fact(right, "2019-12-31", 4, 40),
    ]
    row = revenue_rows(make([nine, year, wrong, right], facts), "2020-06-15", 9)[d("2019-12-31")]
    assert (row.value, row.reason, row.value_since) == (10, None, d("2020-06-15"))


@m2_4
def test_qt_8_looks_at_the_first_day_of_the_earlier_value() -> None:
    """The nine months changed between the first print of 40 and its repeat (QT-8, value_since)."""
    nine = filing(1, "2019-11-06 16:05", "2019-09-30")
    year = filing(2, "2020-02-20 16:05", "2019-12-31", form="10-K")
    repeat = filing(3, "2020-04-15 16:05", "2019-12-31", form="10-K/A")
    amended = filing(4, "2020-06-15 16:05", "2019-12-31", form="10-K/A")
    facts = [
        fact(nine, "2019-09-30", 3, 30),
        fact(year, "2019-12-31", 4, 40),
        fact(repeat, "2019-12-31", 4, 40),
        fact(repeat, "2019-09-30", 3, 29),
        fact(amended, "2019-12-31", 4, 39),
    ]
    oracle = make([nine, year, repeat, amended], facts)
    row = revenue_rows(oracle, "2020-04-15", 9)[d("2019-12-31")]
    assert (row.value, row.mixed_basis, row.value_since) == (10, True, d("2020-02-20"))
    row = revenue_rows(oracle, "2020-06-15", 9)[d("2019-12-31")]
    assert (row.value, row.mixed_basis, row.reason) == (10, False, None)


def two_years(prior: int, restated_nine: int | None, changed: str = "2021-02-19") -> Oracle:
    """Years 2019 and 2020; `prior` is the year 2019 as printed on `changed`."""
    filings = [
        filing(1, "2019-11-05 16:05", "2019-09-30"),
        filing(2, "2020-02-20 16:05", "2019-12-31", form="10-K"),
        filing(3, "2020-11-05 16:05", "2020-09-30"),
        filing(4, "2021-02-19 16:05", "2020-12-31", form="10-K"),
        filing(5, f"{changed} 16:00", "2019-12-31", form="10-K/A"),
    ]
    facts = [
        fact(filings[0], "2019-09-30", 3, 300),
        fact(filings[1], "2019-12-31", 4, 400),
        fact(filings[2], "2020-09-30", 3, 330),
        fact(filings[3], "2020-12-31", 4, 440),
        fact(filings[4], "2019-12-31", 4, prior),
    ]
    if restated_nine is not None:
        facts.append(fact(filings[2], "2019-09-30", 3, restated_nine))
    return make(filings, facts)


@m2_4
def test_qt_9_only_when_the_previous_year_changed_that_day() -> None:
    last = d("2020-12-31")
    assert revenue_rows(two_years(400, None), "2021-02-19", 9)[last].value == 110
    assert revenue_rows(two_years(390, None), "2021-02-19", 9)[last].reason == "basis_unknown"
    assert revenue_rows(two_years(390, 295), "2021-02-19", 9)[last].value == 110
    other_day = two_years(390, None, changed="2021-02-18")
    rows = revenue_rows(other_day, "2021-02-19", 9)
    assert rows[last].value == 110
    assert rows[d("2019-12-31")].reason == "basis_unknown"


@m2_4
def test_fc_4_no_fye_and_old_changes() -> None:
    blank = filing(1, "2020-05-06 16:05", "2020-03-31", fye=None)
    (row,) = make([blank], [fact(blank, "2020-03-31", 0, 5, "Assets")]).quarters(
        d("2020-12-31"), [9]
    )
    assert (row.reason, row.fy, row.value) == ("no_fye", None, None)
    old = filing(1, "2017-11-06 16:05", "2017-09-30", fye="0930", form="10-KT")
    for period, reason in [("2019-09-30", None), ("2019-08-31", "fye_changed")]:
        new = filing(2, "2019-11-06 16:05", period)
        (row, *_) = make([old, new], [fact(new, "2019-09-30", 1, 5)]).quarters(d("2019-12-31"), [9])
        assert row.reason == reason, period


@m2_4
@pytest.mark.parametrize("form", ["10-KT", "10-QT", "10-KT/A", "10-QT/A"])
def test_fc_4_transition_form_alone(form: str) -> None:
    one = filing(1, "2019-05-06 16:05", "2019-03-31", form=form)
    (row,) = make([one], [fact(one, "2019-03-31", 1, 5)]).quarters(d("2019-12-31"), [9])
    assert (row.reason, row.value) == ("fye_changed", None)


@m2_4
def test_fc_1_latest_filing_with_a_year_end() -> None:
    first = filing(1, "2019-05-06 16:05", "2019-03-31")
    blank = filing(2, "2019-08-05 16:05", "2019-06-30", fye=None)
    oracle = make([first, blank], [fact(blank, "2019-06-30", 1, 5)])
    (row,) = oracle.quarters(d("2019-12-31"), [9])
    assert (row.fy, row.fq, row.value) == (2019, 2, 5)


@m2_4
def test_qt_3_shorter_number_is_the_one_known_then() -> None:
    oracle = from_fixtures("msft_fy2017")
    row = revenue_rows(oracle, "2018-05-15", MSFT)[d("2017-06-30")]
    assert row.value != (89_950 - 70_966) * MILLION


@m2_4
def test_exact_arithmetic_beyond_28_digits() -> None:
    nine = filing(1, "2019-11-06 16:05", "2019-09-30")
    year = filing(2, "2020-02-20 16:05", "2019-12-31", form="10-K")
    big = "999999999999999999999999.9999"
    facts = [fact(nine, "2019-09-30", 3, "-" + big), fact(year, "2019-12-31", 4, big)]
    row = revenue_rows(make([nine, year], facts), "2020-02-20", 9)[d("2019-12-31")]
    assert row.value == Decimal("1999999999999999999999999.9998")


# Trailing twelve months (SPEC 11)


TTM = [
    ("toy_a", 1, "2019-11-12", "2019-09-30", None, None, None, None, "missing_quarter"),
    ("toy_a", 1, "2020-02-20", "2019-12-31", 470, "fy", None, False, None),
    ("toy_a", 1, "2020-05-07", "2020-03-31", 460, "sum4", 462, True, None),
    ("toy_a", 1, "2020-06-15", "2020-03-31", None, None, None, None, "missing_quarter"),
    ("toy_cal", 2, "2020-12-31", "2020-01-31", 230, "fy", None, False, None),
    ("msft_fy2017", MSFT, "2018-02-15", "2017-12-31", 98_863, "sum4", 95_652, True, None),
    ("msft_fy2017", MSFT, "2018-05-15", "2018-03-31", 103_592, "sum4", 99_259, True, None),
    ("msft_fy2017", MSFT, "2018-08-03", "2018-06-30", 110_360, "fy", None, False, None),
    ("adbe_fy2025", ADBE, "2025-12-31", "2025-08-31", 23_181, "sum4", 23_181, False, None),
    ("adbe_fy2025", ADBE, "2026-01-14", "2025-08-31", 23_181, "sum4", 23_181, False, None),
    ("adbe_fy2025", ADBE, "2026-01-15", "2025-11-30", 23_769, "fy", None, False, None),
]


@m2_4
@pytest.mark.parametrize("row", TTM, ids=lambda row: f"{row[0]}-{row[2]}")
def test_tt_t1(row: tuple) -> None:
    name, cik, t, ddate, value, method, forward, broken, reason = row
    scale = MILLION if cik > 1000 else 1
    answer = from_fixtures(name).ttm(d(t), cik, "revenue")
    assert answer is not None
    assert (answer.cik, answer.ddate) == (cik, d(ddate))
    assert answer.value == (None if value is None else value * scale)
    assert answer.rollforward == (None if forward is None else forward * scale)
    assert (answer.method, answer.basis_break, answer.reason) == (method, broken, reason)


@m2_4
def test_tt_t2_stock_items_and_nothing_known() -> None:
    one = filing(1, "2020-05-06 16:05", "2020-03-31")
    oracle = make([one], [fact(one, "2020-03-31", 0, 70, "Assets")])
    assert oracle.ttm(d("2020-12-31"), 9, "total_assets") is None
    assert oracle.ttm(d("2020-12-31"), 9, "revenue") is None
    assert oracle.ttm(d("2020-12-31"), 8, "revenue") is None


@m2_4
def test_tt_1_refused_fourth_quarter_gives_the_year() -> None:
    answer = from_fixtures("toy_cal").ttm(d("2021-02-19"), 5, "revenue")
    assert answer is not None
    assert (answer.ddate, answer.value, answer.method) == (d("2020-12-31"), 240, "fy")
    assert (answer.rollforward, answer.basis_break, answer.reason) == (None, False, None)


@m2_4
def test_tt_4_rollforward_uses_what_is_known_at_t() -> None:
    filings, facts = rows_of("toy_a")
    late = Filing(
        "0000000001-19-000007",
        1,
        "10-Q/A",
        d("2020-03-31"),
        "1231",
        d("2020-05-20"),
        datetime(2020, 5, 20, 16, 5),
    )
    oracle = make([*filings, late], [*facts, fact(late, "2019-03-31", 1, 97)])
    answer = oracle.ttm(d("2020-05-19"), 1, "revenue")
    assert answer is not None
    assert (answer.value, answer.rollforward) == (460, 462)
    answer = oracle.ttm(d("2020-05-20"), 1, "revenue")
    assert answer is not None
    assert (answer.value, answer.rollforward, answer.basis_break) == (460, 463, True)


@m2_4
def test_tt_calendar_codes() -> None:
    oracle = from_fixtures("toy_cal")
    assert oracle.ttm(d("2020-12-31"), 4, "revenue") is None
    answer = oracle.ttm(d("2020-12-31"), 3, "revenue")
    assert answer is not None
    assert (answer.ddate, answer.reason) == (d("2019-06-30"), "missing_quarter")


# Comparison with the SQL (OR-T4, QT-T10, TT-T3)


def dates_of(oracle: Oracle, filings: list[Filing]) -> list[date]:
    days = {oracle.known_date(f.adsh) for f in filings}
    return sorted(days | {day - DAY for day in days} | {day + DAY for day in days})


def sql_as_of(db, t: date, ciks: list[int]) -> dict:
    rows = db.execute(
        "select cik, item, ddate, qtrs, value, adsh, known_date, value_since, first_known,"
        " n_versions from core.as_of(%s, %s)",
        (t, ciks),
    ).fetchall()
    answer = {tuple(row[:4]): tuple(row[4:]) for row in rows}
    assert len(answer) == len(rows)
    return answer


def sql_quarters(db, t: date, ciks: list[int]) -> list[Quarter]:
    rows = db.execute(
        "select cik, item, fy, fq, ddate, value, method, value_since, mixed_basis, reason"
        " from core.quarters(%s, %s) order by cik, item, ddate",
        (t, ciks),
    ).fetchall()
    return [Quarter(*row) for row in rows]


SETS = [
    pytest.param(names, id=label, marks=[needs_sec_fixture] if NAMES[0] in names else [])
    for label, names in [*((name, [name]) for name in NAMES), ("all", NAMES)]
]


@m2_4
@pytest.mark.parametrize("names", SETS)
def test_or_t4_as_of_equals_sql(load_fixtures, names: list[str]) -> None:
    db = load_fixtures(*names)
    filings, facts = rows_of(*names)
    oracle = make(filings, facts)
    ciks = sorted({f.cik for f in filings})
    for adsh, known in db.execute("select adsh, known_date from core.filing_clock").fetchall():
        assert oracle.known_date(adsh) == known
    compared = 0
    for t in dates_of(oracle, filings):
        expected = oracle.as_of(t, ciks)
        assert sql_as_of(db, t, ciks) == expected, t
        compared += len(expected)
    assert compared > 0


@m2_6
@pytest.mark.parametrize("names", SETS)
def test_qt_t10_quarters_equal_sql(load_fixtures, names: list[str]) -> None:
    db = load_fixtures(*names)
    filings, facts = rows_of(*names)
    oracle = make(filings, facts)
    ciks = sorted({f.cik for f in filings})
    for t in dates_of(oracle, filings):
        assert sql_quarters(db, t, ciks) == oracle.quarters(t, ciks), t


@m2_6
@pytest.mark.parametrize("names", SETS)
def test_tt_t3_ttm_equals_sql(load_fixtures, names: list[str]) -> None:
    db = load_fixtures(*names)
    filings, facts = rows_of(*names)
    oracle = make(filings, facts)
    ciks = sorted({f.cik for f in filings})
    for t in dates_of(oracle, filings):
        for item in (*FLOWS, "cash"):
            rows = db.execute(
                "select cik, ddate, value, method, rollforward, basis_break, reason"
                " from core.ttm(%s, %s, %s) order by cik",
                (t, ciks, item),
            ).fetchall()
            answers = [oracle.ttm(t, cik, item) for cik in ciks]
            expected = [
                (a.cik, a.ddate, a.value, a.method, a.rollforward, a.basis_break, a.reason)
                for a in answers
                if a is not None
            ]
            assert rows == expected, (t, item)
