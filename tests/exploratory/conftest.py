"""The tests of the exploratory network run only when asked for: -m m5_1 (docs/EXPLORATORY.md).

They need torch from the optional group: uv sync --locked --group exploratory. They are not step
tests of the plan or of the locks, so a run of the whole suite deselects them, as it deselects the
full-store tests.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

MARK = "m5_1"
SUPPORT = str(Path(__file__).resolve().parents[1] / "support")
if SUPPORT not in sys.path:
    sys.path.insert(0, SUPPORT)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if re.search(rf"\b{MARK}\b", config.getoption("markexpr") or ""):
        return
    dropped = [item for item in items if item.get_closest_marker(MARK)]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = [item for item in items if not item.get_closest_marker(MARK)]
