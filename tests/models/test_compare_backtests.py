"""scripts/compare_backtests.py (WF-8)."""

from __future__ import annotations

import importlib.util
from types import ModuleType

import pytest

from asfiled.config import ROOT

pytestmark = pytest.mark.m3_6


@pytest.fixture
def script() -> ModuleType:
    path = ROOT / "scripts" / "compare_backtests.py"
    spec = importlib.util.spec_from_file_location("compare_backtests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def line(**changes: str) -> dict[tuple[str, ...], dict[str, str]]:
    row = {
        "data_through": "2026-12-01",
        "origin": "2026-07-10",
        "cik": "1",
        "model": "ridge",
        "forecast": "5.0",
        "actual": "",
        "label_known": "",
        "no_outcome": "late",
    } | changes
    return {("2026-07-10", "1", "ridge"): row}


def test_a_new_outcome_is_allowed(script) -> None:
    later = line(data_through="2026-12-10", actual="6.0", label_known="2026-12-08", no_outcome="")
    assert script.compare(line(), later) == (1, 1, [])


@pytest.mark.parametrize(
    ("before", "changes"),
    [
        ({}, {"forecast": "5.1"}),
        ({}, {"actual": "6.0", "label_known": "2026-11-30"}),
        ({"actual": "6.0", "label_known": "2026-11-30"}, {"actual": "7.0"}),
    ],
)
def test_a_change_is_a_problem(script, before: dict[str, str], changes: dict[str, str]) -> None:
    later = line(**(before | changes), data_through="2026-12-10")
    assert len(script.compare(line(**before), later)[2]) == 1


def test_a_lost_line_is_a_problem(script) -> None:
    assert len(script.compare(line(), {})[2]) == 1


def test_a_new_line_at_an_origin_of_the_earlier_run_is_a_problem(script) -> None:
    """WF-8: a later end of the data adds outcomes, never a forecast at an earlier origin."""
    (row,) = line(data_through="2026-12-10").values()
    extra = row | {"cik": "2"}
    later = line(data_through="2026-12-10") | {("2026-07-10", "2", "ridge"): extra}
    both, new, problems = script.compare(line(), later)
    assert (both, new) == (1, 0)
    assert problems == ["('2026-07-10', '2', 'ridge'): only in the later run"]


def test_a_line_at_an_origin_only_the_later_run_has_is_allowed(script) -> None:
    (row,) = line(data_through="2027-01-10").values()
    later = line(data_through="2027-01-10") | {("2026-10-10", "1", "ridge"): row}
    assert script.compare(line(), later) == (1, 0, [])
