"""Full-store tests FS-T1 to FS-T5 (TESTING 9): `uv run pytest -q -m full_store`.

They read the main database and write reports/full_store.csv. Nothing else is changed.
"""

from __future__ import annotations

import datetime as dt
import json
import random
import statistics
import time
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
import spec_support as s
from panel_support import expected_features, same
from spec_support import ROOT, D

pytestmark = [pytest.mark.full_store, pytest.mark.m2_10]
SEED = 20261130
FIRST, LAST = D("2011-06-30"), D("2026-09-30")
REFERENCE_DAYS = ROOT / "reference" / "edgar_closed_days.csv"


def random_dates(rng: random.Random, n: int) -> list[dt.date]:
    return [FIRST + dt.timedelta(days=rng.randint(0, (LAST - FIRST).days)) for _ in range(n)]


def companies(store) -> list[int]:
    return [
        row[0]
        for row in store.execute("select distinct cik from core.filing_clock order by 1").fetchall()
    ]


def reference_days() -> frozenset[dt.date]:
    """The closed days of the committed reference file, not of ref.closed_day."""
    if not REFERENCE_DAYS.exists():
        pytest.skip("not built yet: needs SEC_USER_AGENT")
    return s.closed_days(REFERENCE_DAYS)


RAW_NUMBERS = """
select f.cik, f.adsh, f.accepted, f.filed, n.tag, n.ddate, n.qtrs, n.value
  from raw.filing f
  join raw.num n
    on n.filing_id = f.filing_id
 where f.cik = any(%(ciks)s)
   and f.filed <= %(t)s
   and f.accepted < %(t)s::date + 1
"""


def raw_answers(
    store, t: dt.date, ciks: list[int], closed: frozenset[dt.date]
) -> tuple[dict[str, dt.date], dict[s.Key, s.Answer]]:
    """as_of(t) of some companies computed again from raw.filing and raw.num alone.

    Known dates by KA-1 to KA-4 with the given closed days; in each filing the tag of the smallest
    rank (IT-1); versions ordered by known date, acceptance and accession; one answer per key by
    AO-1 to AO-6. A filing with a filed date or an acceptance day after t cannot be known at t
    (KA-1 to KA-3), so it is not read. Returns the known date of every filing read, and the answers.
    """
    clock: dict[str, dt.date] = {}
    best: dict[tuple, tuple] = {}
    for cik, adsh, accepted, filed, tag, ddate, qtrs, value in store.execute(
        RAW_NUMBERS, {"ciks": ciks, "t": t}
    ):
        if adsh not in clock:
            clock[adsh] = s.known_date(accepted, filed, closed)
        if clock[adsh] > t or tag not in s.ITEM_TAGS:
            continue
        item, rank = s.ITEM_TAGS[tag]
        key = (adsh, item, ddate, qtrs)
        if key not in best or rank < best[key][0]:
            best[key] = (rank, cik, accepted, value)
    versions: dict[s.Key, list[tuple]] = defaultdict(list)
    for (adsh, item, ddate, qtrs), (_, cik, accepted, value) in best.items():
        versions[cik, item, ddate, qtrs].append((clock[adsh], accepted, adsh, value))
    answers: dict[s.Key, s.Answer] = {}
    for key, found in versions.items():
        found.sort()
        known_on, _, adsh, value = found[-1]
        since = known_on
        for version in reversed(found):
            if version[3] != value:
                break
            since = version[0]
        answers[key] = (value, adsh, known_on, since, found[0][0], len(found))
    return clock, answers


