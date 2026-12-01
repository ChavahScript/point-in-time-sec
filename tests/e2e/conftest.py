"""Make tests/support and this folder importable, and give the tests an empty database."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent / "support", HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


@pytest.fixture
def scratch(test_dsn: str) -> Iterator:
    """An empty database on the test server."""
    from spec_support import ScratchDatabase

    with ScratchDatabase(test_dsn, "e2e") as database:
        yield database
