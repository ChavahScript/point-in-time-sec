"""WF-8: a back-test with a later end of the data gives the same forecasts, only more outcomes.

    uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10

Compares backtest_burn_in.csv and backtest_forecasts.csv of two folders, the earlier one first.
Exit code 1 if a forecast, an interval or a setting differs, or if an outcome changed.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

KEY = ("origin", "cik", "model")
OUTCOME = ("actual", "label_known", "no_outcome")
FILES = ("backtest_burn_in.csv", "backtest_forecasts.csv")


def read(path: Path) -> dict[tuple[str, ...], dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return {tuple(row[name] for name in KEY): row for row in csv.DictReader(file)}


def compare(
    earlier: dict[tuple[str, ...], dict[str, str]], later: dict[tuple[str, ...], dict[str, str]]
) -> tuple[int, int, list[str]]:
    """(lines in both, new outcomes, problems).

    A line of the later run at an origin of the earlier run that the earlier run does not have is a
    forecast that changed, too: the panel of that origin gained a row.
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
            f"{key}: {name} {a[name]} and {b[name]}" for name in names if a[name] != b[name]
        ]
        if a["actual"] == "" and b["actual"] != "":
            new += 1
            if b["label_known"] <= a["data_through"]:
                problems.append(f"{key}: an outcome of {b['label_known']} was missing before")
        elif (a["actual"], a["label_known"]) != (b["actual"], b["label_known"]):
            problems.append(f"{key}: outcome {a['actual']} and {b['actual']}")
    return len(common), new, problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    folders = [Path(text) for text in argv]
    bad = 0
    for name in FILES:
        both, new, problems = compare(*(read(folder / name) for folder in folders))
        print(f"{name}: {both:,} lines in both, {new:,} new outcomes, {len(problems)} problems")
        for text in problems[:20]:
            print(f"  {text}")
        bad += len(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
