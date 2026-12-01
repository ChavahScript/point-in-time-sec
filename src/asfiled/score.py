"""Scores of a release (SPEC 27.6 and 27.7). Every lock has its own table; none is pooled."""

from __future__ import annotations

import argparse
import datetime as dt
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from asfiled import db, panel, report
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.core import bootstrap
from asfiled.report_basic import print_table, read_csv, write_csv
from asfiled.walk import file_sha256

REPORTS = ROOT / "reports"
RELEASES = ROOT / "release"
LOCKS = ("lock-2026-12", "lock-2027-01")
MEASURES = (
    "rows",
    "companies",
    "mase",
    "median_scaled_error",
    "median_relative_error",
    "win_rate",
    "intervals",
    "coverage",
    "mean_width",
)
COLUMNS = (
    "release",
    "info_date",
    "scored_through",
    "model",
    *MEASURES,
    "difference",
    "lo",
    "hi",
    "bootstrap",
)
Labels = Mapping[tuple[int, dt.date], tuple[float | None, dt.date | None, str]]
"""Actual value, the day it became known and the reason if there is none, by company and target."""


def check_sums(folder: Path) -> None:
    """Every asset must fit SHA256SUMS."""
    path = folder / "SHA256SUMS"
    if not path.exists():
        raise UsageError(f"{folder.name}/SHA256SUMS is missing; is the release there?")
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        if not (folder / name).exists() or file_sha256(folder / name) != digest:
            raise AsFiledError(f"{folder.name}/{name} does not fit SHA256SUMS")


def read_forecasts(folder: Path) -> list[dict[str, str]]:
    """The lines of a published forecasts file."""
    check_sums(folder)
    return read_csv(folder / "forecasts.csv")


def targets(lines: Sequence[Mapping[str, str]]) -> set[tuple[int, dt.date]]:
    """The (company, target quarter end) pairs of a release."""
    return {(int(line["cik"]), dt.date.fromisoformat(line["target_quarter_end"])) for line in lines}


def records(lines: Sequence[Mapping[str, str]], labels: Labels) -> list[dict[str, Any]]:
    """Forecast lines with outcomes, in the form that the back-test tables use."""
    result = []
    for line in lines:
        key = (int(line["cik"]), dt.date.fromisoformat(line["target_quarter_end"]))
        actual, known, reason = labels[key]
        numbers = {
            name: float(line[f"{name}_usd"]) if line[f"{name}_usd"] else None
            for name in ("lo80", "hi80", "scale", "last_year")
        }
        width = None
        if numbers["lo80"] is not None:
            width = (numbers["hi80"] - numbers["lo80"]) / numbers["scale"]
        result.append(
            {
                "origin": line["info_date"],
                "year": line["info_date"][:4],
                "cik": key[0],
                "name": line["name"],
                "target_end": key[1],
                "sector": line["sector"],
                "size_group": line["size_group"],
                "model": line["model"],
                "forecast": float(line["point_usd"]),
                "width": width,
                "fallbacks": "",
                "actual": actual,
                "label_known": known,
                "no_outcome": reason,
                **numbers,
            }
        )
    return result


def score_table(
    release: str, scored_through: dt.date, rows: Sequence[Mapping[str, Any]]
) -> list[tuple]:
    """One line per model over the common sample of one release."""
    sample = report.common_sample(rows)
    if not sample:
        return []
    models = report.by_model(sample)
    base = models[report.BASELINE]
    lines = []
    for model in report.MODELS:
        mine = models[model]
        values = report.metrics(mine, base)
        interval: tuple[Any, ...] = (None, None, None, "")
        if model != report.BASELINE:
            delta = np.array(
                [
                    [
                        b["scaled_error"] - m["scaled_error"]
                        for b, m in zip(base, mine, strict=True)
                    ],
                ]
            )
            result = bootstrap.one_way_companies(delta)
            interval = (result.point, result.lo, result.hi, bootstrap.COMPANIES_ONLY)
        head = (release, mine[0]["origin"], scored_through, model)
        lines.append((*head, *(values[name] for name in MEASURES), *interval))
    return lines


