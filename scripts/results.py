"""Tables of README.md and docs/RESULTS.md, made from the files of reports/ alone.

    uv run python scripts/results.py           compare; exit code 1 if a document differs
    uv run python scripts/results.py --write   write the tables into both documents

A document holds pairs of lines `<!-- table NAME -->` and `<!-- end -->`; what stands between them
is replaced. A value whose report does not exist is printed as [X].
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
DOCUMENTS = (ROOT / "README.md", ROOT / "docs" / "RESULTS.md")
BLOCK = re.compile(r"(<!-- table (?P<name>\w+) -->\n).*?(<!-- end -->)", re.DOTALL)
NAMES = {
    "last_year": "same quarter last year",
    "growth": "same quarter times latest growth",
    "foster": "Foster AR(1) on seasonal differences",
    "ridge": "ridge (primary, chosen in advance)",
    "trees": "gradient-boosted trees",
}
CLOCKS = {
    "period_end": "period end",
    "plus_45_90": "period end + 45 or 90 days",
    "latest_value": "latest value",
    "both": "period end and latest value",
}


def rows(name: str) -> list[dict[str, str]]:
    path = REPORTS / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def pairs(name: str, key: str, value: str) -> dict[str, str]:
    return {row[key]: row[value] for row in rows(name)}


def whole(text: str | int | None) -> str:
    return "[X]" if text in (None, "") else f"{int(text):,}"


def number(text: str | None, digits: int = 2, sign: str = "") -> str:
    return "[X]" if text in (None, "") else f"{float(text):,.{digits}f}{sign}"


def percent(text: str | None, digits: int = 1) -> str:
    return "[X]" if text in (None, "") else f"{100 * float(text):.{digits}f}%"


def share(part: int, total: int, digits: int = 2) -> str:
    return f"{100 * part / total:.{digits}f}%" if total else "[X]"


def table(header: Sequence[str], lines: Iterable[Sequence[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(line) + " |" for line in lines]
    return "\n".join(out) + "\n"


def full_store() -> dict[tuple[str, str], int]:
    return {
        (row["test"], row["name"]): int(row["value"])
        for row in rows("full_store.csv")
        if row["value"].lstrip("-").isdigit()
    }


def fs_sum(name: str) -> str:
    store = full_store()
    parts = [store[test, name] for test in ("FS-T2", "FS-T6") if (test, name) in store]
    return whole(sum(parts)) if parts else "[X]"


def quarters_totals() -> dict[str, int]:
    total: dict[str, int] = defaultdict(int)
    for row in rows("quarters.csv"):
        for name, text in row.items():
            if name not in ("year", "item", "tie_percent", "commit") and text:
                total[name] += int(text)
    return total


def golden() -> list[str]:
    lines = rows("golden.csv")
    if not lines:
        return ["[X]", "[X]"]
    equal = [sum(row[name] == "true" for row in lines) for name in ("store_equal", "oracle_equal")]
    none = sum(row["transcribed"] == "expect_none" for row in lines)
    return [f"{equal[0]} of {len(lines)} ({none} of them: no value expected)", str(equal[1])]


def store_table() -> str:
    status = pairs("store.csv", "what", "value")
    fs = full_store()
    feed = pairs("feed2_summary.csv", "result", "values")
    identity = {row["class"]: row for row in rows("identity_summary.csv")}
    tz = rows("tz.csv")
    mutants = rows("mutants.csv")
    caught = sum(row["caught"] == "yes" for row in mutants)
    q = quarters_totals()
    fourth = q.get("fourth_quarters", 0)
    codes = [(c, q[f"fourth_refused_{c}"]) for c in ("basis_unknown", "missing_ytd")]
    printed = rows("quarters_q4.csv")
    same = sum(row["equal"] == "true" for row in printed)
    loaded = [whole(status.get(name)) for name in ("companies", "filings", "numbers")]
    lines = [
        ("Companies, filings, numbers in the store", ", ".join(loaded), "`asfiled db status`"),
        (
            "Random dates tested, answers read, later facts found",
            f"{whole(fs.get(('FS-T1', 'dates')))}, {whole(fs.get(('FS-T1', 'answers')))}, "
            f"{whole(fs.get(('FS-T1', 'later_facts')))}",
            "`pytest -m full_store -k fs_t1`",
        ),
        (
            "SQL compared with the Python oracle: `as_of` answers, quarters, trailing sums; "
            "mismatches",
            f"{fs_sum('answers')}, {fs_sum('quarters')}, {fs_sum('ttm')}; {fs_sum('mismatches')}",
            '`pytest -m full_store -k "fs_t2 or fs_t6"`',
        ),
        (
            "Fourth quarters recomputed as year minus nine months, misses",
            f"{whole(fs.get(('FS-T3', 'fourth_quarters')))}, {whole(fs.get(('FS-T3', 'misses')))}",
            "`pytest -m full_store -k fs_t3`",
        ),
        (
            "Golden answers from the filing documents, equal at the first run (store; oracle)",
            "; ".join(golden()),
            "`pytest -m golden`, `scripts/golden_report.py`",
        ),
        (
            "Values compared with a second SEC feed, exact matches",
            f"{whole(sum(map(int, feed.values())))}, {whole(feed.get('equal'))}"
            if feed
            else "[X], [X]",
            "`asfiled check feed2`",
        ),
        (
            "Balance sheets that tie exactly",
            f"{number(identity['equal']['percent'])}% of {whole(identity['pairs']['pairs'])}"
            if identity
            else "[X]",
            "`asfiled check identity`",
        ),
        (
            "Three quarters add up to the nine months (four income items)",
            f"{share(q['three_quarters_tie'], q['three_quarters_checked'])} "
            f"of {whole(q['three_quarters_checked'])}"
            if q
            else "[X]",
            "`asfiled check quarters`",
        ),
        (
            "Derived fourth quarters refused, by code",
            "; ".join(f"`{code}` {share(n, fourth)}" for code, n in codes) if q else "[X]",
            "`asfiled check quarters`",
        ),
        (
            "Derived fourth quarters against a printed one (2012 to 2020)",
            f"{whole(same)} of {whole(len(printed))} equal" if printed else "[X]",
            "`asfiled check quarters`",
        ),
        (
            "Filings checked for time zone, agreed",
            f"{len(tz)}, {sum(row['equal'] == 'true' for row in tz)}" if tz else "[X]",
            "`asfiled check tz`",
        ),
        (
            "Planted mistakes tried, caught",
            f"{len(mutants)}, {caught}" if mutants else "[X]",
            "`scripts/mutation.py`",
        ),
    ]
    return table(("Result", "Value", "Command"), lines)


def leak_table() -> str:
    lines = [
        (
            CLOCKS[row["clock"]],
            share(int(row["differ"]), int(row["cells"]), 1),
            share(int(row["early_period"]), int(row["cells"]), 1),
            share(int(row["late_period"]), int(row["cells"]), 1),
            share(int(row["other_value"]), int(row["cells"]), 1),
            share(int(row["early_facts"]), int(row["facts"]), 1),
            number(row["median_days_early"], 0),
        )
        for row in rows("leak.csv")
    ]
    header = ("Shortcut", "Answers that differ", "Period too early", "Period too late")
    header += ("Same period, other value", "Facts dated early", "Median days early")
    return table(header, lines)


def leak_full_table() -> str:
    lines = []
    for row in rows("leak.csv"):
        counts = [int(row[k]) for k in ("differ", "early_period", "late_period", "other_value")]
        cells = int(row["cells"])
        lines.append(
            (
                row["clock"],
                whole(cells),
                *(share(n, cells) for n in counts),
                whole(row["facts"]),
                share(int(row["early_facts"]), int(row["facts"])),
                number(row["median_days_early"], 0),
                number(row["p90_days_early"], 0),
            )
        )
    header = ("Clock", "Cells", "Differ", "Period too early", "Period too late")
    header += ("Same period, other value", "Facts", "Early facts", "Median days early")
    return table((*header, "90th percentile"), lines)


def leak_items_table() -> str:
    lines = [
        (
            row["items"],
            row["clock"],
            whole(row["facts"]),
            share(int(row["early_facts"]), int(row["facts"])),
            number(row["median_days_early"], 0),
            number(row["p90_days_early"], 0),
        )
        for row in rows("leak_items.csv")
    ]
    header = ("Items", "Clock", "Facts", "Early facts", "Median days early", "90th percentile")
    return table(header, lines)


def known_at_table() -> str:
    texts = {
        "accepted_at_or_after_17_30": "Filings accepted at or after 17:30",
        "known_after_filing_date": "Filings whose known_date is later than SEC's filing date",
        "filing_date_decides": "Filings where SEC's filing date decides (KA-3)",
    }
    lines = [
        (texts[row["what"]], f"{whole(row['filings'])} of {whole(row['of'])}", row["percent"] + "%")
        for row in rows("known_at.csv")
    ]
    return table(("What", "Filings", "Share"), lines)


def run_facts() -> dict[str, str]:
    path = REPORTS / "backtest_run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def overall(sample: str) -> dict[str, dict[str, str]]:
    return {row["model"]: row for row in rows("backtest_overall.csv") if row["sample"] == sample}


def backtest_table() -> str:
    lines = []
    for model, row in overall("all").items():
        win = percent(row["win_rate"]) if row["win_rate"] else ""
        lines.append(
            (
                NAMES[model],
                number(row["mase"], 3),
                number(row["median_relative_error"], 1) + "%",
                win,
                percent(row["coverage"]),
            )
        )
    count = whole(next(iter(overall("all").values()), {}).get("rows"))
    title = f"Back-test 2018 to 2026, {count} company-quarters"
    header = (title, "MASE", "Relative error (median)", "Wins against last year")
    return table((*header, "80% interval coverage"), lines)


def interval(low: str, high: str, digits: int = 3) -> str:
    return f"{number(low, digits)} to {number(high, digits)}"


def difference_table() -> str:
    lines = [
        (
            row["model"],
            number(row["point"], 3),
            interval(row["lo"], row["hi"]),
            interval(row["lo_blocks_of_4"], row["hi_blocks_of_4"]),
        )
        for row in rows("backtest_difference.csv")
    ]
    header = ("Scaled error of last_year minus that of the model (above 0: model better)", "Point")
    return table((*header, "95% interval, two-way", "95% interval, blocks of 4"), lines)


def overall_table() -> str:
    lines = []
    for sample in ("all", "without_2020"):
        for model, row in overall(sample).items():
            lines.append(
                (
                    sample,
                    model,
                    whole(row["rows"]),
                    whole(row["companies"]),
                    number(row["mase"], 3),
                    number(row["median_scaled_error"], 3),
                    number(row["median_relative_error"], 2),
                    percent(row["win_rate"]) if row["win_rate"] else "",
                    percent(row["coverage"]),
                    number(row["mean_width"], 2),
                    whole(row["fallback_rows"]),
                    percent(row["worst_percent_share"]),
                )
            )
    header = ("Sample", "Model", "Rows", "Companies", "MASE", "Median scaled error")
    header += ("Median relative error %", "Win rate", "Coverage", "Mean scaled width", "Fallbacks")
    return table((*header, "Share of the worst 1% of rows"), lines)


def coverage_table() -> str:
    lines = [
        (
            row["model"],
            whole(row["rows"]),
            percent(row["coverage"]),
            f"{percent(row['lo'])} to {percent(row['hi'])}",
            number(row["mean_width"], 2),
        )
        for row in rows("backtest_coverage.csv")
    ]
    header = ("Model", "Rows", "Coverage (nominal 80%)", "95% interval", "Mean scaled width")
    return table(header, lines)


def group_table(name: str, column: str) -> Callable[[], str]:
    def make() -> str:
        groups: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
        for row in rows(name):
            groups[row[column]][row["model"]] = row
        lines = []
        for value, models in groups.items():
            some = models["last_year"]
            cells = [number(models[m]["mase"], 3) for m in NAMES]
            inside = [percent(models[m]["coverage"]) for m in ("last_year", "ridge")]
            lines.append((value, whole(some["rows"]), whole(some["companies"]), *cells, *inside))
        header = (column, "Rows", "Companies", *(f"MASE {model}" for model in NAMES))
        return table((*header, "Coverage last_year", "Coverage ridge"), lines)

    return make


def samples_table() -> str:
    lines = [
        tuple(row[name] if name == "model" else whole(row[name]) for name in row)
        for row in rows("backtest_samples.csv")
    ]
    header = ("Model", "Panel rows", "No forecast", "No outcome", "Scorable", "Common sample")
    return table(header, lines)


def no_outcome_table() -> str:
    total: dict[str, int] = defaultdict(int)
    for row in rows("backtest_no_outcome.csv"):
        total[row["reason"]] += int(row["rows"])
    lines = [(reason, whole(count)) for reason, count in sorted(total.items())]
    return table(("Reason for no outcome", "Rows"), lines)


def cohort_table() -> str:
    by_date: dict[str, dict[str, str]] = defaultdict(dict)
    for row in rows("cohort_counts.csv"):
        by_date[row["cohort_date"]][row["outcome"]] = row["companies"]
    names = ("eligible", "CO-1", "CO-3", "CO-4", "CO-5", "CO-6")
    lines = [
        (day, *(whole(counts.get(name)) for name in names))
        for day, counts in sorted(by_date.items())
    ]
    return table(("Cohort date", "Eligible", *(f"Fails {n} first" for n in names[1:])), lines)


def run_table() -> str:
    facts = run_facts()
    if not facts:
        return "No back-test has run.\n"
    lines = [
        ("Command", f"`{facts['command']}`"),
        ("Commit", facts["commit"]),
        ("Data through", facts["data_through"]),
        ("Finished (UTC), seconds", f"{facts['finished']}, {facts['seconds']}"),
        ("Panel", facts["panel"]["panel_grid.csv"]),
        ("Forecasts file", facts["files"]["backtest_forecasts.csv"]),
    ]
    return table(("What", "Value"), lines)


def r_check_table() -> str:
    lines = [
        (
            f"`{row['table']}.csv`",
            f"{row['rows_python']}, {row['rows_r']}",
            row["cells_compared"],
            row["cells_differ"],
            f"{float(row['max_relative_difference']):.2g}",
        )
        for row in sorted(rows("r_check.csv"), key=lambda r: r["table"].startswith("backtest"))
    ]
    header = ("Table", "Rows (Python, R)", "Cells compared", "Cells that differ")
    return table((*header, "Largest relative difference"), lines)


def exploratory() -> dict[str, Any]:
    """The network added after pre-registration (docs/EXPLORATORY.md); not one of the five."""
    path = REPORTS / "exploratory_torch_summary.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def exploratory_run_table() -> str:
    summary = exploratory()
    if not summary:
        return "The exploratory network has not run.\n"
    facts = summary["run"]
    system = {key: value for key, value in facts["platform"].items() if key != "torch"}
    lines = [
        ("Command", f"`{facts['command']}`"),
        ("Commit", facts["commit"]),
        ("Data through", facts["data_through"]),
        ("Finished (UTC), seconds", f"{facts['finished']}, {facts['seconds']}"),
        ("Panel", facts["panel"]["panel_grid.csv"]),
        ("Pre-registered forecasts read", facts["files"]["backtest_forecasts.csv"]),
        ("Forecasts of the network", facts["files"]["exploratory_torch_backtest.csv"]),
        ("Platform (`run.platform`)", ", ".join(f"{k} {v}" for k, v in system.items())),
        ("torch", facts["platform"]["torch"]),
    ]
    return table(("What", "Value"), lines)


def exploratory_overall_table() -> str:
    lines = [
        (
            row["sample"],
            row["model"],
            whole(row["rows"]),
            whole(row["companies"]),
            number(row["mase"], 3),
            number(row["median_scaled_error"], 3),
            number(row["median_relative_error"], 2),
            "" if row["win_rate"] is None else percent(row["win_rate"]),
            percent(row["coverage"]),
            number(row["mean_width"], 2),
            whole(row["fallback_rows"]),
        )
        for row in exploratory().get("tables", {}).get("overall", [])
    ]
    header = ("Sample", "Model", "Rows", "Companies", "MASE", "Median scaled error")
    header += ("Median relative error %", "Win rate", "Coverage", "Mean scaled width", "Fallbacks")
    return table(header, lines)


def exploratory_comparison_table() -> str:
    lines = [
        (
            row["against"],
            number(row["point"], 3),
            interval(row["lo"], row["hi"]),
            interval(row["lo_blocks_of_4"], row["hi_blocks_of_4"]),
        )
        for row in exploratory().get("tables", {}).get("comparisons", [])
    ]
    header = ("Scaled error of the model minus that of mlp (above 0: mlp better)", "Point")
    return table((*header, "95% interval, two-way", "95% interval, blocks of 4"), lines)


def exploratory_coverage_table() -> str:
    row = exploratory().get("tables", {}).get("coverage", {})
    lines = []
    if row.get("rows"):
        lines.append(
            (
                row["model"],
                whole(row["rows"]),
                percent(row["coverage"]),
                f"{percent(row['lo'])} to {percent(row['hi'])}",
                number(row["mean_width"], 2),
            )
        )
    header = ("Model", "Rows", "Coverage (nominal 80%)", "95% interval", "Mean scaled width")
    return table(header, lines)


def exploratory_line() -> str:
    """One line for README, worded as docs/EXPLORATORY.md section 3 says."""
    summary = exploratory()
    if not summary:
        return "The network of [docs/EXPLORATORY.md](docs/EXPLORATORY.md) has not run.\n"
    tables = summary["tables"]
    mase = {row["model"]: row["mase"] for row in tables["overall"] if row["sample"] == "all"}
    (ridge,) = [row for row in tables["comparisons"] if row["against"] == "ridge"]
    behind = [name for name in ("ridge", "last_year") if mase["mlp"] > mase[name]]
    result = f"is behind {' and '.join(behind)}, with" if behind else "has"
    zero = "; it is not separated from zero" if ridge["lo"] <= 0 <= ridge["hi"] else ""
    return (
        "Added after pre-registration, exploratory, and not part of the headline or of either "
        f"lock: a small feed-forward network (PyTorch) {result} MASE {number(mase['mlp'], 3)} on "
        f"the same {whole(tables['sample']['rows'])} company-quarters, against "
        f"{number(mase['ridge'], 3)} for ridge and {number(mase['last_year'], 3)} for last_year. "
        "The difference, the scaled error of ridge minus that of the network, is "
        f"{number(ridge['point'], 3)} (95% interval {interval(ridge['lo'], ridge['hi'])}){zero}. "
        f"`{summary['run']['command']}`; rules: [docs/EXPLORATORY.md](docs/EXPLORATORY.md); "
        "tables: [docs/RESULTS.md](docs/RESULTS.md) section 5.\n"
    )


TABLES: dict[str, Callable[[], str]] = {
    "r_check": r_check_table,
    "store": store_table,
    "leak": leak_table,
    "leak_full": leak_full_table,
    "leak_items": leak_items_table,
    "known_at": known_at_table,
    "backtest": backtest_table,
    "difference": difference_table,
    "overall": overall_table,
    "coverage": coverage_table,
    "sector": group_table("backtest_sector.csv", "sector"),
    "size": group_table("backtest_size.csv", "size_group"),
    "year": group_table("backtest_year.csv", "year"),
    "samples": samples_table,
    "no_outcome": no_outcome_table,
    "cohorts": cohort_table,
    "run": run_table,
    "exploratory_run": exploratory_run_table,
    "exploratory_overall": exploratory_overall_table,
    "exploratory_comparison": exploratory_comparison_table,
    "exploratory_coverage": exploratory_coverage_table,
    "exploratory_line": exploratory_line,
}


def fill(text: str) -> str:
    """The text with every table made again."""

    def replace(match: re.Match[str]) -> str:
        return match.group(1) + TABLES[match["name"]]() + match.group(3)

    return BLOCK.sub(replace, text)


def main(argv: Sequence[str]) -> int:
    different = []
    for path in DOCUMENTS:
        old = path.read_text(encoding="utf-8")
        new = fill(old)
        if old != new:
            different.append(path.name)
            if "--write" in argv:
                path.write_text(new, encoding="utf-8")
    print("different: " + (", ".join(different) or "none"))
    return 1 if different and "--write" not in argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
