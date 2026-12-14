"""scripts/compare_backtests.py (WF-8, WF-T7)."""

from __future__ import annotations

import csv
import importlib.util
import json
import math
from pathlib import Path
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


# WF-T7: the exception of SPEC WF-8 and section 32 no. 33. Platforms as the two runs of 2026-12-01
# and 2026-12-10 recorded them in backtest_run.json.
MAC_26 = {"system": "macOS-26.2-arm64-arm-64bit-Mach-O", "machine": "arm64", "numpy": "2.5.5"}
MAC_27 = MAC_26 | {"system": "macOS-27.2.1-arm64-arm-64bit-Mach-O"}
RIDGE_VALUES = ("forecast", "lo80", "hi80", "width")
OTHER_MODELS = ("last_year", "growth", "foster", "trees")


def full(model: str = "ridge", **changes: str) -> dict[tuple[str, ...], dict[str, str]]:
    """One line with every column of backtest_forecasts.csv (PREREG 9), invented values."""
    row = {
        "data_through": "2026-12-01",
        "origin": "2018-01-10",
        "cik": "3116",
        "model": model,
        "target_end": "2017-12-31",
        "sector": "health",
        "size_group": "mid",
        "forecast": "227626569.11711758",
        "lo80": "166593181.30742437",
        "hi80": "301715902.79652995",
        "width": "2.182141809134758",
        "setting": "alpha=0.1",
        "n_train": "3507",
        "fallbacks": "",
        "n_residuals": "2143",
        "scale": "61922062.5",
        "last_year": "283667000.0",
        "actual": "186057000.0",
        "label_known": "2018-02-28",
        "no_outcome": "",
    } | changes
    return {(row["origin"], row["cik"], model): row}


def moved(model: str, name: str, factor: float) -> dict[tuple[str, ...], dict[str, str]]:
    """The line of `full(model)` in a later run, with one value times `factor`."""
    (row,) = full(model).values()
    return full(model, data_through="2026-12-10", **{name: repr(float(row[name]) * factor)})


def one_unit_up(model: str, name: str) -> dict[tuple[str, ...], dict[str, str]]:
    """The line of `full(model)` in a later run, with one value one unit in the last place up."""
    (row,) = full(model).values()
    value = repr(math.nextafter(float(row[name]), math.inf))
    return full(model, data_through="2026-12-10", **{name: value})


@pytest.mark.parametrize("name", RIDGE_VALUES)
def test_wf_t7_other_platforms_a_ridge_value_may_differ_by_1e_10(script, name: str) -> None:
    later = moved("ridge", name, 1 + 1e-10)
    assert later != full("ridge")
    assert script.compare(full("ridge"), later, loose=True) == (1, 0, [])
    assert len(script.tolerated(full("ridge"), later)) == 1


@pytest.mark.parametrize("name", RIDGE_VALUES)
def test_wf_t7_other_platforms_a_ridge_value_off_by_1e_6_is_a_problem(script, name: str) -> None:
    problems = script.compare(full("ridge"), moved("ridge", name, 1 + 1e-6), loose=True)[2]
    assert len(problems) == 1
    assert problems[0].startswith(f"('2018-01-10', '3116', 'ridge'): {name} ")


@pytest.mark.parametrize("name", RIDGE_VALUES)
@pytest.mark.parametrize("model", OTHER_MODELS)
def test_wf_t7_other_platforms_any_change_of_another_model_is_a_problem(
    script, model: str, name: str
) -> None:
    for later in (one_unit_up(model, name), moved(model, name, 1 + 1e-12)):
        problems = script.compare(full(model), later, loose=True)[2]
        assert len(problems) == 1
        assert problems[0].startswith(f"('2018-01-10', '3116', '{model}'): {name} ")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("setting", "alpha=1"),
        ("n_train", "3508"),
        ("n_residuals", "2144"),
        ("fallbacks", "default_setting"),
        ("scale", repr(math.nextafter(61922062.5, math.inf))),
        ("last_year", repr(math.nextafter(283667000.0, math.inf))),
        ("target_end", "2018-03-31"),
        ("sector", "technology"),
        ("lo80", ""),
    ],
)
def test_wf_t7_other_platforms_every_other_field_of_a_ridge_line_is_exact(
    script, name: str, value: str
) -> None:
    later = full("ridge", data_through="2026-12-10", **{name: value})
    assert len(script.compare(full("ridge"), later, loose=True)[2]) == 1


@pytest.mark.parametrize("name", RIDGE_VALUES)
def test_wf_t7_same_platform_a_ridge_value_off_by_1e_12_is_a_problem(script, name: str) -> None:
    later = moved("ridge", name, 1 + 1e-12)
    assert len(script.compare(full("ridge"), later)[2]) == 1
    assert len(script.compare(full("ridge"), later, loose=False)[2]) == 1


