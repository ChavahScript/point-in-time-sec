"""Golden rows next to the answers of the store and of the oracle (TESTING 7), in one table.

    uv run python scripts/golden_report.py            print
    uv run python scripts/golden_report.py --write    also write reports/golden.csv

The store is the main database, read-only. The oracle reads tests/fixtures/golden_rows. The result
of the first comparison stays in reports/golden_first_run.txt and is never written again.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ITEMS = ("revenue", "net_income", "total_assets")
HEADER = ("case_id", "cik", "item", "quarter_end", "as_of", "transcribed", "store", "oracle")
HEADER += ("store_equal", "oracle_equal", "doubtful", "commit")
DOUBTFUL = {
    ("g06", "net_income"): "revised amount; the first filing prints 1132",
    ("g06", "total_assets"): "the revised balance sheet is not printed",
    ("g07", "revenue"): "from an unaudited quarterly table; earlier filings print 946.8",
    ("g08", "total_assets"): "printed only before the load window, so no value is expected",
}
"""Cases that were named as doubtful before the first comparison."""


def closed_days() -> frozenset[dt.date]:
    from asfiled.report_basic import read_csv

    rows = read_csv(ROOT / "reference" / "edgar_closed_days.csv")
    return frozenset(dt.date.fromisoformat(row["day"]) for row in rows)


def table() -> list[tuple]:
    from asfiled import db
    from asfiled.config import load_config
    from asfiled.core import oracle
    from asfiled.report_basic import git_commit, read_csv

    items = read_csv(ROOT / "reference" / "items.csv")
    tags = {row["tag"]: (row["item"], int(row["rank"])) for row in items}
    folder = ROOT / "tests" / "fixtures" / "golden_rows"
    reference = oracle.Oracle(*oracle.read_fsds(folder, tags), tags, closed_days())
    commit = git_commit()
    rows = []
    with db.connect(load_config().dsn) as conn:
        conn.execute("set default_transaction_read_only = on")
        conn.commit()
        for case in read_csv(ROOT / "tests" / "golden" / "golden_20.csv"):
            cik, as_of = int(case["cik"]), dt.date.fromisoformat(case["as_of"])
            end = dt.date.fromisoformat(case["quarter_end"])
            store = dict(
                conn.execute(
                    "select item, value from core.quarters(%s, %s) where ddate = %s",
                    (as_of, [cik], end),
                ).fetchall()
            )
            second = {q.item: q.value for q in reference.quarters(as_of, [cik]) if q.ddate == end}
            for item in ITEMS:
                text = case[item]
                wanted = None if text == "expect_none" else Decimal(text) * int(case["unit"])
                mine, other = store.get(item), second.get(item)
                key = (case["case_id"], cik, item, end, as_of)
                shown = "expect_none" if wanted is None else wanted
                same = (mine == wanted, other == wanted)
                note = DOUBTFUL.get((case["case_id"], item), "")
                rows.append((*key, shown, mine, other, *same, note, commit))
    return rows


def main() -> int:
    from asfiled.report_basic import track_runs, write_csv

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="write reports/golden.csv")
    args = parser.parse_args()
    rows = table()
    numbers = [row for row in rows if row[5] != "expect_none"]
    print(f"{len(rows)} answers: {len(numbers)} numbers, {len(rows) - len(numbers)} expect_none")
    store, second = (sum(row[column] for row in rows) for column in (8, 9))
    print(f"store equal: {store}, oracle equal: {second}")
    for row in rows:
        if row[10] or not (row[8] and row[9]):
            print("  ", *row[:10], row[10])
    if args.write:
        with track_runs("python scripts/golden_report.py --write"):
            write_csv(ROOT / "reports" / "golden.csv", HEADER, rows)
    return 0 if all(row[8] and row[9] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
