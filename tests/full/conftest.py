"""The real database, read-only, and the table of results (TESTING 9)."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

SUPPORT = str(Path(__file__).resolve().parents[1] / "support")
if SUPPORT not in sys.path:
    sys.path.insert(0, SUPPORT)

SEED = 20261130
RESULTS: list[tuple[str, str, str]] = []


@pytest.fixture
def store() -> Iterator:
    """A read-only connection to the main database. Skipped when it holds no filings."""
    import psycopg

    from asfiled.config import load_config

    try:
        conn = psycopg.connect(load_config().dsn)
    except psycopg.OperationalError as error:
        pytest.skip(f"no main database: {error}")
    with conn:
        conn.read_only = True
        if conn.execute("select to_regclass('core.fact_version')").fetchone()[0] is None:
            pytest.skip("the main database has no views; run: uv run asfiled db migrate")
        if conn.execute("select count(*) from raw.filing").fetchone()[0] < 1000:
            pytest.skip("the main database holds no full history (step 2.7)")
        yield conn
        conn.rollback()


@pytest.fixture
def record():
    """`record("FS-T1", "dates", 1000)` adds a line to reports/full_store.csv."""

    def add(test: str, name: str, value: object) -> None:
        RESULTS.append((test, name, str(value)))

    return add


@pytest.fixture(scope="session", autouse=True)
def write_results() -> Iterator[None]:
    yield
    if not RESULTS:
        return
    import psycopg

    from asfiled.config import load_config
    from asfiled.report_basic import git_commit, read_csv, write_csv

    with psycopg.connect(load_config().dsn) as conn:
        conn.read_only = True
        filings, numbers, versions = conn.execute(
            "select (select count(*) from raw.filing), (select count(*) from raw.num),"
            " (select count(*) from core.fact_version)"
        ).fetchone()
    commit = git_commit()
    rows = [
        (test, name, value, SEED, filings, numbers, versions, commit)
        for test, name, value in RESULTS
    ]
    header = ("test", "name", "value", "seed", "filings", "numbers", "versions", "commit")
    path = Path(__file__).resolve().parents[2] / "reports" / "full_store.csv"
    # Lines of tests that did not run this time stay, with their own counts and commit.
    ran = {row[0] for row in rows}
    kept = [tuple(old[name] for name in header) for old in read_csv(path) if old["test"] not in ran]
    write_csv(path, header, sorted(kept + rows, key=lambda row: row[0]))
