"""The files of a release: forecasts at an information date, and what was excluded (SPEC 27).

`lock` writes a folder. Publishing it is a separate act of the repository owner (SPEC 27.5).
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from asfiled import panel, report, walk
from asfiled.api import Submission, round_ddate, submissions
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.load import FORMS
from asfiled.panel import PanelRow
from asfiled.report_basic import git_commit, read_csv, write_csv

REPORTS = ROOT / "reports"
PREREG = ROOT / "docs" / "rules" / "PREREG.md"
NEW_YORK = ZoneInfo("America/New_York")
HARD_STOPS = {
    dt.date(2026, 12, 10): dt.datetime(2026, 12, 13, 23, 59),
    dt.date(2027, 1, 10): dt.datetime(2027, 1, 18, 23, 59),
}
"""New York time after which a release of this date is not made any more (SPEC 27.2, EL-7)."""
FORECAST_COLUMNS = (
    "info_date",
    "cik",
    "name",
    "sector",
    "size_group",
    "last_known_quarter_end",
    "target_quarter_end",
    "target_fy",
    "target_fq",
    "model",
    "point_usd",
    "lo80_usd",
    "hi80_usd",
    "scale_usd",
    "last_year_usd",
    "n_train",
    "setting",
)
EXCLUSION_COLUMNS = ("cik", "name", "reason", "accession", "accepted_new_york")
EXCLUDING = ("already_reported_filing", "already_reported_8k", "no_panel_row")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


@dataclass(frozen=True)
class Exclusion:
    """One line of exclusions.csv. The note_ reasons do not exclude."""

    cik: int
    name: str
    reason: str
    accession: str = ""
    accepted: dt.datetime | None = None


# rules file


def named_dates(text: str) -> list[dt.date]:
    """The information dates that a rules file names: every date on a line about them."""
    lines = [line for line in text.splitlines() if "information date" in line.lower()]
    found = {dt.date.fromisoformat(day) for line in lines for day in ISO_DATE.findall(line)}
    return sorted(found)


def require_named(info_date: dt.date, prereg: Path) -> None:
    """SPEC 27.1: a lock accepts only an information date that the rules file names."""
    if not prereg.exists():
        raise UsageError(f"{prereg.name} is missing; the rules are committed before a lock")
    dates = named_dates(prereg.read_text(encoding="utf-8"))
    if info_date not in dates:
        names = ", ".join(day.isoformat() for day in dates)
        raise UsageError(f"{info_date} is not an information date of {prereg.name}: {names}")


def require_clean_tree(root: Path, out: Path) -> None:
    """Everything but the folder of the release itself must be committed."""
    command = ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all", "--", "."]
    if out.is_relative_to(root):
        command.append(f":(exclude){out.relative_to(root)}")
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode != 0 or done.stdout.strip():
        raise UsageError(
            "the working tree is not clean; commit first:\n" + (done.stdout or done.stderr).rstrip()
        )


def require_time(info_date: dt.date, now: dt.datetime) -> None:
    """After the information date (EL-2) and before the hard stop."""
    if now.date() <= info_date:
        raise UsageError(f"the information date {info_date} is not over yet in New York")
    stop = HARD_STOPS.get(info_date)
    if stop is not None and now > stop:
        raise UsageError(f"the hard stop of this lock was {stop} New York; the lock is missed")


# exclusions


def _items(sub: Submission) -> set[str]:
    return {item.strip() for item in sub.items.split(",")}


def _covers(sub: Submission, day: dt.date) -> bool:
    return (
        sub.form in FORMS and sub.report_date is not None and round_ddate(sub.report_date)[0] >= day
    )


def exclusions_of(
    row: PanelRow, feed: Iterable[Submission], publication: dt.datetime
) -> list[Exclusion]:
    """SPEC 27.3 for a company that has a panel row. Times are New York wall clock."""
    seen = sorted((s for s in feed if s.accepted < publication), key=lambda s: (s.accepted, s.adsh))
    of_last = [sub.accepted for sub in seen if _covers(sub, row.last_quarter_end)]
    result = []
    for sub in seen:
        day, items = sub.accepted.date(), _items(sub)
        reason = None
        if _covers(sub, row.target_end):
            reason = "already_reported_filing"
        elif sub.form.startswith("8-K") and "2.02" in items:
            if day > row.target_end:
                reason = "already_reported_8k"
            elif day > row.last_quarter_end and (not of_last or sub.accepted > of_last[0]):
                reason = "note_202_before_end"
        elif sub.form.startswith("8-K") and items & {"7.01", "8.01"} and day > row.last_quarter_end:
            reason = "note_701_801"
        if reason is not None:
            result.append(Exclusion(row.cik, row.name, reason, sub.adsh, sub.accepted))
    return result


def all_exclusions(
    cohort: Sequence[Mapping[str, str]],
    rows: Mapping[int, PanelRow],
    feeds: Mapping[int, Sequence[Submission]],
    publication: dt.datetime,
) -> list[Exclusion]:
    """Every line of exclusions.csv, by company and time."""
    result = []
    for member in sorted(cohort, key=lambda line: int(line["cik"])):
        cik = int(member["cik"])
        if cik not in rows:
            result.append(Exclusion(cik, member["name"], "no_panel_row"))
        else:
            result += exclusions_of(rows[cik], feeds.get(cik, ()), publication)
    return result


def read_feeds(
    config: Config, info_date: dt.date, ciks: Iterable[int]
) -> tuple[dict[int, list[Submission]], dict[str, int]]:
    """The newest stored submissions of each company, fetched for the information date or later.

    The second result counts companies per folder; "none" is a company without a stored response.
    """
    folders = []
    if config.api_dir.exists():
        for path in config.api_dir.iterdir():
            if ISO_DATE.fullmatch(path.name) and path.name >= info_date.isoformat():
                folders.append(path)
    feeds: dict[int, list[Submission]] = {}
    used: Counter[str] = Counter()
    for cik in ciks:
        for folder in sorted(folders, reverse=True):
            path = folder / f"CIK{cik:010d}.submissions.json.gz"
            if path.exists():
                body = json.loads(gzip.decompress(path.read_bytes()))
                feeds[cik] = submissions(body["filings"]["recent"])
                used[folder.name] += 1
                break
        else:
            used["none"] += 1
    return feeds, dict(sorted(used.items()))


# release files


def forecast_lines(
    info_date: dt.date,
    rows: Mapping[int, PanelRow],
    forecasts: Iterable[walk.Forecast],
    excluded: set[int],
) -> list[tuple]:
    """Lines of forecasts.csv, by company and model."""
    order = {model: i for i, model in enumerate(report.MODELS)}
    lines = []
    for item in sorted(forecasts, key=lambda f: (f.cik, order[f.model])):
        if item.cik in excluded:
            continue
        row = rows[item.cik]
        lines.append(
            (
                info_date,
                row.cik,
                row.name,
                row.sector,
                row.size_group,
                row.last_quarter_end,
                row.target_end,
                row.target_fy,
                row.target_fq,
                item.model,
                item.forecast,
                item.lo80,
                item.hi80,
                row.scale,
                row.last_year,
                item.n_train,
                item.setting,
            )
        )
    return lines


def backtest_records(
    grid_rows: Sequence[PanelRow], info_date: dt.date, dry_run: bool
) -> tuple[list[dict[str, Any]], str]:
    """The records of the back-test with data through the information date, and where they come
    from. A dry run without such a file makes the back-test in memory and says so.
    """
    for folder in (REPORTS, REPORTS / f"backtest_{info_date}"):
        path = folder / "backtest_forecasts.csv"
        lines = read_csv(path)
        if lines and lines[0]["data_through"] == info_date.isoformat():
            return report.read_records(path), path.relative_to(REPORTS.parent).as_posix()
    if not dry_run:
        raise UsageError(f"run first: asfiled backtest --data-through {info_date}")
    made = walk.backtest(grid_rows, info_date)
    with tempfile.TemporaryDirectory() as folder_name:
        path = Path(folder_name) / "forecasts.csv"
        write_csv(path, walk.FORECAST_COLUMNS, walk.forecast_lines(made, made.scored))
        source = f"made in memory by the dry run, data through {info_date}"
        return report.read_records(path), source


def compare_with_backtest(
    earlier: Iterable[walk.Forecast], records: Iterable[Mapping[str, Any]]
) -> int:
    """The calibration forecasts made again must equal the published back-test exactly."""
    published = {(r["origin"], r["cik"], r["model"]): r["forecast"] for r in records}
    compared = 0
    for item in earlier:
        key = (item.origin.isoformat(), item.cik, item.model)
        if key in published:
            compared += 1
            if published[key] != item.forecast:
                raise AsFiledError(f"forecast {key} differs from the back-test; run it again")
    return compared


def write_sums(folder: Path, names: Iterable[str]) -> None:
    """SHA256SUMS over the assets, in the format of shasum."""
    lines = [f"{walk.file_sha256(folder / name)}  {name}\n" for name in sorted(names)]
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")


REHEARSAL = """REHEARSAL. Made with --dry-run to try the procedure. Not a release, not published.

