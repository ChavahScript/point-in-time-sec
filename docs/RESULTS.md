# RESULTS

All tables between `table` marks are made from the files of `reports/` by `uv run python scripts/results.py --write`; nothing in them is typed. `reports/runs.csv` holds the command, the commit, the time and the hash of every file. Definitions and wording: [MEASUREMENT.md](MEASUREMENT.md). What does not match, with causes: [what-does-not-tie.md](what-does-not-tie.md).

## 1. Store

<!-- table store -->
<!-- end -->

The golden answers were transcribed from the filing documents by two sessions that did not see the store's values; how far they are independent of each other is in [AGENT-WORKFLOW.md](AGENT-WORKFLOW.md) section 3. Four answers were named as doubtful before the first comparison (`reports/golden.csv`, column `doubtful`). The second feed is not independent: both feeds come from the same XBRL filings.

Cost of the known-at rule (`asfiled report lag`):

<!-- table known_at -->
<!-- end -->

Cohorts (`asfiled cohort build`, 300 companies at each date; the cohort of 2016-09-30 is affected by the hole of 2016q3, see what-does-not-tie):

<!-- table cohorts -->
<!-- end -->

## 2. Leak table

`asfiled leak --d0 2012-01-31 --d1 2026-09-30`: 740 companies that were ever in a cohort, twelve items, 177 month ends. Made from the store of the quarterly files, before any API filing was loaded, so "latest value" means the latest value up to 2026q3. The whole table was computed a second time by a separate plain-Python program from the definitions of SPEC 13; all 36 numbers were equal.

<!-- table leak_full -->
<!-- end -->

By item group (days only):

<!-- table leak_items -->
<!-- end -->

24 facts were known on or before the period end that they name, because the filing carries a wrong date; they are why `period_end` is late in 99 cells.

## 3. Back-test, origins 2018-01-10 to 2026-10-10

<!-- table run -->
<!-- end -->

Headline, fixed in advance: ridge against last_year, MASE, all rows of the common sample.

<!-- table overall -->
<!-- end -->

<!-- table difference -->
<!-- end -->

Interval coverage, with the same two-way bootstrap:

<!-- table coverage -->
<!-- end -->

By sector. Many utilities are not in the cohorts, because they use other revenue tags (SPEC 6).

<!-- table sector -->
<!-- end -->

By size group:

<!-- table size -->
<!-- end -->

By calendar year of the origin:

<!-- table year -->
<!-- end -->

Rows lost on the way to the common sample, and rows without an outcome:

<!-- table samples -->
<!-- end -->

<!-- table no_outcome -->
<!-- end -->

Only one comparison is the headline. Everything else is description; no sector, size or year is called better or worse than another on the strength of these tables.

## 4. Live quarters

Nothing is published yet. The early lock is planned for 2026-12-12 ([LOCK-CHECKLIST.md](LOCK-CHECKLIST.md)); scores follow on 2027-03-20 and 2027-04-17.