def test_fs_t1_no_later_fact(store, record) -> None:
    """P1 and P7 on 1,000 random dates with 20 random companies each.

    The expected answers are computed again from raw.filing and raw.num with SPEC 6 to 8 and the
    closed days of the reference file (`raw_answers`); nothing is read from core.filing_clock or
    core.fact_version. P1 is judged by the known date of each answer's filing computed that way,
    P7 on the store's columns, and every answer of the store must equal the one computed again.
    """
    closed = reference_days()
    rng = random.Random(SEED)
    ciks = [row[0] for row in store.execute("select distinct cik from raw.filing order by 1")]
    facts = later = bookkeeping = differ = 0
    for t in random_dates(rng, 1000):
        chosen = rng.sample(ciks, 20)
        answers = s.as_of(store, t, chosen)
        clock, expected = raw_answers(store, t, chosen, closed)
        facts += len(answers)
        for _, adsh, known_on, since, first, n_versions in answers.values():
            later += clock.get(adsh, dt.date.max) > t
            bookkeeping += not (first <= since <= known_on <= t and n_versions >= 1)
        wrong = sorted(
            k for k in answers.keys() | expected.keys() if answers.get(k) != expected.get(k)
        )
        differ += len(wrong)
        for key in wrong[:5]:
            print(t, key, "store", answers.get(key), "raw rows", expected.get(key))
    record("FS-T1", "dates", 1000)
    record("FS-T1", "answers", facts)
    record("FS-T1", "later_facts", later)
    record("FS-T1", "bookkeeping", bookkeeping)
    record("FS-T1", "mismatches", differ)
    assert facts > 0
    assert (later, bookkeeping, differ) == (0, 0, 0)


def cohort_companies(store) -> list[int]:
    rows = store.execute("select distinct cik from report.cohort_member order by 1").fetchall()
    if not rows:
        pytest.skip("no cohort is built yet (step 2.7)")
    return [row[0] for row in rows]


FLOWS = tuple(item for item, (kind, _, _) in s.ITEMS.items() if kind == "F")


def compare_with_oracle(store, test: str, record, samples, folder: Path) -> None:
    """as_of, quarters and ttm of (date, companies) samples against the oracle, every field.

    The oracle reads exported raw rows.
    """
    from asfiled.core import oracle
    from asfiled.fixture import export_oracle

    closed = frozenset(row[0] for row in store.execute("select day from ref.closed_day").fetchall())
    compared, differ = dict.fromkeys(("answers", "quarters", "ttm"), 0), 0
    for number, (t, chosen) in enumerate(samples):
        export_oracle(store, chosen, folder / str(number))
        filings, facts = oracle.read_fsds(folder / str(number), s.ITEM_TAGS)
        reference = oracle.Oracle(filings, facts, s.ITEM_TAGS, closed)
        pairs = [
            ("answers", reference.as_of(t, chosen), s.as_of(store, t, chosen)),
            (
                "quarters",
                s.oracle_quarters(reference.quarters(t, chosen)),
                s.quarters(store, t, chosen),
            ),
        ]
        for item in FLOWS:
            expected = {cik: s.oracle_ttm(reference.ttm(t, cik, item)) for cik in chosen}
            expected = {cik: row for cik, row in expected.items() if row is not None}
            pairs.append(("ttm", expected, s.ttm(store, t, chosen, item)))
        for name, expected, found in pairs:
            compared[name] += len(expected | found)
            wrong = [k for k in expected.keys() | found.keys() if expected.get(k) != found.get(k)]
            differ += len(wrong)
            for key in wrong[:5]:
                print(t, name, key, "oracle", expected.get(key), "store", found.get(key))
    record(test, "dates", len(samples))
    for name, count in compared.items():
        record(test, name, count)
    record(test, "mismatches", differ)
    assert all(compared.values())
    assert differ == 0


def test_fs_t2_equals_the_oracle(store, record, tmp_path: Path) -> None:
    """P2 on 100 random dates with 5 companies each."""
    rng = random.Random(SEED + 2)
    ciks = companies(store)
    samples = [(t, sorted(rng.sample(ciks, 5))) for t in random_dates(rng, 100)]
    compare_with_oracle(store, "FS-T2", record, samples, tmp_path)


def test_fs_t6_cohort_companies_equal_the_oracle(store, record, tmp_path: Path) -> None:
    """The same on 150 random dates with 5 companies each that were ever in a cohort."""
    rng = random.Random(SEED + 6)
    ciks = cohort_companies(store)
    samples = [(t, sorted(rng.sample(ciks, 5))) for t in random_dates(rng, 150)]
    compare_with_oracle(store, "FS-T6", record, samples, tmp_path)


