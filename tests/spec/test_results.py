"""README.md and docs/RESULTS.md hold the numbers of reports/ (MEASUREMENT 1 and 9)."""

from __future__ import annotations

import importlib.util
import re
from types import ModuleType

import pytest
from spec_support import ROOT

pytestmark = pytest.mark.m2_10


@pytest.fixture(scope="module")
def results() -> ModuleType:
    spec = importlib.util.spec_from_file_location("results", ROOT / "scripts" / "results.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", ["README.md", "docs/RESULTS.md"])
def test_tables_equal_the_reports(results, name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    marks = re.findall(r"<!-- table (\w+) -->", text)
    assert marks
    assert set(marks) <= set(results.TABLES)
    assert len(marks) == text.count("<!-- end -->")
    assert results.fill(text) == text, "run: uv run python scripts/results.py --write"


def test_every_row_has_a_command_or_a_command_above(results) -> None:
    lines = results.store_table().splitlines()[2:]
    assert all(line.rstrip(" |").endswith("`") for line in lines)
