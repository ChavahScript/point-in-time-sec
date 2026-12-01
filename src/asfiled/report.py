"""Tables for reports/ and tableau/ (SPEC 13, 25, 26 and 29, MEASUREMENT 5).

The back-test tables are computed from the forecasts file alone, so that anybody can compute them
again from what is committed.
"""

from __future__ import annotations

import argparse
import datetime as dt
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import psycopg

from asfiled import db
from asfiled.config import ROOT, Config, UsageError
from asfiled.core import bootstrap, scorecard
from asfiled.report_basic import git_commit, print_table, read_csv, write_csv

REPORTS = ROOT / "reports"
TABLEAU = ROOT / "tableau"
MODELS = ("last_year", "growth", "foster", "ridge", "trees")
PRIMARY, BASELINE = "ridge", "last_year"
BLOCK = 4
"""Origins per block of the sensitivity of SPEC 26."""
LEAK_CHUNK = 50
LEAK_GROUPS = {
    "income": ("revenue", "cost_of_revenue", "operating_income", "net_income"),
    "cash_flow": ("operating_cash_flow", "capex"),
    "balance_sheet": (
        "total_assets",
        "liabilities_and_equity",
        "stockholders_equity",
        "cash",
        "receivables",
        "inventory",
    ),
}
CLOCKS = ("period_end", "plus_45_90", "latest_value", "both")
Table = tuple[Sequence[str], list[Sequence[Any]]]
"""(header, rows)."""


# back-test tables


def _number(text: str) -> float | None:
    return float(text) if text else None


def read_records(path: Path) -> list[dict[str, Any]]:
    """The lines of a forecasts file with numbers as numbers."""
    records: list[dict[str, Any]] = []
    for line in read_csv(path):
        record: dict[str, Any] = dict(line)
        for name in ("forecast", "lo80", "hi80", "width", "scale", "last_year", "actual"):
            record[name] = _number(line[name])
        record["cik"] = int(line["cik"])
        record["year"] = line["origin"][:4]
        records.append(record)
    return records