IDENTITY = """
with q as materialized (
  select cik, item, ddate, value, value_since
    from core.quarters(%(t)s::date, %(ciks)s::int[])
   where method = 'fy_minus_ytd3'
     and value is not null
),
long as (
  select cik, item, ddate, value, value_since
    from core.as_of(%(t)s::date, %(ciks)s::int[])
   where qtrs = 4
)
select q.cik, q.item, q.ddate, q.value, q.value_since, l.value, l.value_since,
       (select v.value
          from core.fact_version v
         where v.cik = q.cik
           and v.item = q.item
           and v.qtrs = 3
           and v.ddate = (date_trunc('month', q.ddate) - interval '2 months'
                          - interval '1 day')::date
           and v.known_date <= q.value_since
         order by v.known_date desc, v.accepted desc, v.adsh desc
         limit 1) as nine
  from q
  left join long l
    on l.cik = q.cik
   and l.item = q.item
   and l.ddate = q.ddate
"""


def test_fs_t3_fourth_quarter_identity(store, record) -> None:
    """P8 on every fourth quarter with a value, 12 dates, all companies ever in a cohort."""
    ciks = cohort_companies(store)
    rows = misses = 0
    dates = [dt.date(year, 9, 30) for year in range(2015, 2027)]
    assert len(dates) == 12
    for t in dates:
        for start in range(0, len(ciks), 50):
            chosen = ciks[start : start + 50]
            for row in store.execute(IDENTITY, {"t": t, "ciks": chosen}).fetchall():
                _, _, _, value, since, year, year_since, nine = row
                rows += 1
                misses += (
                    year is None or nine is None or since != year_since or value + nine != year
                )
    record("FS-T3", "dates", len(dates))
    record("FS-T3", "fourth_quarters", rows)
    record("FS-T3", "misses", misses)
    assert rows > 0
    assert misses == 0


def on_grid(day: dt.date) -> bool:
    """SPEC 19: the 10th of January, April, July or October."""
    return day.day == 10 and day.month in (1, 4, 7, 10)


# SPEC 18: sectors by SIC code, first match wins; services_other takes every other code. The
# order is that of f11 to f18 (SPEC 19).
SECTORS = (
    ("health", ((2833, 2836), (3841, 3851), (8000, 8099), (8731, 8731))),
    ("technology", ((3570, 3579), (3660, 3699), (7370, 7379))),
    ("mining_construction", ((1000, 1799),)),
    ("manufacturing_nondurable", ((2000, 3199),)),
    ("manufacturing_durable", ((3200, 3999),)),
    ("transport_utilities", ((4000, 4999),)),
    ("trade", ((5000, 5999),)),
    ("services_other", ()),
)
CODES = tuple(f"f{number}" for number in range(11, 26))
MONTHS = {f"{month:02d}" for month in range(1, 13)}


def sector_of(sic: int) -> str:
    """SPEC 18: the first sector whose ranges hold the SIC code."""
    for name, ranges in SECTORS:
        if any(low <= sic <= high for low, high in ranges):
            return name
    return "services_other"


def cohort_date(origin: dt.date) -> dt.date:
    """SPEC 18: the latest cohort date, 30 September of 2014 to 2026, on or before the origin."""
    year = min(origin.year - (origin < dt.date(origin.year, 9, 30)), 2026)
    assert year >= 2014, f"no cohort is in force at {origin}"
    return dt.date(year, 9, 30)


def expected_codes(
    filings: list[tuple], origin: dt.date, wanted: dict[str, Any]
) -> dict[str, float]:
    """f11 to f25 of a row (SPEC 19) from the raw filings of its company, known at the origin.

    `filings` holds (known_date, accepted, adsh, sic, fye) of each filing; the latest is the last
    in that order. f11 to f18: the sector of the SIC code of the latest filing known at the
    cohort date in force at the origin (SPEC 18, EL-6, SPEC 32 no. 24). f19 to f22: the fiscal
    quarter of the target by FC-2, with the year end month of FC-1 at the origin. f23 to f25: 1
    if f6, f7, f8 is missing. `wanted` holds the target end and f6 to f8 computed again.
    """
    sic = max(f for f in filings if f[0] <= cohort_date(origin))[3]
    fye = max(f for f in filings if f[0] <= origin and (f[4] or "")[:2] in MONTHS)[4]
    quarter = {3: 1, 6: 2, 9: 3, 0: 4}.get((wanted["target_end"].month - int(fye[:2])) % 12)
    sector = sector_of(sic)
    values = [float(name == sector) for name, _ in SECTORS]
    values += [float(quarter == number) for number in (1, 2, 3, 4)]
    values += [float(wanted[name] is None) for name in ("f6", "f7", "f8")]
    return dict(zip(CODES, values, strict=True))


