"""WF-8: a back-test with a later end of the data gives the same forecasts, only more outcomes.

    uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10

Compares backtest_burn_in.csv and backtest_forecasts.csv of two folders, the earlier one first.
Exit code 1 if a forecast, an interval or a setting differs, or if an outcome changed.

Every field is compared as written, with one exception (SPEC WF-8, section 32 no. 33): if the
platforms that the two runs recorded in backtest_run.json differ in system, machine or numpy,
forecast, lo80, hi80 and width of a ridge line may differ by up to 1e-9 of the larger magnitude.
Both runs on one platform, or a folder that records none, are compared exactly.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

KEY = ("origin", "cik", "model")
OUTCOME = ("actual", "label_known", "no_outcome")
FILES = ("backtest_burn_in.csv", "backtest_forecasts.csv")
RUN = "backtest_run.json"
PLATFORM = ("system", "machine", "numpy")
LOOSE_MODEL = "ridge"
LOOSE_FIELDS = ("forecast", "lo80", "hi80", "width")
REL_TOL = 1e-9


def read(path: Path) -> dict[tuple[str, ...], dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return {tuple(row[name] for name in KEY): row for row in csv.DictReader(file)}


def platform(folder: Path) -> dict[str, str] | None:
    """System, machine and numpy of the platform that the run in the folder recorded in
    backtest_run.json; None if the file, its platform or one of the three is missing."""
    path = folder / RUN
    if not path.exists():
        return None
    recorded = json.loads(path.read_text(encoding="utf-8")).get("platform")
    if not isinstance(recorded, dict):
        return None
    found = {name: recorded.get(name) for name in PLATFORM}
    if not all(isinstance(value, str) and value for value in found.values()):
        return None
    return found


def other_platforms(earlier: dict[str, str] | None, later: dict[str, str] | None) -> bool:
    """True only if both runs recorded a platform and the two differ (WF-8)."""
    return earlier is not None and later is not None and earlier != later


def relative(a: str, b: str) -> float | None:
    """|a - b| over the larger magnitude, or None if one is not a finite number."""
    try:
        x, y = float(a), float(b)
    except ValueError:
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return 0.0 if x == y else abs(x - y) / max(abs(x), abs(y))


def same(model: str, name: str, a: str, b: str, loose: bool) -> bool:
    """Equal as written; with loose, a ridge forecast, lo80, hi80 or width may differ by up to
    REL_TOL of the larger magnitude."""
    if a == b:
        return True
    if not (loose and model == LOOSE_MODEL and name in LOOSE_FIELDS):
        return False
    difference = relative(a, b)
    return difference is not None and difference <= REL_TOL


def compare(
    earlier: dict[tuple[str, ...], dict[str, str]],
    later: dict[tuple[str, ...], dict[str, str]],
    loose: bool = False,
) -> tuple[int, int, list[str]]:
    """(lines in both, new outcomes, problems).

    A line of the later run at an origin of the earlier run that the earlier run does not have is a
    forecast that changed, too: the panel of that origin gained a row. With loose (the runs
    recorded other platforms) a ridge forecast, lo80, hi80 or width may differ by up to REL_TOL.
    """
    common = sorted(earlier.keys() & later.keys())
    problems = [f"{key}: only in the earlier run" for key in sorted(earlier.keys() - later.keys())]
    origins = {key[0] for key in earlier}
    problems += [
        f"{key}: only in the later run"
        for key in sorted(later.keys() - earlier.keys())
        if key[0] in origins
    ]
    new = 0
    for key in common:
        a, b = earlier[key], later[key]
        names = [name for name in a if name not in OUTCOME and name != "data_through"]
        problems += [
            f"{key}: {name} {a[name]} and {b[name]}"
            for name in names
            if not same(key[2], name, a[name], b[name], loose)
        ]
        if a["actual"] == "" and b["actual"] != "":
            new += 1
            if b["label_known"] <= a["data_through"]:
                problems.append(f"{key}: an outcome of {b['label_known']} was missing before")
        elif (a["actual"], a["label_known"]) != (b["actual"], b["label_known"]):
            problems.append(f"{key}: outcome {a['actual']} and {b['actual']}")
    return len(common), new, problems


def tolerated(
    earlier: dict[tuple[str, ...], dict[str, str]], later: dict[tuple[str, ...], dict[str, str]]
) -> list[float]:
    """Relative differences of the ridge values that differ as written but within REL_TOL."""
    found: list[float] = []
    for key in sorted(earlier.keys() & later.keys()):
        if key[2] != LOOSE_MODEL:
            continue
        for name in (name for name in LOOSE_FIELDS if name in earlier[key]):
            a, b = earlier[key][name], later[key][name]
            if a != b and same(key[2], name, a, b, loose=True):
                found.append(relative(a, b))
    return found


def describe(recorded: dict[str, str] | None) -> str:
    return "none recorded" if recorded is None else ", ".join(recorded[n] for n in PLATFORM)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    folders = [Path(text) for text in argv]
    platforms = [platform(folder) for folder in folders]
    loose = other_platforms(*platforms)
    print(f"platforms: {describe(platforms[0])}; {describe(platforms[1])}")
    if loose:
        print(f"other platforms: ridge {', '.join(LOOSE_FIELDS)} to {REL_TOL:g} relative (WF-8)")
    else:
        print("same platform, or one not recorded: every field exact (WF-8)")
    bad = 0
    for name in FILES:
        tables = [read(folder / name) for folder in folders]
        both, new, problems = compare(*tables, loose=loose)
        print(f"{name}: {both:,} lines in both, {new:,} new outcomes, {len(problems)} problems")
        if loose:
            within = tolerated(*tables)
            largest = f", largest {max(within):.3g}" if within else ""
            print(
                f"  ridge values that differ within {REL_TOL:g} relative: {len(within):,}{largest}"
            )
        for text in problems[:20]:
            print(f"  {text}")
        bad += len(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
