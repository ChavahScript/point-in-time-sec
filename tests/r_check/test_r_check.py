"""R reproduction of the leak table and the back-test summary (r/, reports/r_*.csv).

The tests that run R need `Rscript` and skip without it (CI has none); the others read the
committed files only. The answer keys are the committed Python tables.
"""

from __future__ import annotations

import csv
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from asfiled.config import ROOT

pytestmark = [pytest.mark.m4_2, pytest.mark.r_check]

REPORTS = ROOT / "reports"
TOLERANCE = 1e-9
TABLES = {
    "backtest_overall": ("sample", "model"),
    "backtest_year": ("year", "model"),
    "backtest_sector": ("sector", "model"),
    "backtest_size": ("size_group", "model"),
    "leak": ("clock",),
    "leak_items": ("items", "clock"),
}
RSCRIPT = shutil.which("Rscript") or "/opt/homebrew/bin/Rscript"
needs_r = pytest.mark.skipif(not Path(RSCRIPT).exists(), reason="Rscript is not installed")


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def same(a: str, b: str) -> bool:
    if a == "" or b == "":
        return a == b
    try:
        x, y = float(a), float(b)
    except ValueError:
        return a == b
    return abs(x - y) <= TOLERANCE * max(1.0, abs(x), abs(y))


def compare(folder: Path, name: str) -> tuple[int, int]:
    """(cells compared, cells that differ) of one table, in Python."""
    keys = TABLES[name]
    py = {tuple(r[k] for k in keys): r for r in read(folder / f"{name}.csv")}
    r = {tuple(x[k] for k in keys): x for x in read(folder / f"r_{name}.csv")}
    columns = [c for c in next(iter(py.values())) if c not in keys]
    cells = differ = 0
    for key in sorted(set(py) | set(r)):
        for column in columns:
            cells += 1
            if key not in py or key not in r or not same(py[key][column], r[key][column]):
                differ += 1
    return cells, differ


def run_r(script: str, *args: str, folder: Path) -> subprocess.CompletedProcess:
    env = os.environ | {"REPORTS_DIR": str(folder), "R_LIBS_USER": str(ROOT / "r" / "library")}
    return subprocess.run(
        [RSCRIPT, f"r/{script}", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    folder = tmp_path / "reports"
    folder.mkdir()
    for path in REPORTS.glob("*.csv"):
        if path.stat().st_size < 20_000_000:
            shutil.copy(path, folder / path.name)
    return folder


def test_the_committed_check_lists_every_table_and_every_difference() -> None:
    summary = {row["table"]: row for row in read(REPORTS / "r_check.csv")}
    assert set(summary) == set(TABLES)
    listed = read(REPORTS / "r_check_differences.csv")
    for name, row in summary.items():
        assert int(row["cells_compared"]) > 0
        assert float(row["tolerance"]) == TOLERANCE
        assert int(row["cells_differ"]) == sum(1 for d in listed if d["table"] == name)


def test_the_committed_check_equals_a_second_comparison_in_python() -> None:
    for row in read(REPORTS / "r_check.csv"):
        cells, differ = compare(REPORTS, row["table"])
        assert (int(row["cells_compared"]), int(row["cells_differ"])) == (cells, differ)


def test_no_cell_differs_or_every_difference_is_explained() -> None:
    differing = {row["table"] for row in read(REPORTS / "r_check_differences.csv")}
    explained = {
        name
        for name in differing
        if name in (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    }
    assert differing == explained, f"differences without an explanation in docs: {differing}"


@needs_r
def test_r_gives_the_committed_backtest_tables_again(copy: Path) -> None:
    for name in ("overall", "year", "sector", "size"):
        (copy / f"r_backtest_{name}.csv").unlink()
    done = run_r("backtest.R", folder=copy)
    assert done.returncode == 0, done.stderr
    for name in ("overall", "year", "sector", "size"):
        again = (copy / f"r_backtest_{name}.csv").read_bytes()
        assert again == (REPORTS / f"r_backtest_{name}.csv").read_bytes()
    checked = run_r("compare.R", "backtest_overall", "backtest_year", folder=copy)
    assert checked.returncode == 0, checked.stderr
    assert "cells that differ: 0" in checked.stdout


@needs_r
def test_a_changed_outcome_is_found_as_a_difference(copy: Path) -> None:
    path = copy / "backtest_forecasts.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    head = lines[0].split(",")
    at = head.index("actual")
    row = lines[1].split(",")
    row[at] = str(float(row[at]) * 1.5)
    lines[1] = ",".join(row)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert run_r("backtest.R", folder=copy).returncode == 0
    done = run_r("compare.R", "backtest_overall", "backtest_year", folder=copy)
    assert done.returncode == 0, done.stderr
    found = read(copy / "r_check_differences.csv")
    assert found, "the changed outcome was not noticed"
    assert {d["table"] for d in found} <= {"backtest_overall", "backtest_year"}
    summary = {r["table"]: r for r in read(copy / "r_check.csv")}
    assert sum(int(r["cells_differ"]) for r in summary.values()) == len(found)


@needs_r
@pytest.mark.parametrize(("factor", "differs"), [(1 + 1e-12, False), (1 + 1e-6, True)])
def test_the_tolerance_is_one_in_a_billion(copy: Path, factor: float, differs: bool) -> None:
    path = copy / "r_backtest_overall.csv"
    rows = read(path)
    rows[0]["mase"] = repr(float(rows[0]["mase"]) * factor)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    done = run_r("compare.R", "backtest_overall", folder=copy)
    assert done.returncode == 0, done.stderr
    assert (len(read(copy / "r_check_differences.csv")) == 1) is differs


@needs_r
def test_a_missing_row_counts_all_its_cells(copy: Path) -> None:
    path = copy / "r_leak.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    assert run_r("compare.R", "leak", folder=copy).returncode == 0
    (row,) = read(copy / "r_check.csv")
    assert int(row["cells_compared"]) == 4 * 9
    assert int(row["cells_differ"]) == 9


@needs_r
@pytest.mark.full_store
def test_r_gives_the_committed_leak_table_from_the_store(copy: Path) -> None:
    """Needs the full store on port 5433 and the R packages of r/setup.R."""
    for name in ("r_leak.csv", "r_leak_items.csv"):
        (copy / name).unlink()
    done = run_r("leak.R", folder=copy)
    assert done.returncode == 0, done.stderr
    for name in ("r_leak.csv", "r_leak_items.csv"):
        assert (copy / name).read_bytes() == (REPORTS / name).read_bytes()
    for name in ("leak", "leak_items"):
        cells, differ = compare(copy, name)
        assert cells > 0
        assert differ == 0
