"""Markers, Hypothesis profiles and database fixtures (TESTING 2 and 3)."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import settings

from asfiled.config import UsageError, load_config, require_test_dsn

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
FIXTURES = TESTS / "fixtures"
STEP = re.compile(r"m\d_\d+")

settings.register_profile("ci", max_examples=100, deadline=None)
settings.register_profile("local", max_examples=300, deadline=None)
settings.register_profile("full", max_examples=2000, deadline=None)
settings.load_profile("ci" if os.environ.get("CI") else "local")


def pytest_configure(config: pytest.Config) -> None:
    try:
        require_test_dsn(load_config().test_dsn)
    except UsageError as error:
        pytest.exit(str(error), returncode=2)


def _done() -> set[str]:
    lines = (TESTS / "done.txt").read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in lines if line.strip()}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    in_ci = bool(os.environ.get("CI"))
    wants_full = re.search(r"\bfull_store\b", config.getoption("markexpr") or "") is not None
    done = _done()
    kept: list[pytest.Item] = []
    dropped: list[pytest.Item] = []
    for item in items:
        names = {mark.name for mark in item.iter_markers()}
        steps = {name for name in names if STEP.fullmatch(name)}
        unfinished = in_ci and bool(steps - done)
        no_data = in_ci and "needs_data" in names
        by_hand = "full_store" in names and not wants_full
        (dropped if unfinished or no_data or by_hand else kept).append(item)
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept


@pytest.fixture(scope="session")
def test_dsn() -> str:
    """The DSN of the test database; its name ends in _test (EN-2)."""
    return require_test_dsn(load_config().test_dsn)


@pytest.fixture
def db(test_dsn: str) -> Iterator:
    """A connection whose only transaction is rolled back at the end of the test."""
    import psycopg

    with psycopg.connect(test_dsn) as conn:
        conn.execute("set local client_min_messages = warning")
        if conn.execute("select to_regclass('raw.num')").fetchone()[0] is None:
            pytest.fail("the test database has no tables; run: uv run asfiled db migrate --test")
        try:
            yield conn
        finally:
            conn.rollback()


@pytest.fixture
def load_fixtures(db):
    """A function that fills the empty test database from committed fixtures.

    `load_fixtures("toy_a", "msft_fy2017")` empties raw, puts the closed days of the fixture into
    ref.closed_day, loads the named folders of tests/fixtures/ (or other paths), refreshes the views
    and returns the connection. The transaction of the test is rolled back as always.
    """
    from asfiled import db as database
    from asfiled.load import load_folder

    def load(*names: str | Path):
        db.execute("truncate raw.num, raw.filing, raw.batch")
        database.sync_closed_days(db, FIXTURES / "closed_days.csv")
        for name in names:
            load_folder(db, FIXTURES / name, refresh=False)
        database.refresh_views(db)
        return db

    return load
