"""Cohort files and the panel: one row per origin and company (SPEC 18 and 19).

`make_row` and `attach_label` are free of input and output. The database gives what was known at an
origin (report.panel_quarters) and when a quarter first became known (report.first_known_revenue).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

import psycopg

from asfiled import db
from asfiled.api import months_before
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.core import rules
from asfiled.core.scorecard import InsufficientHistory, seasonal_scale
from asfiled.report_basic import git_commit, write_csv

REPORTS = ROOT / "reports"
COHORT_YEARS = range(2014, 2027)
FETCHED_COHORT = dt.date(2026, 9, 30)
"""The only cohort whose filings after this day are fetched (AP-11)."""
FIRST_ORIGIN = dt.date(2014, 10, 10)
EXTRA_ORIGIN = dt.date(2026, 12, 10)
GRID_MONTHS = (1, 4, 7, 10)
SECTORS = (
    "health",
    "technology",
    "mining_construction",
    "manufacturing_nondurable",
    "manufacturing_durable",
    "transport_utilities",
    "trade",
    "services_other",
)
LAGS = 12
KEPT_QUARTERS = 20
"""The Foster model looks at no more than this many quarters (SPEC 20)."""
DAYS_BEFORE, DAYS_AFTER = 75, 55
LONGEST_DEADLINE = dt.timedelta(days=90)
CLIP = 5.0
CALENDAR_CODES = ("no_fye", "fye_changed", "off_calendar")
DROPS = (
    "refused_calendar",
    "no_revenue",
    "missing_lags",
    "stale",
    "too_far",
    "no_scale",
    "nonpositive",
)


@dataclass(frozen=True)
class Quarter:
    """One discrete quarter (or balance) as known at some date."""

    fy: int | None
    fq: int | None
    value: float | None
    reason: str | None
    first_known: dt.date | None
    known_date: dt.date | None


Snapshot = Mapping[str, Mapping[dt.date, Quarter]]
"""Quarters of one company by item and quarter end."""


@dataclass(frozen=True)
class Member:
    """One company of a cohort."""

    cohort: dt.date
    cik: int
    name: str
    sector: str
    size_group: str


@dataclass(frozen=True)
class PanelRow:
    """One row of the panel file, in column order. `y` holds the last quarters, oldest first."""

    origin: dt.date
    cik: int
    cohort: dt.date
    name: str
    sector: str
    size_group: str
    last_quarter_end: dt.date
    target_end: dt.date
    target_fy: int
    target_fq: int
    n_quarters: int
    scale: float
    last_year: float
    y: tuple[float, ...]
    f1: float
    f2: float
    f3: float
    f4: float
    f5: float
    f6: float | None
    f7: float | None
    f8: float | None
    f9: float
    f10: float
    features_known: dt.date
    label: float | None = None
    label_known: dt.date | None = None
    label_reason: str = ""

    @property
    def z(self) -> float | None:
        """The training target, not clipped."""
        return None if self.label is None else (self.label - self.last_year) / self.scale


COLUMNS = tuple(item.name for item in fields(PanelRow))


@dataclass
class Panel:
    """Rows sorted by origin and company, and the companies without a row."""

    rows: list[PanelRow] = field(default_factory=list)
    drops: list[tuple[dt.date, int, str]] = field(default_factory=list)


@dataclass(frozen=True)
class Outcomes:
    """What the store knows about the time after an origin, up to `through`."""

    through: dt.date
    first_known: Mapping[tuple[int, dt.date], tuple[dt.date, float]]
    refused: frozenset[tuple[int, dt.date]]
    filings: Mapping[int, Sequence[tuple[dt.date, dt.date]]]
    """(known_date, period) of every filing, by company."""
    fetched: frozenset[int]


# calendar


def is_grid(origin: dt.date) -> bool:
    """The 10th of January, April, July or October."""
    return origin.day == 10 and origin.month in GRID_MONTHS


def grid_origins(first: dt.date, last: dt.date) -> list[dt.date]:
    """All grid origins from first to last."""
    years = range(first.year, last.year + 1)
    every = (dt.date(year, month, 10) for year in years for month in GRID_MONTHS)
    return [origin for origin in every if first <= origin <= last]


def cohort_dates() -> list[dt.date]:
    """30 September of 2014 to 2026."""
    return [dt.date(year, 9, 30) for year in COHORT_YEARS]


def cohort_in_force(origin: dt.date) -> dt.date:
    """The latest cohort date on or before the origin."""
    dates = [day for day in cohort_dates() if day <= origin]
    if not dates:
        raise UsageError(f"no cohort is in force on {origin}; the first one is of 2014-09-30")
    return dates[-1]


# one row


def _clip(value: float) -> float:
    return min(max(value, -CLIP), CLIP)


def _change(
    items: Mapping[dt.date, Quarter], last: dt.date, year_ago: dt.date
) -> tuple[float | None, list[Quarter]]:
    used = [items[day] for day in (last, year_ago) if day in items]
    if len(used) < 2 or any(quarter.value is None for quarter in used):
        return None, []
    return used[0].value - used[1].value, used


def _margin_change(
    items: Mapping[dt.date, Quarter], last: dt.date, year_ago: dt.date, y1: float, y5: float
) -> tuple[float | None, list[Quarter]]:
    _, used = _change(items, last, year_ago)
    if not used or y1 <= 0 or y5 <= 0:
        return None, []
    return used[0].value / y1 - used[1].value / y5, used


def unbroken_run(revenue: Mapping[dt.date, Quarter], last: dt.date) -> list[dt.date]:
    """Quarter ends with a value that lead to `last` without a gap, newest first."""
    days = []
    day = last
    while day in revenue and revenue[day].value is not None:
        days.append(day)
        day = months_before(last, 3 * len(days))
    return days


def make_row(
    origin: dt.date, member: Member, snapshot: Snapshot, values: Snapshot | None = None
) -> PanelRow | str:
    """The row of one company, or the reason why it has none (PN-1 to PN-4).

    `snapshot` is what was known at the origin. `values` replaces the numbers of the features by
    those of another snapshot; only the planted-leak test uses it (PL-T2).
    """
    revenue = snapshot.get("revenue", {})
    known = [day for day, quarter in revenue.items() if quarter.value is not None]
    if not known:
        refused = any(quarter.reason in CALENDAR_CODES for quarter in revenue.values())
        return "refused_calendar" if refused else "no_revenue"
    last = max(known)
    days = unbroken_run(revenue, last)
    if len(days) < LAGS:
        return "missing_lags"
    target = months_before(last, -3)
    if target < origin - dt.timedelta(days=DAYS_BEFORE):
        return "stale"
    if target > origin + dt.timedelta(days=DAYS_AFTER):
        return "too_far"
    source = snapshot if values is None else values
    numbers = source["revenue"]
    used = [numbers.get(day, revenue[day]) for day in days]
    newest = [
        float(revenue[day].value if quarter.value is None else quarter.value)
        for day, quarter in zip(days, used, strict=True)
    ]
    try:
        scale = seasonal_scale(newest[::-1])
    except InsufficientHistory:
        return "no_scale"
    this_year, year_before = sum(newest[:4]), sum(newest[4:8])
    if this_year <= 0 or year_before <= 0:
        return "nonpositive"
    d = [_clip((newest[k] - newest[k + 4]) / scale) for k in range(4)]
    year_ago = months_before(last, 12)
    f6, used6 = _change(source.get("receivables", {}), last, year_ago)
    f7, used7 = _change(source.get("inventory", {}), last, year_ago)
    f8, used8 = _margin_change(
        source.get("operating_income", {}), last, year_ago, newest[0], newest[4]
    )
    if newest[0] <= 0:
        f6, f7, used6, used7 = None, None, [], []
    facts = [*used, *used6, *used7, *used8]
    here = revenue[last]
    return PanelRow(
        origin=origin,
        cik=member.cik,
        cohort=member.cohort,
        name=member.name,
        sector=member.sector,
        size_group=member.size_group,
        last_quarter_end=last,
        target_end=target,
        target_fy=here.fy + (here.fq == 4),
        target_fq=here.fq % 4 + 1,
        n_quarters=len(days),
        scale=scale,
        last_year=rules.last_year(newest[::-1]),
        y=tuple(newest[:KEPT_QUARTERS][::-1]),
        f1=d[0],
        f2=d[1],
        f3=d[2],
        f4=d[3],
        f5=_clip((this_year - year_before) / year_before),
        f6=None if f6 is None else _clip(f6 / newest[0]),
        f7=None if f7 is None else _clip(f7 / newest[0]),
        f8=None if f8 is None else _clip(f8),
        f9=math.log10(this_year),
        f10=float(((used[0].first_known or here.first_known) - last).days),
        features_known=max(quarter.known_date for quarter in facts),
    )


# labels


def no_outcome_reason(cik: int, origin: dt.date, target_end: dt.date, outcomes: Outcomes) -> str:
    """Why there is no label by the end of the data."""
    if (cik, target_end) in outcomes.refused:
        return "refused"
    filings = outcomes.filings.get(cik, ())
    if (
        outcomes.through > FETCHED_COHORT
        and cik not in outcomes.fetched
        and target_end + LONGEST_DEADLINE > FETCHED_COHORT
        and not any(known > FETCHED_COHORT for known, _ in filings)
    ):
        return "not_fetched"
    later = [period for known, period in filings if known > origin]
    if not later:
        return "no_later_filing"
    return "late" if max(later) < target_end else "no_number"


def find_label(
    cik: int, origin: dt.date, target_end: dt.date, outcomes: Outcomes
) -> tuple[float | None, dt.date | None, str]:
    """The first value of the target quarter and its day, or the reason why there is none."""
    found = outcomes.first_known.get((cik, target_end))
    if found is None:
        return None, None, no_outcome_reason(cik, origin, target_end, outcomes)
    day, value = found
    if day <= origin:
        return None, None, "known_before"
    return (value, day, "") if value > 0 else (None, None, "nonpositive")


def attach_label(row: PanelRow, outcomes: Outcomes) -> PanelRow:
    """The row with its label, which later restatements never update."""
    label, known, reason = find_label(row.cik, row.origin, row.target_end, outcomes)
    return replace(row, label=label, label_known=known, label_reason=reason)


def mask_labels(rows: Iterable[PanelRow], through: dt.date) -> list[PanelRow]:
    """Remove every label that became known after `through` (SPEC 19, end of the data)."""
    return [
        replace(row, label=None, label_known=None, label_reason="late")
        if row.label_known is not None and row.label_known > through
        else row
        for row in rows
    ]


# the store


def store_through(conn: psycopg.Connection) -> dt.date:
    """The day up to which the store is complete: the end of the last quarter file, or the
    information date of the API load. A store of fixtures ends with its last filing."""
    names = conn.execute("select source, name from raw.batch").fetchall()
    ends = []
    for source, name in names:
        if source == "fsds":
            year, quarter = int(name[:4]), int(name[5])
            ends.append(months_before(dt.date(year, 12, 31), 12 - 3 * quarter))
        elif source == "companyfacts":
            ends.append(dt.date.fromisoformat(name.split()[1]))
    if ends:
        return max(ends)
    last = conn.execute("select max(known_date) from core.filing_clock").fetchone()[0]
    if last is None:
        raise UsageError("the store has no filing; load data first")
    return last


def read_members(conn: psycopg.Connection, cohort: dt.date) -> list[Member]:
    """The companies of a cohort, by number."""
    rows = conn.execute(
        "select cohort_date, cik, name, sector, size_group from report.cohort_member"
        " where cohort_date = %s order by cik",
        (cohort,),
    ).fetchall()
    return [Member(*row) for row in rows]


def read_snapshots(
    conn: psycopg.Connection, t: dt.date, ciks: Sequence[int]
) -> dict[int, dict[str, dict[dt.date, Quarter]]]:
    """What was known at t, by company, item and quarter end."""
    result: dict[int, dict[str, dict[dt.date, Quarter]]] = {cik: {} for cik in ciks}
    for cik, item, ddate, fy, fq, value, reason, first_known, known_date in conn.execute(
        "select cik, item, ddate, fy, fq, value, reason, first_known, known_date"
        " from report.panel_quarters(%s, %s)",
        (t, list(ciks)),
    ):
        number = None if value is None else float(value)
        result[cik].setdefault(item, {})[ddate] = Quarter(
            fy, fq, number, reason, first_known, known_date
        )
    return result


def read_first_known(
    conn: psycopg.Connection, ciks: Sequence[int], through: dt.date
) -> dict[tuple[int, dt.date], tuple[dt.date, float]]:
    """First day and first value of every discrete revenue quarter, 25 companies at a time."""
    result = {}
    for start in range(0, len(ciks), 25):
        for cik, ddate, day, value in conn.execute(
            "select cik, ddate, label_known, value from report.first_known_revenue(%s, %s)",
            (list(ciks[start : start + 25]), through),
        ):
            result[cik, ddate] = (day, float(value))
    return result


def read_outcomes(conn: psycopg.Connection, ciks: Sequence[int], through: dt.date) -> Outcomes:
    """Everything that labels and their reasons need."""
    refused = conn.execute(
        "select cik, ddate from core.quarters(%s, %s)"
        " where item = 'revenue' and reason is not null",
        (through, list(ciks)),
    ).fetchall()
    filings: dict[int, list[tuple[dt.date, dt.date]]] = defaultdict(list)
    for cik, known, period in conn.execute(
        "select cik, known_date, period from core.filing_clock"
        " where cik = any(%s) and known_date <= %s",
        (list(ciks), through),
    ):
        filings[cik].append((known, period))
    return Outcomes(
        through=through,
        first_known=read_first_known(conn, ciks, through),
        refused=frozenset(refused),
        filings=filings,
        fetched=frozenset(member.cik for member in read_members(conn, FETCHED_COHORT)),
    )


def build(
    conn: psycopg.Connection,
    origins: Iterable[dt.date],
    through: dt.date,
    leak_features_at: dt.date | None = None,
) -> Panel:
    """Rows of all origins with their labels. `leak_features_at` is for the test PL-T2 only."""
    panel = Panel()
    for origin in sorted(origins):
        cohort = cohort_in_force(origin)
        members = read_members(conn, cohort)
        if not members:
            raise UsageError(f"the cohort of {cohort} is not stored; run: asfiled cohort build")
        ciks = [member.cik for member in members]
        snapshots = read_snapshots(conn, origin, ciks)
        leaked = read_snapshots(conn, leak_features_at, ciks) if leak_features_at else {}
        for member in members:
            row = make_row(origin, member, snapshots[member.cik], leaked.get(member.cik))
            if isinstance(row, str):
                panel.drops.append((origin, member.cik, row))
            else:
                panel.rows.append(row)
    outcomes = read_outcomes(conn, sorted({row.cik for row in panel.rows}), through)
    panel.rows = [attach_label(row, outcomes) for row in panel.rows]
    for row in panel.rows:
        if leak_features_at is None and row.features_known > row.origin:
            raise AsFiledError(f"PN-5: {row.cik} at {row.origin} uses {row.features_known}")
    return panel


# files


def _cell(value: Any) -> Any:
    return ";".join(repr(number) for number in value) if isinstance(value, tuple) else value


def write_panel(path: Path, rows: Sequence[PanelRow]) -> str:
    """Write the rows and a file with the SHA-256 next to them (PN-7). Returns the hash."""
    ordered = sorted(rows, key=lambda row: (row.origin, row.cik))
    write_csv(path, COLUMNS, [[_cell(getattr(row, name)) for name in COLUMNS] for row in ordered])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n", encoding="utf-8")
    return digest


def _parse(kind: str, text: str) -> Any:
    if kind.startswith("tuple"):
        return tuple(float(part) for part in text.split(";"))
    if text == "" and kind.endswith("None"):
        return None
    if kind.startswith("dt.date"):
        return dt.date.fromisoformat(text)
    if kind.startswith("float"):
        return float(text)
    return int(text) if kind == "int" else text


def read_panel(path: Path) -> list[PanelRow]:
    """The rows of a panel file; the hash next to it must fit."""
    digest_file = path.with_name(path.name + ".sha256")
    if not path.exists() or not digest_file.exists():
        raise UsageError(f"{path.name} or its .sha256 is missing; run: asfiled panel build")
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest_file.read_text().split()[0]:
        raise AsFiledError(f"{path.name} does not fit its SHA-256; run: asfiled panel build")
    kinds = {item.name: str(item.type) for item in fields(PanelRow)}
    with path.open(encoding="utf-8", newline="") as file:
        lines = list(csv.DictReader(file))
    return [
        PanelRow(**{name: _parse(kinds[name], line[name]) for name in COLUMNS}) for line in lines
    ]


def panel_dir(config: Config) -> Path:
    """Where panel files are kept (git-ignored)."""
    return config.data_dir / "panel"


def panel_file(config: Config, origin: dt.date) -> Path:
    """The file that holds an origin; the extra origin has its own (PN-8)."""
    name = "panel_grid.csv" if is_grid(origin) else f"panel_{origin}.csv"
    return panel_dir(config) / name


def store_facts(conn: psycopg.Connection) -> dict[str, Any]:
    """Counts and batch hashes of the store, for the manifest of a lock."""
    companies, filings, numbers, versions = conn.execute(
        "select (select count(distinct cik) from raw.filing),"
        " (select count(*) from raw.filing),"
        " (select count(*) from raw.num),"
        " (select count(*) from core.fact_version)"
    ).fetchone()
    batches = conn.execute(
        "select source, name, sha256 from raw.batch order by source, name, sha256"
    ).fetchall()
    return {
        "companies": companies,
        "filings": filings,
        "numbers": numbers,
        "versions": versions,
        "batches": [
            {"source": source, "name": name, "sha256": sha256} for source, name, sha256 in batches
        ],
    }


def rehearsal_part(day: dt.date, through: dt.date) -> tuple[str, list[dt.date]]:
    """The file of a past date off the grid, for `lock --dry-run` (docs/LOCK-CHECKLIST.md)."""
    if is_grid(day) or day == EXTRA_ORIGIN or day > through:
        raise UsageError(f"{day} cannot be rehearsed: a past date off the grid is needed")
    return f"panel_{day}.csv", [day]


def run_panel(args: argparse.Namespace, config: Config) -> int:
    """`panel build`: the grid panel and, once its data is loaded, the extra origin."""
    started = time.monotonic()
    folder = panel_dir(config)
    hashes = {}
    drops: list[tuple[dt.date, int, str]] = []
    counts: Counter[tuple[dt.date, str]] = Counter()
    with db.connect(config.dsn) as conn:
        conn.execute("set default_transaction_read_only = on")
        conn.commit()
        through = store_through(conn)
        parts = [("panel_grid.csv", grid_origins(FIRST_ORIGIN, through))]
        if through >= EXTRA_ORIGIN:
            parts.append((f"panel_{EXTRA_ORIGIN}.csv", [EXTRA_ORIGIN]))
        if args.rehearse is not None:
            parts.append(rehearsal_part(args.rehearse, through))
        for name, origins in parts:
            panel = build(conn, origins, through)
            hashes[name] = write_panel(folder / name, panel.rows)
            if origins == [args.rehearse]:
                print(f"{name}: {len(panel.rows)} rows, only for lock --dry-run")
                continue
            drops += panel.drops
            counts.update((row.origin, "rows") for row in panel.rows)
            counts.update((row.origin, "labels") for row in panel.rows if row.label is not None)
            print(f"{name}: {len(panel.rows)} rows, SHA-256 {hashes[name]}")
        facts = store_facts(conn)
    counts.update((origin, reason) for origin, _, reason in drops)
    write_csv(folder / "drops.csv", ("origin", "cik", "reason"), sorted(drops))
    meta = {"through": through.isoformat(), "commit": git_commit(), "panels": hashes} | facts
    (folder / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    header = ("rows", "labels", *DROPS)
    table = [
        (origin, cohort_in_force(origin), *(counts[origin, name] for name in header))
        for origin in sorted({origin for origin, _ in counts})
    ]
    write_csv(REPORTS / "panel_counts.csv", ("origin", "cohort", *header), table)
    print(f"reports/panel_counts.csv: {len(table)} origins")
    print(f"data through {through}, {time.monotonic() - started:.0f} seconds")
    return 0


COHORT_COLUMNS = ("cik", "name", "sic", "sector", "size_group", "revenue", "digest")


def run_cohort(args: argparse.Namespace, config: Config) -> int:
    """`cohort build`: the cohorts of all dates the store covers, as tables and as files."""
    started = time.monotonic()
    with db.connect(config.dsn) as conn:
        through = store_through(conn)
        for day in cohort_dates():
            if day > through:
                print(f"{day}: the store ends on {through}, not built")
                continue
            with conn.transaction():
                db.lock_writer(conn)
                n = conn.execute("select report.cohort_build(%s)", (day,)).fetchone()[0]
            rows = conn.execute(
                f"select {', '.join(COHORT_COLUMNS)} from report.cohort_member"
                " where cohort_date = %s order by digest",
                (day,),
            ).fetchall()
            conn.commit()
            write_csv(REPORTS / f"cohort_{day}.csv", COHORT_COLUMNS, rows)
            print(f"{day}: {n} companies")
        counts = conn.execute(
            "select cohort_date, outcome, companies from report.cohort_count order by 1, 2"
        ).fetchall()
    commit = git_commit()
    header = ("cohort_date", "outcome", "companies", "commit")
    write_csv(REPORTS / "cohort_counts.csv", header, [(*row, commit) for row in counts])
    print(f"{time.monotonic() - started:.0f} seconds")
    return 0
