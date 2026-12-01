"""Fill a database from fixtures and dump every answer at some dates as text.

`uv run python tests/e2e/dump.py [--toy]` fills the test database (its content is replaced) and
prints the dump.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import psycopg

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "support"))

import spec_support as s

DATES = ("2009-06-30", "2018-05-15", "2020-06-15", "2026-01-15")
TOY_DATES = DATES[1:]


def fill(conn: psycopg.Connection, names: Sequence[str]) -> None:
    """Schemas, closed days of the fixture, the named fixtures in this order, the views."""
    from asfiled import db as database
    from asfiled.load import load_folder

    database.migrate(conn)
    s.empty(conn)
    database.sync_closed_days(conn, s.FIXTURES / "closed_days.csv")
    for name in names:
        load_folder(conn, s.FIXTURES / name, refresh=False)
    database.refresh_views(conn)


def cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value).strip()


def dump(conn: psycopg.Connection, dates: Sequence[str]) -> str:
    """as_of, quarters and ttm of all companies, one line per row, sorted."""
    ciks = s.all_ciks(conn)
    calls = [
        (
            "as_of",
            "select cik, item, ddate, qtrs, value, adsh, known_date, value_since, first_known,"
            " n_versions from core.as_of(%s::date, %s::int[])",
            (),
        ),
        (
            "quarters",
            f"select {', '.join(s.QUARTER_FIELDS)} from core.quarters(%s::date, %s::int[])",
            (),
        ),
    ]
    calls += [
        (
            f"ttm {item}",
            f"select {', '.join(s.TTM_FIELDS)} from core.ttm(%s::date, %s::int[], %s)",
            (item,),
        )
        for item in s.ITEMS
    ]
    lines = []
    for t in dates:
        for name, sql, more in calls:
            rows = conn.execute(sql, (t, ciks, *more)).fetchall()
            lines += sorted(f"{t}|{name}|" + "|".join(map(cell, row)) for row in rows)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    from asfiled.config import load_config, require_test_dsn

    toy = "--toy" in sys.argv
    with psycopg.connect(require_test_dsn(load_config().test_dsn)) as connection:
        fill(connection, s.TOY_FIXTURES if toy else s.ALL_FIXTURES)
        sys.stdout.write(dump(connection, TOY_DATES if toy else DATES))
        connection.rollback()
