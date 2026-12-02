"""Static site: every plotted value is a CSV cell, and the build is deterministic."""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

import pytest

from asfiled import dashboard
from asfiled.config import ROOT, UsageError

pytestmark = [pytest.mark.m4_1, pytest.mark.dashboard]

REPORTS = ROOT / "reports"
CLOCKS = ["period_end", "plus_45_90", "latest_value", "both"]
MODELS = ["last_year", "growth", "foster", "ridge", "trees"]


def table(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def specs(index: Path) -> dict[str, dict]:
    """The figures embedded in the page, by chart id."""
    text = index.read_text(encoding="utf-8")
    found = re.findall(r'<script type="application/json" id="spec-(\w+)"[^>]*>(.*?)</script>', text)
    assert found, "no figure in the page"
    return {name: json.loads(body) for name, body in found}


def values(trace: dict, key: str) -> list:
    return [v for v in trace[key] if v is not None]


def flat(z: list[list]) -> list:
    return [v for row in z for v in row if v is not None]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("site")
    dashboard.build(REPORTS, out)
    return out


@pytest.fixture(scope="module")
def figures(built: Path) -> dict[str, dict]:
    return specs(built / "index.html")


def test_two_builds_give_the_same_bytes(built: Path, tmp_path: Path) -> None:
    dashboard.build(REPORTS, tmp_path)
    for name in ("index.html", dashboard.BUNDLE):
        assert (built / name).read_bytes() == (tmp_path / name).read_bytes()


def test_the_committed_site_is_the_build_of_the_committed_tables(built: Path) -> None:
    site = ROOT / "site"
    assert (site / "index.html").read_bytes() == (built / "index.html").read_bytes(), (
        "run: uv run asfiled dashboard"
    )
    assert (site / dashboard.BUNDLE).read_bytes() == (built / dashboard.BUNDLE).read_bytes()


def test_the_page_needs_nothing_from_the_network(built: Path) -> None:
    text = (built / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"(?:src|href)=[\"']?https?:", text)
    assert '<script src="plotly.min.js"></script>' in text
    assert (built / "plotly.min.js").stat().st_size > 1_000_000


def test_leak_bars_are_the_cells_of_the_leak_table(figures: dict) -> None:
    rows = {row["clock"]: row for row in table(REPORTS, "leak.csv")}
    traces = figures["leak_components"]["data"]
    assert [t["name"] for t in traces] == ["early period", "late period", "other value"]
    for trace, name in zip(traces, ["early_period", "late_period", "other_value"], strict=True):
        assert trace["y"] == [int(rows[c][name]) for c in CLOCKS]
        assert trace["customdata"] == [int(rows[c]["cells"]) for c in CLOCKS]
    days = figures["leak_days"]["data"]
    assert days[0]["y"] == [float(rows[c]["median_days_early"]) for c in CLOCKS]
    assert days[1]["y"] == [float(rows[c]["p90_days_early"]) for c in CLOCKS]


def test_leak_heatmap_is_the_median_of_leak_items(figures: dict) -> None:
    rows = table(REPORTS, "leak_items.csv")
    (trace,) = figures["leak_items"]["data"]
    for group, line in zip(trace["y"], trace["z"], strict=True):
        expected = [
            float(r["median_days_early"])
            for c in CLOCKS
            for r in rows
            if r["items"].replace("_", " ") == group and r["clock"] == c
        ]
        assert line == expected
    assert len(trace["z"]) * len(CLOCKS) == len(rows)


def test_mase_bars_are_the_overall_table(figures: dict) -> None:
    rows = table(REPORTS, "backtest_overall.csv")
    traces = figures["backtest_mase"]["data"]
    assert len(traces) == 2
    for trace in traces:
        sample = trace["name"].replace(" ", "_")
        expected = {r["model"]: float(r["mase"]) for r in rows if r["sample"] == sample}
        assert trace["y"] == [expected[m] for m in MODELS]


def test_coverage_points_and_intervals_are_the_coverage_table(figures: dict) -> None:
    rows = table(REPORTS, "backtest_coverage.csv")
    interval, point, nominal = figures["backtest_coverage"]["data"]
    assert point["y"] == [float(r["coverage"]) for r in rows]
    assert nominal["y"] == [float(r["nominal"]) for r in rows]
    assert interval["y"][0::3] == [float(r["lo"]) for r in rows]
    assert interval["y"][1::3] == [float(r["hi"]) for r in rows]
    assert interval["y"][2::3] == [None] * len(rows)


def test_difference_points_and_intervals_are_the_difference_table(figures: dict) -> None:
    rows = table(REPORTS, "backtest_difference.csv")
    blocks, two_way, point = figures["backtest_difference"]["data"]
    assert point["y"] == [float(r["point"]) for r in rows]
    assert two_way["y"][0::3] == [float(r["lo"]) for r in rows]
    assert two_way["y"][1::3] == [float(r["hi"]) for r in rows]
    assert blocks["y"][0::3] == [float(r["lo_blocks_of_4"]) for r in rows]
    assert blocks["y"][1::3] == [float(r["hi_blocks_of_4"]) for r in rows]


def test_year_lines_are_the_year_table(figures: dict) -> None:
    rows = table(REPORTS, "backtest_year.csv")
    traces = figures["backtest_year"]["data"]
    assert len(traces) == len(MODELS)
    total = 0
    for trace, model in zip(traces, MODELS, strict=True):
        mine = {int(r["year"]): float(r["mase"]) for r in rows if r["model"] == model and r["mase"]}
        assert dict(zip(trace["x"], trace["y"], strict=True)) == mine
        total += len(trace["y"])
    assert total == sum(1 for r in rows if r["mase"])


def test_sector_heatmap_is_the_sector_table(figures: dict) -> None:
    rows = table(REPORTS, "backtest_sector.csv")
    (trace,) = figures["backtest_sector"]["data"]
    for model_label, line in zip(trace["y"], trace["z"], strict=True):
        model = next(k for k, v in dashboard.MODEL_LABELS.items() if v == model_label)
        for sector, value in zip(trace["x"], line, strict=True):
            cell = [
                r["mase"]
                for r in rows
                if r["model"] == model and r["sector"].replace("_", " ") == sector
            ]
            assert len(cell) == 1
            assert value == (float(cell[0]) if cell[0] else None)
    assert sorted(flat(trace["z"])) == sorted(float(r["mase"]) for r in rows if r["mase"])


def test_cohort_lines_are_the_cohort_counts(figures: dict) -> None:
    rows = table(REPORTS, "cohort_counts.csv")
    traces = figures["cohort_funnel"]["data"]
    assert sum(len(t["y"]) for t in traces) == len(rows)
    for trace, outcome in zip(
        traces, ["CO-1", "CO-3", "CO-4", "CO-5", "CO-6", "eligible"], strict=True
    ):
        mine = {r["cohort_date"]: int(r["companies"]) for r in rows if r["outcome"] == outcome}
        assert dict(zip(trace["x"], trace["y"], strict=True)) == mine


def test_every_numeric_value_of_the_figures_comes_from_a_source_cell(figures: dict) -> None:
    """A second check that does not depend on the layout of a chart."""
    cells: set[float] = set()
    for name in dashboard.SOURCES:
        for row in table(REPORTS, name):
            for cell in row.values():
                try:
                    cells.add(float(cell))
                except ValueError:
                    continue
    for chart, spec in figures.items():
        for trace in spec["data"]:
            numbers = []
            for key in ("customdata",) if "z" in trace else ("y", "customdata"):
                numbers += [v for v in trace.get(key, []) if v is not None]
            numbers += flat(trace["z"]) if "z" in trace else []
            if trace.get("name") == "nominal level":
                continue
            assert numbers, (chart, trace.get("name"))
            stray = [v for v in numbers if float(v) not in cells]
            assert not stray, (chart, trace.get("name"), stray[:3])


def test_a_changed_cell_changes_the_plot(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    shutil.copytree(REPORTS, reports)
    path = reports / "leak.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    head = lines[0].split(",")
    row = lines[1].split(",")
    row[head.index("early_period")] = "1"
    lines[1] = ",".join(row)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    dashboard.build(reports, tmp_path / "site")
    figs = specs(tmp_path / "site" / "index.html")
    assert figs["leak_components"]["data"][0]["y"][0] == 1


def test_a_missing_table_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match=r"leak\.csv is missing"):
        dashboard.build(tmp_path, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_a_rounded_value_is_caught(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The comparison of the MASE bars fails when the builder rounds, so it can fail."""
    monkeypatch.setattr(
        dashboard, "number", lambda cell: None if cell == "" else round(float(cell), 3)
    )
    dashboard.build(REPORTS, tmp_path)
    rows = table(REPORTS, "backtest_overall.csv")
    trace = specs(tmp_path / "index.html")["backtest_mase"]["data"][0]
    expected = [float(r["mase"]) for r in rows if r["sample"] == "all"]
    assert trace["y"] != [expected[i] for i in range(len(expected))]