def oracle_inputs(store, ciks: list[int]) -> tuple[dict[int, list], dict[int, list]]:
    """The raw rows of some companies as the oracle's filings and facts (SPEC 12), by company."""
    from asfiled.core import oracle

    filings: dict[int, list] = defaultdict(list)
    facts: dict[int, list] = defaultdict(list)
    for adsh, cik, form, period, fye, filed, accepted in store.execute(
        "select adsh, cik, form, period, fye, filed, accepted from raw.filing where cik = any(%s)",
        (ciks,),
    ):
        filings[cik].append(
            oracle.Filing(
                adsh=adsh,
                cik=cik,
                form=form,
                period=period,
                fye=fye,
                filed=filed,
                accepted=accepted,
            )
        )
    numbers = """
        select f.cik, f.adsh, n.tag, n.ddate, n.qtrs, n.value
          from raw.num n
          join raw.filing f
            on f.filing_id = n.filing_id
         where f.cik = any(%s)
    """
    for cik, adsh, tag, ddate, qtrs, value in store.execute(numbers, (ciks,)):
        if tag in s.ITEM_TAGS:
            facts[cik].append(oracle.Fact(adsh=adsh, tag=tag, ddate=ddate, qtrs=qtrs, value=value))
    return filings, facts


def rows_again(
    store, rows: Iterable[Any], through: dt.date, closed: frozenset[dt.date]
) -> tuple[dict[tuple, tuple | None], dict[tuple, list]]:
    """Label and differing features of panel rows, computed again from the raw rows (SPEC 19).

    The label is the first value of the target that the quarters give on a known date up to the
    end of the data; none if that date is not after the origin or the value is not above zero. The
    columns of `expected_features` come from an oracle that holds only the filings known at the
    row's origin and are compared with the row's columns. f11 to f25 come from `expected_codes`
    and are compared, exactly, with the columns that the harness builds from the row
    (`walk.features`, `walk.ridge_features`). Known dates follow KA-1 to KA-4 with the given
    closed days. Both results are keyed by (origin, cik).
    """
    from asfiled import walk
    from asfiled.core import oracle

    rows = list(rows)
    raw = walk.features(rows)
    ridge = walk.ridge_features(raw)
    built = {
        (row.origin, row.cik): dict(
            zip(CODES, map(float, [*raw[i, 10:22], *ridge[i, 22:25]]), strict=True)
        )
        for i, row in enumerate(rows)
    }
    by_company: dict[int, list] = defaultdict(list)
    for row in rows:
        by_company[row.cik].append(row)
    labels: dict[tuple, tuple | None] = {}
    differences: dict[tuple, list] = {}
    ciks = sorted(by_company)
    for start in range(0, len(ciks), 50):
        chunk = ciks[start : start + 50]
        filings, facts = oracle_inputs(store, chunk)
        sics = dict(store.execute("select adsh, sic from raw.filing where cik = any(%s)", (chunk,)))
        for cik in chunk:
            clock = {f.adsh: s.known_date(f.accepted, f.filed, closed) for f in filings[cik]}
            per_filing = [
                (clock[f.adsh], f.accepted, f.adsh, sics[f.adsh], f.fye) for f in filings[cik]
            ]
            everything = oracle.Oracle(filings[cik], facts[cik], s.ITEM_TAGS, closed)
            first: dict[dt.date, tuple[float, dt.date]] = {}
            for day in sorted({day for day in clock.values() if day <= through}):
                for q in everything.quarters(day, [cik]):
                    if q.item == "revenue" and q.value is not None:
                        first.setdefault(q.ddate, (float(q.value), day))
            for row in by_company[cik]:
                label = first.get(row.target_end)
                if label is not None and (label[1] <= row.origin or label[0] <= 0):
                    label = None
                labels[row.origin, cik] = label
                early = {adsh for adsh, day in clock.items() if day <= row.origin}
                at_origin = oracle.Oracle(
                    [f for f in filings[cik] if f.adsh in early],
                    [f for f in facts[cik] if f.adsh in early],
                    s.ITEM_TAGS,
                    closed,
                )
                wanted = expected_features(
                    s.oracle_quarters(at_origin.quarters(row.origin, [cik])),
                    at_origin.as_of(row.origin, [cik]),
                    cik,
                )
                found = built[row.origin, cik]
                differences[row.origin, cik] = [
                    (name, value, getattr(row, name))
                    for name, value in wanted.items()
                    if not same(value, getattr(row, name))
                ] + [
                    (name, value, found[name])
                    for name, value in expected_codes(per_filing, row.origin, wanted).items()
                    if value != found[name]
                ]
    return labels, differences


