"""CSV files of one fixed form, the commit of the code, and the summary of the database."""

from __future__ import annotations

import csv
import io
import os
import subprocess
from collections.abc import Iterable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from asfiled.config import ROOT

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


def git_commit() -> str:
    """The commit of the code, with `-dirty` if tracked files differ from it."""
    command = ["git", "-C", str(ROOT), "describe", "--always", "--abbrev=40", "--dirty"]
    command += ["--exclude", "*"]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else "unknown"


def print_table(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    """A plain text table with aligned columns."""
    lines = [list(header), *[[format_cell(value) for value in row] for row in rows]]
    widths = [max(len(line[i]) for line in lines) for i in range(len(header))]
    for line in lines:
        print(
            "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        )


def print_status(conn: psycopg.Connection) -> None:
    """Counts, bytes per row and the projected size for the whole load window (DATA 7)."""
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
