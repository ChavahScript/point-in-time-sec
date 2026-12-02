"""WF-8 rehearsal: an earlier end of the data, from the same store, must give the same forecasts.

    OMP_NUM_THREADS=1 uv run python scripts/rehearse_wf8.py OUT --through 2026-11-15
    uv run python scripts/compare_backtests.py OUT/backtest reports

Builds the grid panel from the main database (read only) with outcomes through the given day, which
lies between the last grid origin and the end of the store, writes it to OUT/panel_grid.csv, and
runs the back-test with data through that day into OUT/backtest. Nothing in data/ or reports/ is
written. By P10 the store cut at that day gives the same panel, so the comparison with the back-test
in reports/ is the check of WF-8 that the run with a later end of the data will need.
With --through equal to the end of the store, the panel and the back-test must equal the committed
ones byte for byte (WF-5).
"""

from __future__ import annotations

import argparse
import datetime as dt
import time
from pathlib import Path

from asfiled import db, panel, walk
from asfiled.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--through", type=dt.date.fromisoformat, required=True)
    args = parser.parse_args()
    walk.single_thread()
    started = time.monotonic()
    with db.connect(load_config().dsn) as conn:
        conn.execute("set default_transaction_read_only = on")
        conn.commit()
        store = panel.store_through(conn)
        if args.through > store:
            parser.error(f"the store ends on {store}")
        built = panel.build(conn, panel.grid_origins(panel.FIRST_ORIGIN, store), args.through)
    digest = panel.write_panel(args.out / "panel_grid.csv", built.rows)
    print(f"{digest}  panel_grid.csv, {len(built.rows)} rows, outcomes through {args.through}")
    made = walk.backtest(built.rows, args.through)
    for name, digest in walk.write_backtest(made, args.out / "backtest").items():
        print(f"{digest}  {name}")
    print(f"store through {store}, {time.monotonic() - started:.0f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
