"""Property tests on random filings and dates: P1 to P7 (step 2.5), P8 and P9 (step 2.6).

Every example fills the test database inside the transaction of the test, so nothing is kept.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest
import spec_support as s
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st
from spec_support import D, Doc, Num, adsh_of

CLOSED = s.closed_days()
WINDOW = [D("2019-10-01") + dt.timedelta(days=i) for i in range(183)]
TIMES = [
    dt.time(6, 1),
    dt.time(16, 5),
    dt.time(17, 29),
    dt.time(17, 30),
    dt.time(17, 31),
    dt.time(21, 0),
]
FORMS = ["10-Q", "10-Q", "10-Q/A", "10-K", "10-K/A"]
VALUES = [Decimal(v) for v in ("100", "98", "110", "-5")]
TAGS = [s.REVENUES, s.SALES, "NetIncomeLoss", "ProfitLoss", "Assets"]
ENDS = [D("2019-06-30"), D("2019-09-30"), D("2019-12-31")]
SIBLING = {s.REVENUES: s.SALES, s.SALES: s.REVENUES, "NetIncomeLoss": "ProfitLoss"}
# Closed weekdays and the days before them, where the calendar matters.
NEAR_CLOSED = [
    day for day in WINDOW if {day, day + dt.timedelta(days=1)} & {d for d in CLOSED if d in WINDOW}
]
per_example = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


@pytest.mark.m2_5
def test_window_contains_closed_weekdays() -> None:
    assert sum(day in CLOSED for day in WINDOW) >= 5


nums = st.builds(
    lambda tag, end, qtrs, value: Num(tag, end, 0 if tag == "Assets" else qtrs, value),
    st.sampled_from(TAGS),
    st.sampled_from(ENDS),
    st.sampled_from([1, 1, 2, 3, 4]),
    st.sampled_from(VALUES),
)


@st.composite
def stores(draw: Any) -> list[Doc]:
    """1 to 3 companies and 1 to 10 filings inside half a year."""
    companies = draw(st.integers(1, 3))
    # A few days are shared, so that two filings on one day are not rare.
    one_day = st.sampled_from(WINDOW) | st.sampled_from(NEAR_CLOSED)
    days = draw(st.lists(one_day, min_size=1, max_size=6))
    docs: list[Doc] = []
    for number in range(1, draw(st.integers(1, 10)) + 1):
        cik = draw(st.integers(1, companies))
        day = draw(st.sampled_from(days))
        shift = draw(st.sampled_from([0, 0, 0, 1, 2, 5, -1, -2]))
        facts = draw(
            st.lists(nums, min_size=1, max_size=5, unique_by=lambda n: (n.tag, n.ddate, n.qtrs))
        )
        other = SIBLING.get(facts[0].tag)
        if other and draw(st.booleans()):
            extra = Num(other, facts[0].ddate, facts[0].qtrs, draw(st.sampled_from(VALUES)))
            if (extra.tag, extra.ddate, extra.qtrs) not in {
                (n.tag, n.ddate, n.qtrs) for n in facts
            }:
                facts.append(extra)
        docs.append(
            Doc(
                adsh_of(cik, draw(st.integers(1, 99)) * 100 + number),
                cik,
                draw(st.sampled_from(FORMS)),
                draw(st.sampled_from(ENDS)),
                dt.datetime.combine(day, draw(st.sampled_from(TIMES))),
                tuple(facts),
                filed=day + dt.timedelta(days=shift),
                fye=draw(st.sampled_from(["1231", "1231", "1231", "0930", None])),
            )
        )
    return docs


def known(item: Doc) -> dt.date:
    return s.known_date(item.accepted, item.filed_day, CLOSED)


def interesting_dates(docs: Sequence[Doc]) -> list[dt.date]:
    """Every known_date with the day before, and every acceptance day."""
    one = dt.timedelta(days=1)
    found = {known(d) for d in docs} | {known(d) - one for d in docs}
    return sorted(found | {d.accepted.date() for d in docs})


def dates_of(docs: Sequence[Doc]) -> st.SearchStrategy[dt.date]:
    return st.sampled_from(interesting_dates(docs)) | st.sampled_from(WINDOW)


COMPANIES = [1, 2, 3]

# The generator


SITUATIONS = (
    "evening acceptance",
    "acceptance at 17:30",
    "filed after the acceptance day",
    "filed before the acceptance day",
    "closed weekday skipped",
    "amended form",
    "two tags of one item in one filing",
    "restatement",
    "unchanged repeat",
    "same-day pair",
)


def situations(docs: Sequence[Doc]) -> set[str]:
    found = set()
    by_key: dict[tuple, list[tuple]] = {}
    for d in docs:
        if d.accepted.time() >= dt.time(17, 30):
            found.add("evening acceptance")
        if d.accepted.time() == dt.time(17, 30):
            found.add("acceptance at 17:30")
        if d.filed_day > d.accepted.date():
            found.add("filed after the acceptance day")
        if d.filed_day < d.accepted.date():
            found.add("filed before the acceptance day")
        passed = (d.accepted.date() + dt.timedelta(days=i) for i in range(8))
        if any(day in CLOSED and day < known(d) for day in passed):
            found.add("closed weekday skipped")
        if d.form.endswith("/A"):
            found.add("amended form")
        best: dict[tuple, tuple] = {}
        seen: set[tuple] = set()
        for n in d.nums:
            item, rank = s.ITEM_TAGS[n.tag]
            key = (d.cik, item, n.ddate, n.qtrs)
            if key in seen:
                found.add("two tags of one item in one filing")
            seen.add(key)
            if key not in best or rank < best[key][0]:
                best[key] = (rank, n.value)
        for key, (_, value) in best.items():
            by_key.setdefault(key, []).append((known(d), d.accepted, d.adsh, value))
    for versions in by_key.values():
        versions.sort()
        for a, b in pairwise(versions):
            found.add("unchanged repeat" if a[3] == b[3] else "restatement")
    days = Counter((d.cik, known(d)) for d in docs)
    if any(count > 1 for count in days.values()):
        found.add("same-day pair")
    return found


@pytest.mark.m2_5
def test_generator_reaches_every_situation(capsys: pytest.CaptureFixture[str]) -> None:
    """Over 300 examples each situation occurs in more than 30 of them."""
    counts: Counter[str] = Counter()
    examples = 0

    @settings(max_examples=300, database=None, phases=[Phase.generate], deadline=None)
    @given(stores())
    def collect(docs: list[Doc]) -> None:
        nonlocal examples
        examples += 1
        counts.update(situations(docs))

    collect()
    with capsys.disabled():
        print(f"\ngenerator over {examples} examples:")
        for name in SITUATIONS:
            print(f"  {counts[name]:4d} {name}")
    assert examples >= 250
    assert set(counts) <= set(SITUATIONS)
    assert {name for name in SITUATIONS if counts[name] <= 30} == set()


# P1 to P7


@pytest.fixture
def base(load_fixtures):
    """The test database with the closed days of the fixture."""
    return load_fixtures()


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_p1_p7_no_later_fact_and_bookkeeping(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    t = data.draw(dates_of(docs))
    clock = {d.adsh: known(d) for d in docs}
    period = {(d.adsh): d.nums for d in docs}
    for key, answer in s.as_of(base, t, COMPANIES).items():
        _, adsh, known_on, since, first, n_versions = answer
        assert known_on == clock[adsh] <= t
        assert first <= since <= known_on
        assert n_versions >= 1
        assert (n_versions == 1) <= (first == since == known_on)
        assert any((n.ddate, n.qtrs) == key[2:] for n in period[adsh])


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_p2_equals_the_oracle(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    reference = s.make_oracle(docs, CLOSED)
    for d in docs:
        assert reference.known_date(d.adsh) == known(d)
    for t in {data.draw(dates_of(docs)), max(known(d) for d in docs)}:
        assert s.as_of(base, t, COMPANIES) == reference.as_of(t, COMPANIES)


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_p3_truncation(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    t = data.draw(dates_of(docs))
    before = s.as_of(base, t, COMPANIES)
    s.store(base, [d for d in docs if known(d) <= t])
    assert s.as_of(base, t, COMPANIES) == before


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_p4_keys_only_grow(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    t1, t2 = sorted((data.draw(dates_of(docs)), data.draw(dates_of(docs))))
    assert s.as_of(base, t1, COMPANIES).keys() <= s.as_of(base, t2, COMPANIES).keys()


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_p5_load_order(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    t = data.draw(dates_of(docs))
    before = s.as_of(base, t, COMPANIES)
    other = data.draw(st.permutations(docs))
    cut = data.draw(st.integers(0, len(other)))
    s.empty(base)
    for number, batch in enumerate((other[:cut], other[cut:])):
        s.insert(base, [d.with_nums(reversed(d.nums)) for d in batch], name=f"batch {number}")
    s.refresh(base)
    assert s.as_of(base, t, COMPANIES) == before


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_p6_quiet_days(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    days = sorted({known(d) for d in docs})
    start = data.draw(st.sampled_from(days))
    later = [day for day in days if day > start]
    quiet_until = (later[0] - dt.timedelta(days=1)) if later else start + dt.timedelta(days=30)
    end = data.draw(st.dates(start, quiet_until))
    assert s.as_of(base, start, COMPANIES) == s.as_of(base, end, COMPANIES)


@pytest.mark.m2_5
@per_example
@given(data=st.data(), docs=stores())
def test_ao_7_union_of_companies(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    t = data.draw(dates_of(docs))
    everything = s.as_of(base, t, COMPANIES)
    apart: dict = {}
    for cik in COMPANIES:
        apart |= s.as_of(base, t, [cik])
    assert apart == everything


# P8 and P9: two fiscal years of one company


YEAR_ENDS = {"1231": 12, "0630": 6, "0131": 1}


@st.composite
def fiscal_stores(draw: Any) -> list[Doc]:
    """Quarterly and annual filings over two years, with restatements, gaps and changed calendars.

    Comparatives repeat the year before, changed or not; a 10-K/A changes a year alone or with its
    nine months.
    """
    fye = draw(st.sampled_from(sorted(YEAR_ENDS)))
    month = YEAR_ENDS[fye]
    first_year_end = s.month_end(dt.date(2018, month, 1))
    tag = draw(st.sampled_from([s.REVENUES, s.CASH_FLOW]))
    amounts = st.integers(50, 60)
    single = {
        (year, fq): draw(amounts) for year in (0, 1) for fq in (1, 2, 3, 4)
    }  # discrete quarters on the first basis
    docs: list[Doc] = []

    def total(year: int, fq: int) -> int:
        return sum(single[year, i] for i in range(1, fq + 1))

    number = 0
    for year in (0, 1):
        for fq in (1, 2, 3, 4):
            if draw(st.integers(0, 9)) == 0:
                continue  # a filing that is not in the data
            number += 1
            end = s.month_end(first_year_end, 12 * year + 3 * fq)
            accepted = dt.datetime.combine(
                end + dt.timedelta(days=draw(st.integers(25, 80))),
                draw(st.sampled_from([dt.time(9), dt.time(17, 30), dt.time(18)])),
            )
            nums = []
            if fq == 4 or tag == s.CASH_FLOW:
                nums.append(Num(tag, end, fq, Decimal(total(year, fq))))
            else:
                nums.append(Num(tag, end, 1, Decimal(single[year, fq])))
                if fq > 1:
                    nums.append(Num(tag, end, fq, Decimal(total(year, fq))))
            if year == 1 and draw(st.booleans()):
                shift = draw(st.sampled_from([0, 0, 1, -2]))
                before = s.month_end(end, -12)
                nums.append(Num(tag, before, fq, Decimal(total(0, fq) + shift)))
            this_fye = fye
            form = "10-K" if fq == 4 else "10-Q"
            trouble = draw(st.integers(0, 19))
            if trouble == 0:
                this_fye = draw(st.sampled_from(["0930", "1130"]))
            elif trouble == 1:
                form += "T"
            elif trouble == 2:
                off = s.month_end(end, 1)
                nums.append(Num(tag, off, 1, Decimal(7)))
            docs.append(Doc(adsh_of(1, number), 1, form, end, accepted, tuple(nums), fye=this_fye))
            if fq >= 3 and draw(st.integers(0, 2)) == 0:
                number += 1
                again = [Num(tag, end, fq, Decimal(total(year, fq) + draw(st.integers(-1, 1))))]
                if fq == 4 and draw(st.booleans()):
                    nine = s.month_end(end, -3)
                    again.append(
                        Num(tag, nine, 3, Decimal(total(year, 3) + draw(st.integers(-1, 1))))
                    )
                docs.append(
                    Doc(
                        adsh_of(1, number),
                        1,
                        "10-K/A" if fq == 4 else "10-Q/A",
                        end,
                        accepted + dt.timedelta(days=draw(st.integers(0, 200))),
                        tuple(again),
                        fye=fye,
                    )
                )
    if not docs:
        docs.append(Doc(adsh_of(1, 99), 1, "10-Q", first_year_end, dt.datetime(2018, 8, 1, 9)))
    return docs


def versions_of(docs: Sequence[Doc]) -> dict[tuple, list[tuple]]:
    """(item, ddate, qtrs) -> versions (known_date, accepted, adsh, value), oldest first."""
    found: dict[tuple, list[tuple]] = {}
    for d in docs:
        for n in d.nums:
            key = (s.ITEM_TAGS[n.tag][0], n.ddate, n.qtrs)
            found.setdefault(key, []).append((known(d), d.accepted, d.adsh, n.value))
    for rows in found.values():
        rows.sort()
    return found


def answer_at(versions: Sequence[tuple], t: dt.date) -> tuple[Decimal, dt.date, dt.date] | None:
    """(value, value_since, first_known) of the known versions (AO-3 to AO-6)."""
    rows = [v for v in versions if v[0] <= t]
    if not rows:
        return None
    since = rows[-1]
    for row in reversed(rows):
        if row[3] != since[3]:
            break
        since = row
    return rows[-1][3], since[0], rows[0][0]


def calendar_code(docs: Sequence[Doc], t: dt.date, ddate: dt.date) -> str | None:
    """FC-1, FC-2 and FC-4 of one company."""
    seen = sorted((d for d in docs if known(d) <= t), key=lambda d: (known(d), d.accepted, d.adsh))
    with_fye = [d for d in seen if d.fye]
    if not with_fye:
        return "no_fye"
    limit = s.month_end(max(d.period for d in seen), -24)
    recent = [d for d in seen if d.period > limit]
    months = {d.fye[:2] for d in recent if d.fye}
    if len(months) > 1 or any(d.form.removesuffix("/A") in ("10-KT", "10-QT") for d in recent):
        return "fye_changed"
    k = (ddate.month - int(with_fye[-1].fye[:2])) % 12
    return None if k % 3 == 0 else "off_calendar"


def basis_code(
    versions: dict[tuple, list[tuple]],
    t: dt.date,
    item: str,
    ddate: dt.date,
    length: int,
    day: dt.date | None = None,
) -> str | None:
    """QT-8 for the longer number at `ddate`, on its value_since or on `day`."""
    longer = versions.get((item, ddate, length), [])
    shorter = versions.get((item, s.month_end(ddate, -3), length - 1), [])
    now = answer_at(longer, t)
    if now is None:
        return None
    a = day or now[1]
    earlier = answer_at(longer, a - dt.timedelta(days=1))
    on_a = answer_at(longer, a)
    if earlier is None or on_a is None or earlier[0] == on_a[0]:
        return None
    new = answer_at(shorter, a)
    old = answer_at(shorter, earlier[1])
    if (None if new is None else new[0]) == (None if old is None else old[0]):
        return "basis_unknown"
    return None


def expected_code(docs: Sequence[Doc], q: s.Q, t: dt.date) -> str | None:
    """The refusal that SPEC 9 and 10 ask for."""
    code = calendar_code(docs, t, q.ddate)
    if code:
        return code
    if q.method == "reported":
        return None
    versions = versions_of(docs)
    length = 4 if q.method == "fy_minus_ytd3" else q.fq
    now = answer_at(versions[q.item, q.ddate, length], t)
    a = now[1]
    shorter = versions.get((q.item, s.month_end(q.ddate, -3), length - 1), [])
    if answer_at(shorter, a) is None:
        return "missing_ytd"
    if basis_code(versions, t, q.item, q.ddate, length):
        return "basis_unknown"
    if length == 4 and now[1] == now[2]:
        before = s.month_end(q.ddate, -12)
        previous = versions.get((q.item, before, 4), [])
        nine = versions.get((q.item, s.month_end(before, -3), 3), [])
        if (
            answer_at(previous, a)
            and answer_at(nine, a)
            and basis_code(versions, a, q.item, before, 4, day=a)
        ):
            return "basis_unknown"
    return None


def fiscal_dates(docs: Sequence[Doc]) -> list[dt.date]:
    return sorted({known(d) for d in docs})


@pytest.mark.m2_6
@per_example
@given(docs=fiscal_stores())
def test_p8_fourth_quarter_identity(base, docs: list[Doc]) -> None:
    s.store(base, docs)
    versions = versions_of(docs)
    for t in fiscal_dates(docs):
        for q in s.quarters(base, t, [1]).values():
            if q.value is None:
                continue
            assert q.value_since <= t
            if q.method == "reported":
                now = answer_at(versions[q.item, q.ddate, 1], t)
                assert (q.value, q.value_since) == now[:2]
                continue
            length = 4 if q.method == "fy_minus_ytd3" else q.fq
            year = answer_at(versions[q.item, q.ddate, length], t)
            key = (q.item, s.month_end(q.ddate, -3), length - 1)
            used = answer_at(versions[key], year[1])
            assert q.value_since == year[1]
            assert used[2] <= year[1] <= t
            assert q.value + used[0] == year[0]
            now = answer_at(versions[key], t)
            assert q.mixed_basis == (now[0] != used[0])


@pytest.mark.m2_6
@per_example
@given(docs=fiscal_stores())
def test_p9_no_value_where_a_code_is_due(base, docs: list[Doc]) -> None:
    s.store(base, docs)
    for t in fiscal_dates(docs):
        for q in s.quarters(base, t, [1]).values():
            assert (q.value is None) == (q.reason is not None)
            assert q.reason == expected_code(docs, q, t), (t, q)
            if q.reason:
                assert q.mixed_basis is False
            if q.reason in ("no_fye", "fye_changed", "off_calendar"):
                assert (q.fy, q.fq, q.method, q.value_since) == (None, None, None, None)


@pytest.mark.m2_6
@per_example
@given(docs=fiscal_stores())
def test_p9_equals_the_oracle(base, docs: list[Doc]) -> None:
    s.store(base, docs)
    reference = s.make_oracle(docs, CLOSED)
    for t in fiscal_dates(docs):
        assert s.quarters(base, t, [1]) == s.oracle_quarters(reference.quarters(t, [1])), t
        for item in ("revenue", "operating_cash_flow"):
            row = s.oracle_ttm(reference.ttm(t, 1, item))
            assert s.ttm(base, t, [1], item) == ({} if row is None else {1: row}), (t, item)


@pytest.mark.m2_6
@per_example
@given(data=st.data(), docs=fiscal_stores())
def test_p3_truncation_of_quarters(base, data, docs: list[Doc]) -> None:
    s.store(base, docs)
    t = data.draw(st.sampled_from(fiscal_dates(docs)))
    before = (s.quarters(base, t, [1]), s.ttm(base, t, [1], "revenue"))
    s.store(base, [d for d in docs if known(d) <= t])
    assert (s.quarters(base, t, [1]), s.ttm(base, t, [1], "revenue")) == before


@pytest.mark.m2_6
def test_fiscal_generator_reaches_every_code(base, capsys: pytest.CaptureFixture[str]) -> None:
    """Over 300 examples every method and every refusal of SPEC 9 occurs in more than 10."""
    counts: Counter[str] = Counter()

    @settings(max_examples=300, database=None, phases=[Phase.generate], deadline=None)
    @given(fiscal_stores())
    def collect(docs: list[Doc]) -> None:
        s.store(base, docs)
        found = set()
        for t in fiscal_dates(docs):
            for q in s.quarters(base, t, [1]).values():
                found.add(q.reason or q.method)
                if q.mixed_basis:
                    found.add("mixed_basis")
        counts.update(found)

    collect()
    with capsys.disabled():
        print("\nfiscal generator over 300 examples:")
        for name, count in sorted(counts.items()):
            print(f"  {count:4d} {name}")
    wanted = {"reported", "ytd_diff", "fy_minus_ytd3", "mixed_basis", "fye_changed"}
    wanted |= {"off_calendar", "missing_ytd", "basis_unknown"}
    assert {name for name in wanted if counts[name] <= 10} == set()