"""
NOTES = """Forecasts of next-quarter revenue, information date {info_date}.

The files are described in docs/SPEC.md section 27.4. Check them with:

    shasum -a 256 -c SHA256SUMS
"""


def release(args: argparse.Namespace, config: Config, out: Path, now: dt.datetime) -> None:
    """Write every file of SPEC 27.4 into `out`."""
    info_date = args.info_date
    meta = walk.panel_meta(config)
    walk.require_data(meta, info_date)
    cohort_day = panel.cohort_in_force(info_date)
    cohort_path = REPORTS / f"cohort_{cohort_day}.csv"
    cohort = read_csv(cohort_path)
    if not cohort:
        raise UsageError(f"{cohort_path.name} is missing; run: asfiled cohort build")
    grid_rows = panel.read_panel(panel.panel_dir(config) / "panel_grid.csv")
    here = panel.read_panel(panel.panel_file(config, info_date))
    rows = {row.cik: row for row in here if row.origin == info_date}
    forecasts, earlier = walk.live(grid_rows, list(rows.values()), info_date)
    records, source = backtest_records(grid_rows, info_date, args.dry_run)
    compared = compare_with_backtest(earlier, records)
    feeds, folders = read_feeds(config, info_date, sorted(rows))
    if "none" in folders and not args.dry_run:
        raise UsageError(
            f"{folders['none']} companies have no submissions of {info_date} or later; run: "
            "asfiled api fetch"
        )
    lines = all_exclusions(cohort, rows, feeds, now)
    excluded = {line.cik for line in lines if line.reason in EXCLUDING}

    out.mkdir(parents=True, exist_ok=True)
    table = forecast_lines(info_date, rows, forecasts, excluded)
    write_csv(out / "forecasts.csv", FORECAST_COLUMNS, table)
    write_csv(
        out / "exclusions.csv",
        EXCLUSION_COLUMNS,
        [(x.cik, x.name, x.reason, x.accession, x.accepted) for x in lines],
    )
    shutil.copyfile(cohort_path, out / cohort_path.name)
    shutil.copyfile(PREREG, out / "prereg.md")
    header, combined = report.combined(report.backtest_tables(records), info_date)
    write_csv(out / "backtest.csv", header, combined)
    kept = [rows[cik] for cik in sorted(rows) if cik not in excluded]
    manifest = {
        "info_date": info_date.isoformat(),
        "data_through": info_date.isoformat(),
        "dry_run": bool(args.dry_run),
        "commit": git_commit(),
        "uv_lock_sha256": walk.file_sha256(ROOT / "uv.lock"),
        "commands": _commands(info_date, from_file=not source.startswith("made in memory")),
        "backtest": source,
        "platform": walk.platform_facts(),
        "panel": meta["panels"] | {"commit": meta["commit"], "through": meta["through"]},
        "store": {
            name: meta[name] for name in ("companies", "filings", "numbers", "versions", "batches")
        },
        "exclusions_checked_at_new_york": now.isoformat(timespec="seconds"),
        "submissions_folders": folders,
        "counts": {
            "cohort": len(cohort),
            "lines_of_exclusions": dict(sorted(Counter(x.reason for x in lines).items())),
            "excluded_companies": len(excluded),
            "forecast_companies": len(kept),
            "target_not_ended_at_check": sum(row.target_end >= now.date() for row in kept),
        },
        "calibration_forecasts_equal_to_backtest": compared,
        "manual_list_decisions": [
            {name: line[name] for name in ("adsh", "decision", "note")}
            for line in read_csv(REPORTS / "api_manual.csv")
            if line["decision"]
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    assets = ["forecasts.csv", "exclusions.csv", cohort_path.name, "prereg.md", "backtest.csv"]
    write_sums(out, [*assets, "manifest.json"])
    notes = (REHEARSAL if args.dry_run else "") + NOTES.format(info_date=info_date)
    (out / "NOTES.md").write_text(notes, encoding="utf-8")
    for name, count in manifest["counts"].items():
        print(f"{name}: {count}")


def _commands(info_date: dt.date, from_file: bool) -> list[str]:
    """The commands behind the files; the back-test command only if its file was read."""
    backtest = [f"asfiled backtest --data-through {info_date}"] if from_file else []
    return ["asfiled panel build", *backtest, "asfiled " + " ".join(sys.argv[1:])]


def run_lock(args: argparse.Namespace, config: Config) -> int:
    """`lock --info-date D --out FOLDER`. A dry run skips the checks of date, time and tree."""
    walk.single_thread()
    now = dt.datetime.now(NEW_YORK).replace(tzinfo=None, microsecond=0)
    name = f"lock-{args.info_date:%Y-%m}"
    default = config.data_dir / "dry-run" / name if args.dry_run else ROOT / "release" / name
    out = (args.out or default).resolve()
    if args.dry_run:
        if not PREREG.exists():
            raise UsageError(f"{PREREG.name} is missing; the rules are committed before a lock")
    else:
        require_named(args.info_date, PREREG)
        require_time(args.info_date, now)
        require_clean_tree(ROOT, out)
    release(args, config, out, now)
    print(f"written to {out.name}; check with: shasum -a 256 -c SHA256SUMS")
    return 0