def test_wf_t7_the_first_failing_line_of_2026_12_13(script) -> None:
    """The burn-in line that failed WF-8 on 2026-12-13 (LOG): exact, a problem; on other
    platforms, within 1e-9."""
    key = ("2016-01-10", "1014111", "ridge")
    (row,) = line(origin=key[0], cik=key[1]).values()
    earlier = {key: row | {"forecast": "151905944.00604305"}}
    later = {key: row | {"forecast": "151905944.00604302", "data_through": "2026-12-10"}}
    assert script.compare(earlier, later) == (
        1,
        0,
        ["('2016-01-10', '1014111', 'ridge'): forecast 151905944.00604305 and 151905944.00604302"],
    )
    assert script.compare(earlier, later, loose=True) == (1, 0, [])


def run_folder(
    folder: Path, rows: dict[tuple[str, ...], dict[str, str]], platform: dict[str, str] | None
) -> Path:
    """A back-test folder with both files of `rows` and, unless None, a backtest_run.json that
    records the platform as `asfiled backtest` does (with fields that do not count)."""
    folder.mkdir()
    header = list(next(iter(rows.values())))
    for name in ("backtest_burn_in.csv", "backtest_forecasts.csv"):
        with (folder / name).open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows.values())
    if platform is not None:
        recorded = platform | {"python": "3.13.18", "scipy": "1.18.1", "OMP_NUM_THREADS": "1"}
        (folder / "backtest_run.json").write_text(json.dumps({"platform": recorded}))
    return folder


def run_main(
    script,
    tmp_path: Path,
    later: dict[tuple[str, ...], dict[str, str]],
    first: dict[str, str] | None,
    second: dict[str, str] | None,
) -> int:
    """main() on a folder with `full("ridge")` and one with `later`, recording two platforms."""
    earlier = run_folder(tmp_path / "earlier", full("ridge"), first)
    return script.main([str(earlier), str(run_folder(tmp_path / "later", later, second))])


@pytest.mark.parametrize(
    "second",
    [MAC_27, MAC_26 | {"machine": "x86_64"}, MAC_26 | {"numpy": "2.5.6"}],
)
def test_wf_t7_main_reads_other_platforms_from_backtest_run_json(
    script, tmp_path: Path, capsys, second: dict[str, str]
) -> None:
    later = moved("ridge", "forecast", 1 + 1e-10)
    assert run_main(script, tmp_path, later, MAC_26, second) == 0
    out = capsys.readouterr().out
    assert "other platforms: ridge forecast, lo80, hi80, width to 1e-09 relative" in out
    assert "ridge values that differ within 1e-09 relative: 1" in out


@pytest.mark.parametrize("factor", [1 + 1e-6, 1 + 2e-9])
def test_wf_t7_main_other_platforms_beyond_1e_9_fails(
    script, tmp_path: Path, factor: float
) -> None:
    later = moved("ridge", "forecast", factor)
    assert run_main(script, tmp_path, later, MAC_26, MAC_27) == 1


def test_wf_t7_main_other_platforms_another_model_fails(script, tmp_path: Path) -> None:
    earlier = run_folder(tmp_path / "earlier", full("ridge") | full("trees"), MAC_26)
    later = moved("ridge", "forecast", 1 + 1e-10) | one_unit_up("trees", "forecast")
    later_folder = run_folder(tmp_path / "later", later, MAC_27)
    assert script.main([str(earlier), str(later_folder)]) == 1


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (MAC_26, MAC_26),
        (MAC_26, None),
        (None, MAC_27),
        (None, None),
        (MAC_26, {"system": MAC_27["system"], "machine": "arm64"}),
    ],
)
def test_wf_t7_main_same_or_unrecorded_platform_is_exact(
    script, tmp_path: Path, capsys, first: dict | None, second: dict | None
) -> None:
    """One platform, a folder without backtest_run.json, or a record without system, machine or
    numpy: every field exact, so a ridge forecast off by 1e-12 relative fails."""
    later = moved("ridge", "forecast", 1 + 1e-12)
    assert run_main(script, tmp_path, later, first, second) == 1
    assert "every field exact" in capsys.readouterr().out


def test_wf_t7_main_python_or_scipy_alone_is_the_same_platform(script, tmp_path: Path) -> None:
    """Only system, machine and numpy tell platforms apart (SPEC WF-8)."""
    earlier = run_folder(tmp_path / "earlier", full("ridge"), MAC_26)
    later = run_folder(tmp_path / "later", moved("ridge", "forecast", 1 + 1e-12), MAC_26)
    run = json.loads((later / "backtest_run.json").read_text())
    run["platform"] |= {"python": "3.13.19", "scipy": "1.18.2"}
    (later / "backtest_run.json").write_text(json.dumps(run))
    assert script.main([str(earlier), str(later)]) == 1


def test_wf_t7_platform_is_none_without_a_full_record(script, tmp_path: Path) -> None:
    assert script.platform(tmp_path) is None
    (tmp_path / "backtest_run.json").write_text(json.dumps({"platform": {"system": "x"}}))
    assert script.platform(tmp_path) is None
    (tmp_path / "backtest_run.json").write_text(json.dumps({"commit": "abc"}))
    assert script.platform(tmp_path) is None
    (tmp_path / "backtest_run.json").write_text(json.dumps({"platform": MAC_27 | {"x": "1"}}))
    assert script.platform(tmp_path) == MAC_27
