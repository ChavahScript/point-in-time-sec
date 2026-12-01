"""Workbook linter: XL-T1 to XL-T3 (SPEC 28.6 and 28.7). Later milestone (PLAN M1)."""

from __future__ import annotations

import hashlib
import importlib.util
import re
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.m1_1,
    pytest.mark.skipif(
        importlib.util.find_spec("asfiled.workbook_lint") is None,
        reason="not built yet: the workbook is a later milestone (PLAN M1)",
    ),
]
NAME = "Invented Person"


@pytest.fixture
def workbook(tmp_path: Path) -> Path:
    """One literal number in a formula, one input without a link, one error cell, a name set."""
    import openpyxl

    book = openpyxl.Workbook()
    inputs = book.active
    inputs.title = "Inputs"
    inputs.append(["line", "year", "value", "link"])
    inputs.append(["Revenue", 2025, 100, "https://www.sec.gov/Archives/edgar/data/1/x.htm"])
    inputs.append(["Costs", 2025, 60, None])
    sheet = book.create_sheet("IS")
    for i in range(1, 12):
        sheet.cell(row=i, column=1, value="=Inputs!C2")
    sheet["B1"] = "=Inputs!C2*1.07"
    sheet["B2"] = "#DIV/0!"
    sheet["B2"].data_type = "e"
    book.properties.creator = None
    book.properties.lastModifiedBy = NAME
    path = tmp_path / "small.xlsx"
    book.save(path)
    return path


def lint(path: Path, capsys, *more: str) -> str:
    from asfiled import cli

    cli.main(["workbook", "lint", str(path), *more])
    text = capsys.readouterr()
    return text.out + text.err


def test_xl_t1_counts(workbook: Path, capsys) -> None:
    text = lint(workbook, capsys)
    assert re.search(r"literal[^\n]*\b1\b", text)
    assert re.search(r"link[^\n]*\b1\b", text)
    assert re.search(r"error[^\n]*\b1\b", text)
    assert "lastModifiedBy" in text
    assert NAME not in text


def test_xl_t2_read_only(workbook: Path, capsys) -> None:
    before = hashlib.sha256(workbook.read_bytes()).hexdigest()
    lint(workbook, capsys, "--sample", "10")
    assert hashlib.sha256(workbook.read_bytes()).hexdigest() == before


def test_xl_t3_sample(workbook: Path, capsys) -> None:
    def digest(cell: str) -> str:
        return hashlib.sha256(f"as-filed-reperform-v1:{cell}".encode()).hexdigest()

    assert digest("IS!D10").startswith("7e6d63d79addbd04")
    cells = [f"IS!A{i}" for i in range(1, 12)] + ["IS!B1"]
    chosen = sorted(cells, key=digest)[:10]
    text = lint(workbook, capsys, "--sample", "10")
    for cell in cells:
        found = re.search(rf"\b{re.escape(cell)}\b", text) is not None
        if cell != "IS!B1":
            assert found is (cell in chosen), cell