def common_sample(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """WF-6: rows where all five models have a forecast and the outcome exists, with errors."""
    groups: dict[tuple[str, int], list[Mapping[str, Any]]] = defaultdict(list)
    for record in records:
        if record["actual"] is not None:
            groups[record["origin"], record["cik"]].append(record)
    result = []
    for members in groups.values():
        if {record["model"] for record in members} != set(MODELS):
            continue
        for record in members:
            (q,) = scorecard.scaled_errors(record["actual"], record["forecast"], record["scale"])
            covered = None
            if record["lo80"] is not None:
                covered = record["lo80"] <= record["actual"] <= record["hi80"]
            result.append(dict(record) | {"scaled_error": float(q), "covered": covered})
    return result


def by_model(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[Mapping[str, Any]]]:
    """Rows of each model in one order, so that they can be compared pair by pair."""
    result: dict[str, list[Mapping[str, Any]]] = {}
    for row in sorted(rows, key=lambda r: (r["origin"], r["cik"])):
        result.setdefault(row["model"], []).append(row)
    return result


METRICS = (
    "rows",
    "companies",
    "mase",
    "median_scaled_error",
    "median_relative_error",
    "relative_error_rows",
    "win_rate",
    "intervals",
    "coverage",
    "mean_width",
    "fallback_rows",
    "worst_percent_share",
)


def metrics(rows: Sequence[Mapping[str, Any]], base: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """One line of the overall table. `base` holds the rows of the baseline in the same order."""
    q = np.array([row["scaled_error"] for row in rows])
    positive = [row for row in rows if row["last_year"] > 0]
    relative = [
        float(scorecard.relative_error(r["actual"], r["forecast"], r["last_year"])[0])
        for r in positive
    ]
    inside = [row for row in rows if row["covered"] is not None]
    worst = np.sort(q)[::-1][: max(1, len(q) // 100)]
    line: dict[str, Any] = {
        "rows": len(rows),
        "companies": len({row["cik"] for row in rows}),
        "mase": scorecard.mase(q),
        "median_scaled_error": float(np.median(q)),
        "median_relative_error": float(np.median(relative)) if relative else None,
        "relative_error_rows": len(relative),
        "win_rate": None,
        "intervals": len(inside),
        "coverage": None,
        "mean_width": None,
        "fallback_rows": sum(bool(row["fallbacks"]) for row in rows),
        "worst_percent_share": float(worst.sum() / q.sum()) if q.sum() else None,
    }
    if rows[0]["model"] != BASELINE:
        line["win_rate"] = scorecard.win_rate(q, [row["scaled_error"] for row in base])
    if inside:
        line["coverage"] = scorecard.coverage(
            *([row[name] for row in inside] for name in ("actual", "lo80", "hi80"))
        )
        line["mean_width"] = float(np.mean([row["width"] for row in inside]))
    return line


def overall_table(sample: Sequence[Mapping[str, Any]]) -> Table:
    """Five models on the whole common sample, and without the origins of 2020."""
    rows = []
    parts = {"all": sample, "without_2020": [r for r in sample if r["year"] != "2020"]}
    for name, part in parts.items():
        models = by_model(part)
        for model in MODELS:
            if model in models:
                line = metrics(models[model], models[BASELINE])
                rows.append((name, model, *(line[key] for key in METRICS)))
    return ("sample", "model", *METRICS), rows


GROUP_COLUMNS = (
    "rows",
    "companies",
    "mase",
    "median_scaled_error",
    "intervals",
    "coverage",
    "mean_width",
)


def grouped(sample: Sequence[Mapping[str, Any]], by: str) -> Table:
    """MASE and coverage per group and model (SC-4)."""
    order = {model: i for i, model in enumerate(MODELS)}
    widths: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in sample:
        if row["width"] is not None:
            widths[row[by], row["model"]].append(row["width"])
    rows = []
    table = scorecard.group_table(sample, by)
    for line in sorted(table, key=lambda item: (item[by], order[item["model"]])):
        mine = widths[line[by], line["model"]]
        width = float(np.mean(mine)) if line["coverage"] is not None else None
        values = line | {"mean_width": width}
        rows.append((line[by], line["model"], *(values[name] for name in GROUP_COLUMNS)))
    return (by, "model", *GROUP_COLUMNS), rows


def error_matrix(
    models: Mapping[str, Sequence[Mapping[str, Any]]], value: Any
) -> tuple[np.ndarray, list[str], list[int]]:
    """One row per origin and one column per company; NaN where there is no row."""
    base = models[BASELINE]
    origins = sorted({row["origin"] for row in base})
    companies = sorted({row["cik"] for row in base})
    row_of = {origin: i for i, origin in enumerate(origins)}
    column_of = {cik: i for i, cik in enumerate(companies)}
    matrix = np.full((len(origins), len(companies)), np.nan)
    for i, row in enumerate(base):
        matrix[row_of[row["origin"]], column_of[row["cik"]]] = value(i)
    return matrix, origins, companies


def block_bootstrap(
    delta: np.ndarray, n_boot: int = 2000, seed: int = 20270110
) -> bootstrap.BootResult:
    """As two_way, but blocks of four consecutive origins are drawn, with replacement.

    The blocks do not overlap and start at the first origin; the last one may be shorter.
    """
    n = np.shape(delta)[0]
    blocks = [np.arange(start, min(start + BLOCK, n)) for start in range(0, n, BLOCK)]

    def draw(rng: np.random.Generator) -> np.ndarray:
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        return np.concatenate([blocks[i] for i in chosen])

    return bootstrap.resample(delta, n_boot, seed, draw)


def difference_table(sample: Sequence[Mapping[str, Any]]) -> Table:
    """Scaled error of last_year minus that of a model: above zero, the model is better."""
    header = ("model", "point", "lo", "hi", "lo_blocks_of_4", "hi_blocks_of_4")
    header += ("n_origins", "n_companies", "n_cells", "n_discarded")
    models = by_model(sample)
    rows = []
    for model in ("ridge", "trees", "foster", "growth"):
        if model not in models:
            continue
        mine, base = models[model], models[BASELINE]
        delta, _, _ = error_matrix(
            models, lambda i, a=mine, b=base: b[i]["scaled_error"] - a[i]["scaled_error"]
        )
        two, blocks = bootstrap.two_way(delta), block_bootstrap(delta)
        sizes = (two.n_origins, two.n_companies, two.n_cells, two.n_discarded)
        rows.append((model, two.point, two.lo, two.hi, blocks.lo, blocks.hi, *sizes))
    return header, rows


def coverage_table(sample: Sequence[Mapping[str, Any]]) -> Table:
    """Share of outcomes inside the 80% interval, with the same bootstrap."""
    header = ("model", "nominal", "rows", "coverage", "lo", "hi", "mean_width", "n_origins")
    header += ("n_companies",)
    rows = []
    for model in MODELS:
        mine = [row for row in sample if row["model"] == model and row["covered"] is not None]
        if not mine:
            continue
        mine.sort(key=lambda r: (r["origin"], r["cik"]))
        matrix, _, _ = error_matrix(
            {BASELINE: mine}, lambda i, part=mine: float(part[i]["covered"])
        )
        result = bootstrap.two_way(matrix)
        width = float(np.mean([row["width"] for row in mine]))
        sizes = (result.n_origins, result.n_companies)
        rows.append((model, 0.8, len(mine), result.point, result.lo, result.hi, width, *sizes))
    return header, rows


def samples_table(records: Sequence[Mapping[str, Any]], sample: Sequence[Any]) -> Table:
    """How many rows each model loses on the way to the common sample."""
    every = {(record["origin"], record["cik"]) for record in records}
    labelled = {
        (record["origin"], record["cik"]) for record in records if record["actual"] is not None
    }
    common = {(row["origin"], row["cik"]) for row in sample}
    rows = []
    for model in MODELS:
        mine = {(r["origin"], r["cik"]) for r in records if r["model"] == model}
        rows.append(
            (
                model,
                len(every),
                len(every - mine),
                len(mine - labelled),
                len(mine & labelled),
                len(common),
            )
        )
    header = ("model", "panel_rows", "no_forecast", "no_outcome", "scorable", "common_sample")
    return header, rows


def no_outcome_table(records: Sequence[Mapping[str, Any]]) -> Table:
    """Panel rows without an outcome, by reason and year of the origin."""
    rows = {
        (r["origin"], r["cik"]): (r["no_outcome"], r["year"])
        for r in records
        if r["actual"] is None
    }
    counts = Counter(rows.values())
    return ("reason", "year", "rows"), [(*key, counts[key]) for key in sorted(counts)]


def fallback_table(records: Sequence[Mapping[str, Any]]) -> Table:
    """Every fallback and every limit that applied, over all forecasts of scored origins."""
    order = {model: i for i, model in enumerate(MODELS)}
    counts = Counter(
        (record["model"], note) for record in records for note in record["fallbacks"].split()
    )
    rows = [(*key, counts[key]) for key in sorted(counts, key=lambda k: (order[k[0]], k[1]))]
    return ("model", "fallback", "rows"), rows


def backtest_tables(records: Sequence[Mapping[str, Any]]) -> dict[str, Table]:
    """Every table of a back-test, from the records of its forecasts file."""
    sample = common_sample(records)
    return {
        "overall": overall_table(sample),
        "difference": difference_table(sample),
        "coverage": coverage_table(sample),
        "sector": grouped(sample, "sector"),
        "size": grouped(sample, "size_group"),
        "year": grouped(sample, "year"),
        "samples": samples_table(records, sample),
        "no_outcome": no_outcome_table(records),
        "fallbacks": fallback_table(records),
    }


def write_backtest_tables(folder: Path) -> list[str]:
    """Write reports/backtest_*.csv from the forecasts file. Returns the file names."""
    records = read_records(folder / "backtest_forecasts.csv")
    names = []
    for name, (header, rows) in backtest_tables(records).items():
        names.append(f"backtest_{name}.csv")
        write_csv(folder / names[-1], header, rows)
    return names


def combined(tables: Mapping[str, Table], through: dt.date) -> Table:
    """All tables in one, for the asset backtest.csv: one column per distinct header."""
    columns: list[str] = []
    for header, _ in tables.values():
        columns += [name for name in header if name not in columns]
    rows = []
    for table, (header, lines) in tables.items():
        for line in lines:
            values = dict(zip(header, line, strict=True))
            rows.append((through, table, *(values.get(name) for name in columns)))
    return ("data_through", "table", *columns), rows


# leak table


def ever_in_a_cohort(conn: psycopg.Connection) -> list[int]:
    """All companies of the stored cohorts."""
    rows = conn.execute("select distinct cik from report.cohort_member order by cik").fetchall()
    if not rows:
        raise UsageError("no cohort is stored; run: asfiled cohort build")
    return [cik for (cik,) in rows]


LEAK_FACTS_SQL = """
    select f.item, f.ddate, f.is_annual, f.first_value, f.first_known, f.last_value, f.last_since
      from core.leak_facts(%s) f
"""


def days_early(fact: Sequence[Any]) -> dict[str, int | None]:
    """Days early by clock, or None where the fact is not early (SPEC 13.4)."""
    _, ddate, is_annual, first_value, first_known, last_value, last_since = fact
    by_period = (first_known - ddate).days
    by_deadline = by_period - (90 if is_annual else 45)
    changed = (last_since - first_known).days if last_value != first_value else None
    return {
        "period_end": by_period if by_period > 0 else None,
        "plus_45_90": by_deadline if by_deadline > 0 else None,
        "latest_value": changed,
        "both": by_period if by_period > 0 else None,
    }


def fact_lines(facts: Sequence[Sequence[Any]]) -> dict[str, tuple[int, int, Any, Any]]:
    """(facts, early facts, median days early, 90th percentile) by clock."""
    days: dict[str, list[int]] = {clock: [] for clock in CLOCKS}
    for fact in facts:
        for clock, value in days_early(fact).items():
            if value is not None:
                days[clock].append(value)
    result = {}
    for clock, values in days.items():
        quantiles = [float(q) for q in np.percentile(values, [50, 90])] if values else [None, None]
        result[clock] = (len(facts), len(values), *quantiles)
    return result


def leak_rows(
    conn: psycopg.Connection, ciks: Sequence[int], d0: dt.date, d1: dt.date
) -> tuple[Table, Table]:
    """The leak table over all companies, 50 at a time, and the fact part by item group."""
    cells: dict[str, np.ndarray] = {clock: np.zeros(5, dtype=int) for clock in CLOCKS}
    facts: list[Sequence[Any]] = []
    for start in range(0, len(ciks), LEAK_CHUNK):
        chunk = list(ciks[start : start + LEAK_CHUNK])
        for clock, *counts in conn.execute(
            "select clock, cells, differ, early_period, late_period, other_value"
            " from core.leak_table(%s, %s, %s)",
            (chunk, d0, d1),
        ):
            cells[clock] += np.array(counts, dtype=int)
        facts += conn.execute(LEAK_FACTS_SQL, (chunk,)).fetchall()
    header = ("clock", "cells", "differ", "early_period", "late_period", "other_value", "facts")
    header += ("early_facts", "median_days_early", "p90_days_early")
    lines = fact_lines(facts)
    main = [(clock, *(int(n) for n in cells[clock]), *lines[clock]) for clock in CLOCKS]
    groups = []
    for group, items in LEAK_GROUPS.items():
        part = fact_lines([fact for fact in facts if fact[0] in items])
        groups += [(group, clock, *part[clock]) for clock in CLOCKS]
    columns = ("items", "clock", "facts", "early_facts", "median_days_early", "p90_days_early")
    return (header, main), (columns, groups)


def run_leak(args: argparse.Namespace, config: Config) -> int:
    """`leak --d0 --d1`: reports/leak.csv and reports/leak_items.csv."""
    with db.connect(config.dsn) as conn:
        ciks = ever_in_a_cohort(conn)
        (header, rows), (columns, groups) = leak_rows(conn, ciks, args.d0, args.d1)
    print(f"{len(ciks)} companies, {args.d0} to {args.d1}, commit {git_commit()}")
    print_table(header, rows)
    write_csv(REPORTS / "leak.csv", header, rows)
    write_csv(REPORTS / "leak_items.csv", columns, groups)
    return 0


# lag, known-at rule, restatements

LAG_SQL = """
    select coalesce(f.afs, '(none)'),
           extract(year from c.period)::int,
           count(*),
           percentile_cont(0.5) within group (order by c.known_date - c.period),
           percentile_cont(0.9) within group (order by c.known_date - c.period)
      from core.filing_clock c
      join raw.filing f on f.filing_id = c.filing_id
     where c.form in ('10-K', '10-Q')
     group by 1, 2
     order by 1, 2
"""
KNOWN_AT_SQL = """
    select count(*),
           count(*) filter (where c.accepted::time >= time '17:30'),
           count(*) filter (where c.known_date > c.filed),
           count(*) filter (where c.filed > core.known_date(c.accepted, date '1900-01-01'))
      from core.filing_clock c
"""
RESTATED_SQL = """
    select coalesce(report.sector(s.sic::int), '(none)'),
           f.first_value,
           f.last_value
      from core.leak_facts(%s) f
      join lateral (
             select r.sic
               from raw.filing r
              where r.cik = f.cik
              order by r.accepted desc, r.adsh desc
              limit 1
           ) s on true
     where f.item = 'revenue'
       and f.qtrs = 1
"""


def percent(part: int, whole: int) -> float | None:
    """A percentage, or nothing."""
    return round(100 * part / whole, 4) if whole else None


def run_lag(args: argparse.Namespace, config: Config) -> int:
    """`report lag`: days from quarter end to known_date, and the cost of the known-at rule."""
    with db.connect(config.dsn) as conn:
        lag = conn.execute(LAG_SQL).fetchall()
        total, *parts = conn.execute(KNOWN_AT_SQL).fetchone()
    header = ("filer_status", "year", "filings", "median_days", "p90_days")
    write_csv(REPORTS / "lag.csv", header, lag)
    names = ("accepted_at_or_after_17_30", "known_after_filing_date", "filing_date_decides")
    rows = [(n, count, total, percent(count, total)) for n, count in zip(names, parts, strict=True)]
    columns = ("what", "filings", "of", "percent")
    write_csv(REPORTS / "known_at.csv", columns, rows)
    print_table(columns, rows)
    return 0


def restated_rows(facts: Iterable[tuple[str, Any, Any]]) -> list[tuple]:
    """Share of first-reported revenue quarters that were changed later, by sector.

    The size of a change is in percent of the first value, over changed quarters whose first value
    is not zero.
    """
    groups: dict[str, list[tuple[Any, Any]]] = defaultdict(list)
    for sector, first, last in facts:
        groups["all"].append((first, last))
        groups[sector].append((first, last))
    rows = []
    for sector in sorted(groups):
        pairs = groups[sector]
        changed = [(first, last) for first, last in pairs if first != last]
        sizes = [float(100 * abs(last - first) / abs(first)) for first, last in changed if first]
        median = float(np.median(sizes)) if sizes else None
        rows.append((sector, len(pairs), len(changed), percent(len(changed), len(pairs)), median))
    return rows


def run_restated(args: argparse.Namespace, config: Config) -> int:
    """`report restated`: companies that were ever in a cohort."""
    with db.connect(config.dsn) as conn:
        rows = restated_rows(conn.execute(RESTATED_SQL, (ever_in_a_cohort(conn),)).fetchall())
    header = ("sector", "quarters", "changed", "percent", "median_change_percent")
    write_csv(REPORTS / "restated.csv", header, rows)
    print_table(header, rows)
    return 0


def run_all(args: argparse.Namespace, config: Config) -> int:
    """`report all`: lag, restatements, and the back-test tables from their forecasts files."""
    run_lag(args, config)
    run_restated(args, config)
    for path in sorted(REPORTS.glob("**/backtest_forecasts.csv")):
        names = write_backtest_tables(path.parent)
        print(f"{path.parent.relative_to(ROOT)}: {len(names)} back-test tables")
    return 0


def run_export_tableau(args: argparse.Namespace, config: Config) -> int:
    """`export tableau`: three files whose numbers are those of reports/."""
    wanted = {
        "filing_lag.csv": REPORTS / "lag.csv",
        "restated.csv": REPORTS / "restated.csv",
        "errors.csv": REPORTS / "backtest_sector.csv",
    }
    for name, source in wanted.items():
        rows = read_csv(source)
        if not rows:
            raise UsageError(f"{source.relative_to(ROOT)} is missing; make it first (README)")
        keep = list(rows[0])
        if name == "errors.csv":
            keep = ["sector", "model", "rows", "companies", "mase"]
        write_csv(TABLEAU / name, keep, [[row[column] for column in keep] for row in rows])
        print(f"tableau/{name}: {len(rows)} rows")
    return 0
