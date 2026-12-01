"""Make tests/support importable and give the tests a database that they may commit to."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

SUPPORT = str(Path(__file__).resolve().parents[1] / "support")
if SUPPORT not in sys.path:
    sys.path.insert(0, SUPPORT)


@pytest.fixture
def scratch(test_dsn: str, monkeypatch: pytest.MonkeyPatch) -> Iterator:
    """An empty database that the commands take as their main and as their test database."""
    from spec_support import ScratchDatabase

    with ScratchDatabase(test_dsn, "scratch") as database:
        monkeypatch.setenv("ASFILED_TEST_DSN", database.dsn)
        monkeypatch.setenv("ASFILED_DSN", database.dsn)
        yield database
