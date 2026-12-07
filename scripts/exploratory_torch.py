"""Back-test of the exploratory network, added after pre-registration (docs/EXPLORATORY.md).

    uv sync --locked --group exploratory
    OMP_NUM_THREADS=1 uv run --group exploratory python scripts/exploratory_torch.py \
        --data-through 2026-12-01

Reads data/panel/panel_grid.csv and reports/backtest_forecasts.csv. Writes
reports/exploratory_torch_backtest.csv and reports/exploratory_torch_summary.json, or the same two
files into the folder given with --out (for the second run, whose bytes must be the same).
Nothing else is written; reports/runs.csv is not touched.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from asfiled import exploratory
from asfiled.config import AsFiledError, load_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--data-through", type=dt.date.fromisoformat, required=True)
    parser.add_argument("--out", type=Path, default=exploratory.REPORTS)
    args = parser.parse_args(argv)
    try:
        return exploratory.run(args.data_through, args.out, load_config())
    except AsFiledError as error:
        print(f"exploratory_torch: {error}", file=sys.stderr)
        return error.code


if __name__ == "__main__":
    sys.exit(main())
