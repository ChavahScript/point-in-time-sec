"""CSV files of one fixed form, the commit of the code, and the summary of the database."""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import io
import os
import subprocess
from collections.abc import Iterable, Iterator, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from asfiled.config import ROOT

OUTPUTS = ("reports", "manifest", "tableau", "release")
"""Folders that commands write to."""
RUNS = ROOT / "reports" / "runs.csv"
RUN_COLUMNS = ("file", "command", "commit", "finished_utc", "rows", "sha256")
VIEW_BYTES_PER_NUMBER = 190
"""Version view with its index, per kept number (SPEC 31)."""
WINDOW_QUARTERS = 63
"""Quarter files of the load window 2011q1 to 2026q3."""

NUMBERS_PER_FILE_SQL = """
    select b.name,
           count(*) as numbers
      from raw.batch b
      join raw.filing f using (batch_id)
      join raw.num n using (filing_id)
     where b.source = 'fsds'
       and b.name >= '2011q1'
     group by b.name
     order by b.name
"""


def format_cell(value: Any) -> str:
    """ISO dates, no thousands separators, empty text for null, plain notation for numbers."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    """Write UTF-8, comma, header, newline line ends (SPEC 30). Rows come sorted by the caller."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([format_cell(value) for value in row])
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(buffer.getvalue(), encoding="utf-8", newline="")
    os.replace(part, path)


def read_csv(path: Path) -> list[dict[str, str]]:
    """Rows as dictionaries; an empty list if the file does not exist."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _git(*args: str) -> str | None:
    command = ["git", "-C", str(ROOT), *args]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def git_commit() -> str:
    """The commit of the code, with `-dirty` if a tracked file differs from it.

    Files that commands write (OUTPUTS) do not count: the second of two reports is not dirty
    because the first one was written.
    """
    head = _git("rev-parse", "HEAD")
    if head is None:
        return "unknown"
    ignored = [f":(exclude){name}" for name in OUTPUTS]
    changed = _git("status", "--porcelain", "--untracked-files=no", "--", ".", *ignored)
    return f"{head}-dirty" if changed or changed is None else head


@contextlib.contextmanager
def track_runs(command: str) -> Iterator[None]:
    """Note in reports/runs.csv which command wrote which table, when and at which commit."""
    before = {path: path.stat().st_mtime_ns for path in _tables()}
    yield
    written = [path for path in _tables() if before.get(path) != path.stat().st_mtime_ns]
    if not written:
        return
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = {row["file"]: tuple(row[name] for name in RUN_COLUMNS) for row in read_csv(RUNS)}
    commit = git_commit()
    for path in written:
        name = path.relative_to(ROOT).as_posix()
        rows = max(0, path.read_bytes().count(b"\n") - 1)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines[name] = (name, command, commit, now, rows, digest)
    write_csv(RUNS, RUN_COLUMNS, [lines[name] for name in sorted(lines)])


def _tables() -> list[Path]:
    folders = [ROOT / "reports", ROOT / "tableau"]
    return [path for folder in folders for path in folder.glob("**/*.csv") if path != RUNS]


def print_table(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    """A plain text table with aligned columns."""
    lines = [list(header), *[[format_cell(value) for value in row] for row in rows]]
    widths = [max(len(line[i]) for line in lines) for i in range(len(header))]
    for line in lines:
        print(
            "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        )


def print_status(conn: psycopg.Connection, path: Path | None = None) -> None:
    """Counts, bytes per row and the projected size for the whole load window (DATA 7).

    With a path the table is written too.
    """
    companies, filings, numbers = conn.execute(
        "select (select count(distinct cik) from raw.filing),"
        " (select count(*) from raw.filing),"
        " (select count(*) from raw.num)"
    ).fetchone()
    batches = conn.execute(
        "select source, count(*) from raw.batch group by source order by source"
    ).fetchall()
    raw_bytes, database_bytes = conn.execute(
        "select pg_total_relation_size('raw.num') + pg_total_relation_size('raw.filing'),"
        " pg_database_size(current_database())"
    ).fetchone()
    rows: list[Sequence[Any]] = [
        ("companies", companies),
        ("filings", filings),
        ("numbers", numbers),
        *[(f"batches {source}", count) for source, count in batches],
        ("raw bytes", raw_bytes),
        ("database bytes", database_bytes),
    ]
    view = conn.execute("select to_regclass('core.fact_version')::text").fetchone()[0]
    if view is not None:
        versions, size = conn.execute(
            "select (select count(*) from core.fact_version),"
            " pg_total_relation_size('core.fact_version')"
        ).fetchone()
        rows += [("versions", versions), ("version view bytes", size)]
    rows += _projection(conn, numbers, raw_bytes)
    print_table(("what", "value"), rows)
    if path is not None:
        commit = git_commit()
        write_csv(path, ("what", "value", "commit"), [(*row, commit) for row in rows])


def _projection(
    conn: psycopg.Connection, numbers: int, raw_bytes: int
) -> list[tuple[str, int | str]]:
    """Projected size: mean numbers per loaded quarter file, times files, times bytes."""
    per_file = [count for _, count in conn.execute(NUMBERS_PER_FILE_SQL).fetchall()]
    if not per_file or not numbers:
        return [("projection", "no quarter file of the window is loaded")]
    raw_per_number = raw_bytes / numbers
    bytes_per_number = raw_per_number + VIEW_BYTES_PER_NUMBER
    projected = sum(per_file) / len(per_file) * WINDOW_QUARTERS
    return [
        ("raw bytes per number", f"{raw_per_number:.1f}"),
        ("raw and view bytes per number", f"{bytes_per_number:.1f}"),
        ("quarter files of the window loaded", len(per_file)),
        ("projected numbers", round(projected)),
        ("projected bytes", round(projected * bytes_per_number)),
    ]