@pytest.mark.m3_6
def test_fs_t4_training_sets(store, record) -> None:
    """P11 on every training set that the harness builds on the real panel files.

    The label of every training row and the features of its origin are computed again from the
    raw rows (`rows_again`), never from the panel's columns label_known and features_known. A row
    counts against P11 in a set if its label computed again does not exist or became known after
    the set's T, or if its features_known is after its origin (P11, second clause). Every label
    and feature computed again must also equal the row's: the columns of `expected_features`
    (f1 to f10 among them) those of the row, f11 to f25 those that the harness builds from it.
    """
    from asfiled import panel, walk
    from asfiled.config import load_config

    config = load_config()
    path = panel.panel_file(config, D("2026-10-10"))
    if not path.exists():
        pytest.skip("the panel is not built yet (step 3.6)")
    through = D(json.loads((panel.panel_dir(config) / "meta.json").read_text())["through"])
    rows = panel.read_panel(path)
    origins = panel.grid_origins(D("2016-01-10"), max(row.origin for row in rows))
    sets = {
        t: walk.training_rows(rows, t, walk.Settings())
        for t in [*origins, D("2026-12-10"), D("2027-01-10")]
    }
    used = {(row.origin, row.cik): row for train in sets.values() for row in train}
    labels, differences = rows_again(store, used.values(), through, reference_days())
    late = features_late = off_grid = 0
    for t, train in sets.items():
        for row in train:
            label = labels[row.origin, row.cik]
            late += row.origin >= t or label is None or label[1] > t
            features_late += row.features_known is None or row.features_known > row.origin
            off_grid += not on_grid(row.origin)
    other_labels = sorted(
        key
        for key, row in used.items()
        if labels[key] != (None if row.label is None else (row.label, row.label_known))
    )
    other_features = sorted(key for key, found in differences.items() if found)
    for key in other_labels[:5]:
        print(key, "label again", labels[key], "panel", used[key].label, used[key].label_known)
    for key in other_features[:5]:
        print(key, "feature, again, panel", differences[key])
    checked = sum(bool(train) for train in sets.values())
    record("FS-T4", "training_sets", checked)
    record("FS-T4", "rows", len(used))
    record("FS-T4", "labels_after_t", late)
    record("FS-T4", "features_after_origin", features_late)
    record("FS-T4", "labels_differ", len(other_labels))
    record("FS-T4", "features_differ", len(other_features))
    record("FS-T4", "rows_off_grid", off_grid)
    assert checked == 46
    assert (late, features_late, len(other_labels), len(other_features), off_grid) == (0,) * 5


def test_fs_t5_timing(store, record) -> None:
    """as_of and quarters for 300 companies on 5 dates. Targets of SPEC 31: 5 s and 30 s."""
    rng = random.Random(SEED + 5)
    ciks = companies(store)
    chosen = sorted(rng.sample(ciks, min(300, len(ciks))))
    for name, call in (("as_of", s.as_of), ("quarters", s.quarters)):
        seconds = []
        for t in (dt.date(year, 9, 30) for year in (2013, 2016, 2019, 2022, 2026)):
            start = time.perf_counter()
            call(store, t, chosen)
            seconds.append(time.perf_counter() - start)
        record("FS-T5", f"{name}_companies", len(chosen))
        record("FS-T5", f"{name}_p50_seconds", f"{statistics.median(seconds):.2f}")
        record("FS-T5", f"{name}_max_seconds", f"{max(seconds):.2f}")
        print(f"{name}: p50 {statistics.median(seconds):.2f} s, max {max(seconds):.2f} s")


def test_reference_days_cover_the_window(store) -> None:
    """The real store uses the closed days of EDGAR, not those of the fixture."""
    path = ROOT / "reference" / "edgar_closed_days.csv"
    if not path.exists():
        pytest.skip("not built yet: needs SEC_USER_AGENT")
    stored = {row[0] for row in store.execute("select day from ref.closed_day").fetchall()}
    assert stored == set(s.closed_days(path))
