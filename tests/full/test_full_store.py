"""Full-store tests FS-T1 to FS-T5 (TESTING 9): `uv run pytest -q -m full_store`.

They read the main database and write reports/full_store.csv. Nothing else is changed.
"""

from __future__ import annotations

import datetime as dt
import random
import statistics
import time
from pathlib import Path

import pytest
import spec_support as s
from spec_support import ROOT, D

pytestmark = [pytest.mark.full_store, pytest.mark.m2_10]
SEED = 20261130
FIRST, LAST = D("2011-06-30"), D("2026-09-30")


def random_dates(rng: random.Random, n: int) -> list[dt.date]:
    return [FIRST + dt.timedelta(days=rng.randint(0, (LAST - FIRST).days)) for _ in range(n)]


def companies(store) -> list[int]:
    return [
        row[0]
        for row in store.execute("select distinct cik from core.filing_clock order by 1").fetchall()
    ]


def test_fs_t1_no_later_fact(store, record) -> None:
    """P1 and P7 on 1,000 random dates with 20 random companies each."""
    rng = random.Random(SEED)
    ciks = companies(store)
    facts = later = 0
    for t in random_dates(rng, 1000):
        chosen = rng.sample(ciks, 20)
        answers = s.as_of(store, t, chosen)
        facts += len(answers)
        clock = dict(
            store.execute(
                "select adsh, known_date from core.filing_clock where cik = any(%s)", (chosen,)
            ).fetchall()
        )
        for answer in answers.values():
            _, adsh, known_on, since, first, n_versions = answer
            later += known_on > t or clock[adsh] > t
            assert clock[adsh] == known_on
            assert first <= since <= known_on
            assert n_versions >= 1
    record("FS-T1", "dates", 1000)
    record("FS-T1", "answers", facts)
    record("FS-T1", "later_facts", later)
    assert facts > 0
    assert later == 0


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


@pytest.mark.m3_6
def test_fs_t4_training_sets(record) -> None:
    """P11 on every training set that the harness builds on the real panel files."""
    from asfiled import panel, walk
    from asfiled.config import load_config

    config = load_config()
    path = panel.panel_file(config, D("2026-10-10"))
    if not path.exists():
        pytest.skip("the panel is not built yet (step 3.6)")
    rows = panel.read_panel(path)
    origins = panel.grid_origins(D("2016-01-10"), max(row.origin for row in rows))
    extra = [D("2026-12-10"), D("2027-01-10")]
    checked = late = late_features = off_grid = 0
    for t in [*origins, *extra]:
        train = walk.training_rows(rows, t, walk.Settings())
        checked += bool(train)
        for row in train:
            late += row.label_known is None or row.label_known > t or row.origin >= t
            late_features += row.features_known > row.origin
            off_grid += not panel.is_grid(row.origin)
    record("FS-T4", "training_sets", checked)
    record("FS-T4", "labels_after_t", late)
    record("FS-T4", "features_after_origin", late_features)
    record("FS-T4", "rows_off_grid", off_grid)
    assert checked == 46
    assert (late, late_features, off_grid) == (0, 0, 0)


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
