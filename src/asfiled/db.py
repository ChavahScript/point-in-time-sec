"""Schemas, migration, reference tables and the refresh of the two core views.

Files of `sql/schema` are applied once, in name order, and must not change afterwards. `sql/core`
and `sql/report` hold only derived objects: if one of their files changed, both schemas are dropped
and built again. The table `ref.applied_file` remembers what was applied. A second migration without
a change of a file writes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
from collections.abc import Iterable
from pathlib import Path

import psycopg

from asfiled.config import ROOT, AsFiledError, Config, UsageError, require_test_dsn
from asfiled.report_basic import print_status, read_csv

SQL = ROOT / "sql"
REFERENCE = ROOT / "reference"
SCHEMAS = ("ref", "raw", "core", "report")
CORE_ORDER = ("as_of.sql", "quarters.sql", "ttm.sql", "leak.sql")
VIEWS = ("core.filing_clock", "core.fact_version")
LOCK_KEY = 5433_2009
"""Advisory lock held by anything that writes: one writer at a time."""

INIT_SQL = """
create schema if not exists ref;
create schema if not exists raw;
create schema if not exists core;
create schema if not exists report;
create table if not exists ref.applied_file (
  path       text        not null,
  sha256     char(64)    not null,
  applied_at timestamptz not null default now(),
  constraint applied_file_pkey primary key (path)
);
"""


def connect(dsn: str) -> psycopg.Connection:
    """Open a connection; a refused one becomes a message that says what to start."""
    try:
        conn = psycopg.connect(dsn, connect_timeout=10, application_name="asfiled")
    except psycopg.OperationalError as error:
        raise UsageError(
            f"no connection to PostgreSQL: {str(error).strip()}\n"
            "Start the cluster on port 5433 and create the databases (README, Quick start)."
        ) from error
    conn.execute("set client_min_messages = warning")
    conn.execute("set timezone = 'UTC'")
    # psycopg prepares a statement on its fifth run, and PostgreSQL then may switch to a generic
    # plan, in which the company array is not known: one query of `check quarters` took 5 s
    # instead of 0.5 s. A plan for the actual arguments is made every time.
    conn.execute("set plan_cache_mode = force_custom_plan")
    conn.commit()
    return conn


def chosen_dsn(args: argparse.Namespace, config: Config) -> str:
    """The test DSN with --test (checked by EN-2), else the main one."""
    return require_test_dsn(config.test_dsn) if getattr(args, "test", False) else config.dsn


def lock_writer(conn: psycopg.Connection) -> None:
    """Wait until no other transaction of this program writes to this database."""
    conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))


def init(conn: psycopg.Connection) -> None:
    """Create the four schemas and the ledger of applied files."""
    conn.execute(INIT_SQL)


def sql_files(folder: str) -> list[Path]:
    """The files of one folder of sql/, in the order they are applied."""
    files = sorted((SQL / folder).glob("*.sql"))
    if folder == "core":
        files.sort(key=lambda p: (CORE_ORDER.index(p.name) if p.name in CORE_ORDER else 99, p.name))
    return files


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _apply(conn: psycopg.Connection, path: Path) -> None:
    name = path.relative_to(SQL).as_posix()
    try:
        conn.execute(path.read_text(encoding="utf-8"))
    except psycopg.Error as error:
        raise AsFiledError(f"sql/{name}: {str(error).strip()}") from error
    conn.execute(
        "insert into ref.applied_file (path, sha256) values (%s, %s)", (name, _digest(path))
    )


def _ledger(conn: psycopg.Connection) -> dict[str, str]:
    return dict(conn.execute("select path, sha256 from ref.applied_file").fetchall())


def _apply_schema(conn: psycopg.Connection) -> list[str]:
    applied = _ledger(conn)
    done = []
    for path in sql_files("schema"):
        name = path.relative_to(SQL).as_posix()
        if name not in applied:
            _apply(conn, path)
            done.append(name)
        elif applied[name] != _digest(path):
            raise AsFiledError(
                f"sql/{name} changed after it was applied. Put the change into a new file with a "
                "higher number, or create the database again."
            )
    return done


def _apply_derived(conn: psycopg.Connection) -> list[str]:
    paths = [*sql_files("core"), *sql_files("report")]
    wanted = {path.relative_to(SQL).as_posix(): _digest(path) for path in paths}
    applied = {k: v for k, v in _ledger(conn).items() if k.startswith(("core/", "report/"))}
    if wanted == applied:
        return []
    conn.execute("drop schema if exists report cascade")
    conn.execute("drop schema if exists core cascade")
    conn.execute("create schema core")
    conn.execute("create schema report")
    conn.execute("delete from ref.applied_file where path like 'core/%' or path like 'report/%'")
    for path in paths:
        _apply(conn, path)
    return list(wanted)


def migrate(conn: psycopg.Connection) -> list[str]:
    """Bring a database up to date in one transaction. Returns what was applied."""
    with conn.transaction():
        lock_writer(conn)
        init(conn)
        done = _apply_schema(conn)
        done += _apply_derived(conn)
        done += sync_reference(conn)
    return done


def _replace_table(
    conn: psycopg.Connection, table: str, columns: tuple[str, ...], rows: Iterable[tuple]
) -> None:
    names = ", ".join(columns)
    with conn.cursor() as cursor, cursor.copy(f"copy {table} ({names}) from stdin") as copy:
        for row in rows:
            copy.write_row(row)


def sync_items(conn: psycopg.Connection, path: Path) -> bool:
    """Make ref.item and ref.item_tag equal to a file. True if something changed."""
    rows = read_csv(path)
    if not rows:
        raise UsageError(f"{path} is missing or empty; it is committed, so restore it from git")
    items = sorted({(row["item"], row["kind"], row["clock"]) for row in rows})
    tags = sorted((row["item"], int(row["rank"]), row["tag"]) for row in rows)
    old_items = conn.execute("select item, kind, clock from ref.item order by 1").fetchall()
    old_tags = conn.execute("select item, rank, tag from ref.item_tag order by 1, 2").fetchall()
    if old_items == items and old_tags == tags:
        return False
    conn.execute("delete from ref.item_tag")
    conn.execute("delete from ref.item")
    _replace_table(conn, "ref.item", ("item", "kind", "clock"), items)
    _replace_table(conn, "ref.item_tag", ("item", "rank", "tag"), tags)
    return True


def sync_closed_days(conn: psycopg.Connection, path: Path) -> bool:
    """Make ref.closed_day equal to a file (columns day, reason, source). True if it changed."""
    rows = sorted((row["day"], row["reason"], row["source"]) for row in read_csv(path))
    old = conn.execute("select day::text, reason, source from ref.closed_day order by 1").fetchall()
    if old == rows:
        return False
    conn.execute("delete from ref.closed_day")
    _replace_table(conn, "ref.closed_day", ("day", "reason", "source"), rows)
    return True


def sync_reference(conn: psycopg.Connection) -> list[str]:
    """Load reference/ into ref and refresh the views if something changed."""
    changed = []
    if sync_items(conn, REFERENCE / "items.csv"):
        changed.append("reference/items.csv")
    days = REFERENCE / "edgar_closed_days.csv"
    if days.exists() and sync_closed_days(conn, days):
        changed.append("reference/edgar_closed_days.csv")
    if changed:
        refresh_views(conn)
    return changed


def refresh_views(conn: psycopg.Connection) -> list[str]:
    """DM-5: refresh the core views that exist, filing_clock first."""
    done = []
    for view in VIEWS:
        row = conn.execute("select to_regclass(%s) is not null", (view,)).fetchone()
        if row is not None and row[0]:
            conn.execute(f"refresh materialized view {view}")
            conn.execute(f"analyze {view}")
            done.append(view)
    return done


def run_init(args: argparse.Namespace, config: Config) -> int:
    with connect(chosen_dsn(args, config)) as conn:
        init(conn)
    print("schemas: " + ", ".join(SCHEMAS))
    return 0


def run_migrate(args: argparse.Namespace, config: Config) -> int:
    with connect(chosen_dsn(args, config)) as conn:
        done = migrate(conn)
    for name in done:
        print(f"applied {name}")
    print("nothing to do" if not done else f"{len(done)} applied")
    return 0


def run_status(args: argparse.Namespace, config: Config) -> int:
    with connect(chosen_dsn(args, config)) as conn:
        if conn.execute("select to_regclass('raw.num')").fetchone()[0] is None:
            raise UsageError("the database has no tables; run: uv run asfiled db migrate")
        print_status(conn, ROOT / "reports" / "store.csv" if args.write else None)
    return 0
