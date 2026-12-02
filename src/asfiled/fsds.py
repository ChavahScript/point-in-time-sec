"""Quarterly zips of the Financial Statement Data Sets: names, manifest, download (SPEC 14)."""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

from asfiled.config import ROOT, Config, UsageError
from asfiled.http import Client, Download, check_free_space, check_waiting
from asfiled.report_basic import git_commit, read_csv, write_csv

BASE_URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets"
MANIFEST = ROOT / "manifest" / "fsds.csv"
QUARTER = re.compile(r"(20\d\d)q([1-4])")

SUB_REASONS = ("form", "not_us", "no_sic", "financial", "already_loaded")
NUM_REASONS = (
    "filing_not_kept",
    "tag_not_in_list",
    "not_us_gaap",
    "not_usd",
    "segments",
    "coreg",
    "blank_value",
    "long_duration",
    "two_values",
)
MANIFEST_COLUMNS = (
    "quarter",
    "url",
    "sha256",
    "bytes",
    "fetched_at_utc",
    "loaded_at_utc",
    "sub_read",
    "sub_kept",
    "num_read",
    "num_kept",
    *SUB_REASONS,
    *NUM_REASONS,
    "duplicate_same",
    "n_10k",
    "n_10q",
    "tool_commit",
)


def check_quarter(text: str) -> str:
    """A quarter such as 2026q3."""
    if not QUARTER.fullmatch(text):
        raise UsageError(f"not a quarter like 2026q3: {text}")
    return text


def quarter_range(text: str) -> list[str]:
    """All quarters of FIRST:LAST, both included."""
    first, _, last = text.partition(":")
    check_quarter(first)
    check_quarter(last)
    names = [f"{y}q{q}" for y in range(2000, 2100) for q in range(1, 5)]
    chosen = [name for name in names if first <= name <= last]
    if not chosen:
        raise UsageError(f"the range {text} is empty")
    return chosen


def url_of(quarter: str) -> str:
    """Where SEC serves the file of one quarter."""
    return f"{BASE_URL}/{quarter}.zip"


def zip_path(config: Config, quarter: str) -> Path:
    """Where the file of one quarter is stored."""
    return config.raw_dir / f"{quarter}.zip"


def utc_text(moment: dt.datetime) -> str:
    """A UTC time as 2026-12-01T21:00:00Z."""
    return moment.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def manifest_row(quarter: str, path: Path | None = None) -> dict[str, str] | None:
    """The manifest row of one quarter, if there is one."""
    rows = read_csv(path or MANIFEST)
    return next((row for row in rows if row["quarter"] == quarter), None)


def update_manifest(quarter: str, values: dict[str, object], path: Path | None = None) -> None:
    """Set columns of one row; rows stay sorted by quarter."""
    target = path or MANIFEST
    rows = {row["quarter"]: dict(row) for row in read_csv(target)}
    row = rows.setdefault(quarter, {"quarter": quarter})
    row.update({key: "" if value is None else str(value) for key, value in values.items()})
    table = [[rows[key].get(name, "") for name in MANIFEST_COLUMNS] for key in sorted(rows)]
    write_csv(target, MANIFEST_COLUMNS, table)


def fetch(client: Client, config: Config, quarter: str, keep: bool) -> Download:
    """Download one quarter and write its manifest row. Checks come before the request."""
    config.raw_dir.mkdir(parents=True, exist_ok=True)
    check_waiting(config.raw_dir, f"{quarter}.zip", keep)
    check_free_space(config.raw_dir)
    result = client.download(url_of(quarter), zip_path(config, quarter))
    old = manifest_row(quarter)
    if old is not None and old["sha256"] != result.sha256 and old["loaded_at_utc"]:
        print(f"{quarter}: reposted by SEC, manifest {old['sha256']}, now {result.sha256}")
        return result
    values: dict[str, object] = {
        "url": result.url,
        "sha256": result.sha256,
        "bytes": result.bytes,
        "fetched_at_utc": utc_text(result.fetched_at),
        "tool_commit": git_commit(),
    }
    update_manifest(quarter, values)
    return result


def _loaded_quarters(config: Config) -> set[str]:
    from asfiled import db

    with db.connect(config.dsn) as conn:
        rows = conn.execute("select name from raw.batch where source = 'fsds'").fetchall()
    return {name for (name,) in rows}


def run_fetch(args: argparse.Namespace, config: Config) -> int:
    """`fetch fsds`: one quarter or a range, one zip at a time."""
    from asfiled import load

    if (args.quarter is None) == (args.quarter_range is None):
        raise UsageError("give one quarter, or --range FIRST:LAST")
    quarters = quarter_range(args.quarter_range) if args.quarter_range else [args.quarter]
    for quarter in quarters:
        check_quarter(quarter)
    if args.delete and not args.load:
        raise UsageError("--delete needs --load")
    if len(quarters) > 1 and not (args.load and args.delete) and not args.keep:
        raise UsageError("a range needs --load --delete, or --keep (DL-7)")
    changed = False
    try:
        with Client.from_config(config) as client:
            done = _loaded_quarters(config) if args.load else set()
            for quarter in quarters:
                if quarter in done:
                    print(f"{quarter}: already loaded, skipped")
                    continue
                path = zip_path(config, quarter)
                result = fetch(client, config, quarter, args.keep)
                print(f"{quarter}: {result.bytes} bytes, sha256 {result.sha256}")
                if args.load:
                    changed |= load.load_quarter(config, quarter, refresh=False)
                    if args.delete:
                        path.unlink()
    finally:
        # DM-5: the quarters loaded before a failure are committed; the views must show them.
        if changed:
            load.refresh(config)
    return 0
