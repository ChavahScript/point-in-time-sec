"""Command line (SPEC 30).

Each command names a handler, a function `handler(args, config) -> int` in some module of this
package. A handler that does not exist yet makes the command print "not built yet" and exit 2, so
that a module can be added without a change of this file.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib
import importlib.util
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from asfiled import __version__
from asfiled.config import (
    EXIT_USAGE,
    ROOT,
    AsFiledError,
    Config,
    UsageError,
    load_config,
)
from asfiled.report_basic import track_runs

Handler = Callable[[argparse.Namespace, Config], int]


def _date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"not a date like 2026-12-10: {text}") from error


def _add(
    commands: argparse._SubParsersAction, name: str, target: str, text: str
) -> argparse.ArgumentParser:
    parser = commands.add_parser(name, help=text, description=text)
    parser.set_defaults(handler_target=target)
    return parser


def _group(
    commands: argparse._SubParsersAction, name: str, text: str
) -> argparse._SubParsersAction:
    parser = commands.add_parser(name, help=text, description=text)
    return parser.add_subparsers(dest=f"{name}_command", required=True, metavar="COMMAND")


def build_parser() -> argparse.ArgumentParser:
    """All commands of SPEC 30."""
    parser = argparse.ArgumentParser(prog="asfiled", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=__version__)
    top = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    _store_commands(top)
    _check_commands(top)
    _analysis_commands(top)
    return parser


def _store_commands(top: argparse._SubParsersAction) -> None:
    db = _group(top, "db", "create and describe the database")
    for name, text in (
        ("init", "create the four schemas"),
        ("migrate", "apply sql/schema, sql/core and sql/report"),
        ("status", "print counts and sizes"),
    ):
        cmd = _add(db, name, f"asfiled.db:run_{name}", text)
        cmd.add_argument("--test", action="store_true", help="use ASFILED_TEST_DSN")
        if name == "status":
            cmd.add_argument("--write", action="store_true", help="write reports/store.csv")

    fetch = _group(top, "fetch", "download from SEC (needs SEC_USER_AGENT)")
    cmd = _add(fetch, "fsds", "asfiled.fsds:run_fetch", "download quarterly zips")
    cmd.add_argument("quarter", nargs="?", help="such as 2026q3")
    cmd.add_argument("--range", dest="quarter_range", metavar="FIRST:LAST")
    cmd.add_argument("--load", action="store_true", help="load each file after its download")
    cmd.add_argument("--delete", action="store_true", help="delete each zip after its load")
    cmd.add_argument("--keep", action="store_true", help="allow other zips to wait in data/raw")
    cmd = _add(fetch, "days", "asfiled.days:run_fetch", "write reference/edgar_closed_days.csv")

    load = _group(top, "load", "load files into raw")
    cmd = _add(load, "fsds", "asfiled.load:run_fsds", "load one quarterly zip")
    cmd.add_argument("quarter", help="such as 2026q3")
    cmd.add_argument("--delete", action="store_true", help="delete the zip after the load")
    cmd.add_argument("--replace", action="store_true", help="replace a reposted file (LD-7)")
    cmd = _add(
        load, "fixture", "asfiled.load:run_fixture", "load a folder with sub.txt and num.txt"
    )
    cmd.add_argument("folder", type=Path, nargs="+")
    cmd.add_argument("--test", action="store_true", help="use ASFILED_TEST_DSN")

    api = _group(top, "api", "newest quarter from the SEC APIs (SPEC 16)")
    cmd = _add(api, "fetch", "asfiled.api:run_fetch", "download submissions and companyfacts")
    cmd.add_argument("--cohort", type=_date, required=True)
    cmd.add_argument("--through", type=_date, required=True, help="the information date")
    cmd = _add(api, "load", "asfiled.api:run_load", "load the downloaded responses")
    cmd.add_argument("--cohort", type=_date, default=dt.date(2026, 9, 30))
    cmd.add_argument("--through", type=_date, required=True, help="the information date")

    fixture = _group(top, "fixture", "committed fixtures")
    cmd = _add(fixture, "build", "asfiled.fixture:run_build", "write the 2009q2 fixture")
    cmd.add_argument("--zip", type=Path, required=True)

    golden = _group(top, "golden", "golden file")
    cmd = _add(golden, "sample", "asfiled.fixture:run_golden_sample", "print company-quarters")
    cmd.add_argument("--n", type=int, default=12)
    cmd = _add(golden, "fetch", "asfiled.fixture:run_golden_fetch", "download filing documents")
    cmd.add_argument("--n", type=int, default=12)


def _check_commands(top: argparse._SubParsersAction) -> None:
    check = _group(top, "check", "checks CK-1 to CK-8; each writes reports/NAME.csv")
    texts = {
        "counts": "CK-1 filings per quarter file",
        "identity": "CK-2 balance sheets that tie",
        "tz": "CK-3 time zone of acceptance times (network)",
        "feed2": "CK-4 second SEC feed (network)",
        "tags": "CK-5 filings without a revenue item",
        "days": "CK-6 closed days",
        "quarters": "CK-7 and CK-8 quarter sums and fourth quarters",
    }
    for name, text in texts.items():
        cmd = _add(check, name, f"asfiled.checks:run_{name}", text)
        if name == "feed2":
            cmd.add_argument("--n", type=int, default=2000, help="values to compare")
        if name == "quarters":
            cmd.add_argument("--no-network", action="store_true", help="CK-7 only")

    cmd = _add(
        check, "index", "asfiled.index_check:run", "CK-10 daily index against the store (network)"
    )
    cmd.add_argument("--first", type=_date, required=True)
    cmd.add_argument("--last", type=_date, required=True)
    cmd.add_argument("--cohort", type=_date, help="only the companies of this cohort")


def _analysis_commands(top: argparse._SubParsersAction) -> None:
    cohort = _group(top, "cohort", "cohorts (SPEC 18)")
    _add(cohort, "build", "asfiled.panel:run_cohort", "build the 13 cohorts")

    cmd = _add(top, "leak", "asfiled.report:run_leak", "leak table (SPEC 13)")
    cmd.add_argument("--d0", type=_date, required=True)
    cmd.add_argument("--d1", type=_date, required=True)

    panel = _group(top, "panel", "panel (SPEC 19)")
    cmd = _add(panel, "build", "asfiled.panel:run_panel", "build the panel")
    cmd.add_argument("--rehearse", type=_date, help="also a past date, for lock --dry-run")

    cmd = _add(top, "backtest", "asfiled.walk:run_backtest", "walk-forward back-test (SPEC 23)")
    cmd.add_argument("--data-through", type=_date, required=True)

    cmd = _add(top, "dashboard", "asfiled.dashboard:run_dashboard", "static site from reports/")
    cmd.add_argument("--reports", type=Path, default=ROOT / "reports")
    cmd.add_argument("--out", type=Path, default=ROOT / "site")

    cmd = _add(top, "lock", "asfiled.lock:run_lock", "write the files of a lock (SPEC 27)")
    cmd.add_argument("--info-date", type=_date, required=True)
    cmd.add_argument("--out", type=Path)
    cmd.add_argument("--dry-run", action="store_true")

    cmd = _add(top, "score", "asfiled.score:run_score", "score a release (SPEC 27.6)")
    cmd.add_argument("--release", required=True)

    report = _group(top, "report", "tables for reports/")
    for name in ("lag", "restated", "all"):
        _add(report, name, f"asfiled.report:run_{name}", f"write the {name} table")

    export = _group(top, "export", "exports")
    cmd = _add(export, "oracle", "asfiled.fixture:run_export_oracle", "raw rows for the oracle")
    cmd.add_argument("--ciks", required=True, help="company numbers separated by commas")
    cmd.add_argument("--out", type=Path, required=True)
    _add(export, "tableau", "asfiled.report:run_export_tableau", "three CSV files")

    workbook = _group(top, "workbook", "workbook (SPEC 28, later)")
    _add(workbook, "build", "asfiled.workbook_build:run_build", "build the workbook")
    cmd = _add(workbook, "lint", "asfiled.workbook_lint:run_lint", "check a workbook")
    cmd.add_argument("file", type=Path)
    cmd.add_argument("--sample", type=int, default=0)


def resolve(target: str) -> Handler:
    """The handler behind `module:function`, or a usage error when it is not built yet."""
    module_name, function = target.split(":")
    if importlib.util.find_spec(module_name) is None:
        raise UsageError(f"not built yet: {module_name} does not exist")
    handler = getattr(importlib.import_module(module_name), function, None)
    if handler is None:
        raise UsageError(f"not built yet: {module_name}.{function} does not exist")
    return handler


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and return its exit code."""
    args = build_parser().parse_args(argv)
    command = " ".join(["asfiled", *(sys.argv[1:] if argv is None else argv)])
    try:
        with track_runs(command):
            return resolve(args.handler_target)(args, load_config())
    except AsFiledError as error:
        print(f"asfiled: {error}", file=sys.stderr)
        return error.code
    except KeyboardInterrupt:
        print("asfiled: interrupted", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