def counts(
    folder: Path,
    lines: Sequence[Mapping[str, str]],
    rows: Sequence[Mapping[str, Any]],
    other: Sequence[Mapping[str, str]] | None,
) -> list[tuple[str, int]]:
    """Cohort, exclusions, forecasts, outcomes, and the overlap with the other lock (EL-8)."""
    excluded = Counter(line["reason"] for line in read_csv(folder / "exclusions.csv"))
    missing = {(r["cik"], r["target_end"]): r["no_outcome"] for r in rows if r["actual"] is None}
    result = [(f"exclusions.csv {reason}", n) for reason, n in sorted(excluded.items())]
    result.append(("companies forecast", len(targets(lines))))
    result.append(("companies with an outcome", len(targets(lines)) - len(missing)))
    result += [(f"no outcome {why}", n) for why, n in sorted(Counter(missing.values()).items())]
    if other is not None:
        result.append(("(cik, target) pairs in both locks", len(targets(lines) & targets(other))))
    return result


def write_score(
    release: str,
    scored_through: dt.date,
    lines: Sequence[Mapping[str, str]],
    labels: Labels,
    folder: Path,
    other: Sequence[Mapping[str, str]] | None,
    reports: Path,
) -> list[Path]:
    """All files of one release. Returns their paths; the first one is the table."""
    rows = records(lines, labels)
    table = score_table(release, scored_through, rows)
    stem = "score-" + release.removeprefix("lock-")
    main = reports / f"{stem}.csv"
    write_csv(main, COLUMNS, table)
    detail = ("cik", "name", "target_end", "sector", "size_group", "model", "forecast", "lo80")
    detail += ("hi80", "scale", "last_year", "actual", "label_known", "no_outcome")
    write_csv(reports / f"{stem}_rows.csv", detail, [[row[c] for c in detail] for row in rows])
    summary = counts(folder, lines, rows, other)
    write_csv(reports / f"{stem}_counts.csv", ("what", "value"), summary)
    print(f"{release}, scored through {scored_through}")
    print_table(COLUMNS[3:-1], [line[3:-1] for line in table])
    print(f"difference to {report.BASELINE}: {bootstrap.COMPANIES_ONLY}")
    print_table(("what", "value"), summary)
    return [main, reports / f"{stem}_rows.csv", reports / f"{stem}_counts.csv"]


def read_labels(
    config: Config, lines: Sequence[Mapping[str, str]], info_date: dt.date
) -> tuple[Labels, dt.date]:
    """The outcomes the store knows, and the day it is complete to."""
    wanted = targets(lines)
    with db.connect(config.dsn) as conn:
        conn.execute("set default_transaction_read_only = on")
        conn.commit()
        through = panel.store_through(conn)
        if through <= info_date:
            raise UsageError(f"the store ends on {through}; load the newest filings first")
        outcomes = panel.read_outcomes(conn, sorted({cik for cik, _ in wanted}), through)
    return {key: panel.find_label(key[0], info_date, key[1], outcomes) for key in wanted}, through


def run_score(args: argparse.Namespace, config: Config) -> int:
    """`score --release lock-2026-12`."""
    folder = RELEASES / args.release
    lines = read_forecasts(folder)
    if not lines:
        raise UsageError(f"{args.release} holds no forecast")
    info_date = dt.date.fromisoformat(lines[0]["info_date"])
    labels, through = read_labels(config, lines, info_date)
    others = [RELEASES / name for name in LOCKS if name != args.release]
    other = next((read_forecasts(path) for path in others if path.exists()), None)
    written = write_score(args.release, through, lines, labels, folder, other, REPORTS)
    for path in written:
        print(path.relative_to(ROOT))
    return 0
