# Point-in-Time SEC Financials

[![ci](https://github.com/ChavahScript/point-in-time-sec/actions/workflows/ci.yml/badge.svg)](https://github.com/ChavahScript/point-in-time-sec/actions/workflows/ci.yml)

Code name: As-Filed. The Python package and the CLI keep the name `asfiled`, and the documents use As-Filed.

SEC financial statements exactly as they were known on any date, and what goes wrong when you ignore that.

Status on 2026-12-13: the store, the tests, the leak table and the first back-test exist. There is no early lock. The back-test with data through 2026-12-10 failed WF-8 (`uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10` at c48e6e3: 1,791 and 5,031 problems; SPEC 32 no. 33, added afterwards, does not undo the miss), so the lock with information date 2026-12-10 was missed, and no other date replaces it (SPEC EL-7). The next lock is 2027-01-10. An [X] is a value that has not been measured.

## What it is

1. A PostgreSQL store of numbers from 10-K and 10-Q filings. It answers one question: what had this company reported by the end of date T?
2. A measurement of how often common shortcuts give a different answer: dating numbers by period end, adding 45 or 90 days, or using today's corrected values.
3. Revenue forecasts for the next quarter of 300 US non-financial companies, to be published before the results and scored afterwards against one-line rules; a back-test over 36 past origins is done. One lock, information date 2027-01-10: the early lock, information date 2026-12-10, was missed on 2026-12-13 because the back-test with data through 2026-12-10 failed WF-8 (SPEC EL-7).

Later: a three-statement Excel model and DCF of one company with live formulas, and one Tableau Public page. They are in the [plan](docs/PLAN.md), not in this version.

## Why it exists

A number in a filing has two dates: the period it describes and the day it became public. A table of today's numbers keyed by period end mixes them up. Any test built on such a table uses information nobody had.

Example. Microsoft's fourth quarter of fiscal 2017 can be derived as year minus nine months. On 2018-05-15 the latest known year was 89,950 million (10-K of 2017-08-02) and the latest known nine months were 70,966 million (restated in the 10-Q of 2018-04-26). The difference, 18,984, is a number Microsoft never reported. The number known on that day was 23,317. [docs/SPEC.md](docs/SPEC.md) section 10.2 has the filings; the four numbers are those of the fixture `tests/fixtures/msft_fy2017/`.

## How it works

```mermaid
flowchart LR
  Z["SEC quarterly zips<br/>sub.txt, num.txt"] --> L["loader<br/>12 items, USD, whole company"]
  A["SEC submissions and<br/>companyfacts APIs"] --> N["newest quarter, checks"]
  L --> R[("PostgreSQL<br/>raw.filing, raw.num")]
  N --> R
  R --> C["core SQL<br/>known_date, as_of, quarters, ttm"]
  O["Python oracle<br/>plain loops"] -. "same answers?" .-> C
  P["property tests<br/>random filings and dates"] -. "no later fact?" .-> C
  G["20 company-quarters transcribed<br/>from the filing documents, held out"] -. "right answers?" .-> C
  C --> K["leak table"]
  C --> W["panel: company by origin"]
  W --> F["five forecasts<br/>walk-forward 2018-2026"]
  F --> Q["one locked release<br/>scored in March and April 2027"]
```

The known-at rule in one line: the filing's acceptance time in New York, made conservative. Before 17:30 on an open day counts as that day. Anything else counts from the next open day. If SEC's filing date is later, that date counts.

## Results

The tables are made from `reports/` by `uv run python scripts/results.py --write`; a test compares them. `reports/runs.csv` names the command, the commit, the time and the SHA-256 of each table that an `asfiled` command or `scripts/golden_report.py` wrote; the other files of `reports/` carry their command or commit inside, and the row of `mutants.csv` in `runs.csv` is wrong ([LOG.md](LOG.md), review of claims). All tables, also by sector, size and year: [docs/RESULTS.md](docs/RESULTS.md). Definitions: [docs/MEASUREMENT.md](docs/MEASUREMENT.md).

<!-- table store -->
| Result | Value | Command |
|---|---|---|
| Companies, filings, numbers in the store | 9,944, 272,595, 8,382,731 | `asfiled db status` |
| Random dates tested, answers read, later facts found | 1,000, 3,950,823, 0 | `pytest -m full_store -k fs_t1` |
| SQL compared with the Python oracle: `as_of` answers, quarters, trailing sums; mismatches | 348,097, 289,078, 5,453; 0 | `pytest -m full_store -k "fs_t2 or fs_t6"` |
| Fourth quarters recomputed as year minus nine months, misses | 316,647, 0 | `pytest -m full_store -k fs_t3` |
| Golden answers from the filing documents, equal at the first run (store; oracle) | 60 of 60 (4 of them: no value expected); 60 | `pytest -m golden`, `scripts/golden_report.py` |
| Values compared with a second SEC feed, exact matches | 2,000, 2,000 | `asfiled check feed2` |
| Balance sheets that tie exactly | 99.85% of 543,784 | `asfiled check identity` |
| Three quarters add up to the nine months (four income items) | 83.47% of 177,347 | `asfiled check quarters` |
| Derived fourth quarters refused, by code | `basis_unknown` 2.84%; `missing_ytd` 4.76% | `asfiled check quarters` |
| Derived fourth quarters against a printed one (2012 to 2020) | 777 of 845 equal | `asfiled check quarters` |
| Filings checked for time zone, agreed | 50, 50 | `asfiled check tz` |
| Planted mistakes tried, caught | 11, 11 | `scripts/mutation.py` |
<!-- end -->

The store holds 64 quarterly files and the API filings of 2026-10-01 to 2026-12-01. The leak table below was measured on the 64 quarterly files alone, before the API filings were loaded (272,323 filings and 8,372,416 numbers, the sums of `sub_kept` and `num_kept` in `manifest/fsds.csv`). The rows of FS-T1, FS-T2, FS-T3 and FS-T6 come from the full-store tests as they are now, run at 9c2c675 on the store with the API filings (272,595 filings, columns of `reports/full_store.csv`); FS-T1 also found 0 answers that differ from the ones computed again from the raw rows. The golden answers were transcribed from the filing documents in two passes that saw no stored value; the two halves are not independent readings of each other ([docs/RESULTS.md](docs/RESULTS.md) section 1). The second feed comes from the same XBRL filings; at its first run one of the 2,000 values differed, because a rule of this project was wrong (SPEC AP-3, LOG).

`asfiled leak --d0 2012-01-31 --d1 2026-09-30`, 740 companies, twelve items, 177 month ends, quarterly files only:

<!-- table leak -->
| Shortcut | Answers that differ | Period too early | Period too late | Same period, other value | Facts dated early | Median days early |
|---|---|---|---|---|---|---|
| period end | 60.9% | 60.9% | 0.0% | 0.0% | 100.0% | 38 |
| period end + 45 or 90 days | 11.6% | 0.6% | 11.0% | 0.0% | 2.4% | 6 |
| latest value | 8.9% | 0.0% | 0.0% | 8.9% | 9.2% | 365 |
| period end and latest value | 64.0% | 60.9% | 0.0% | 3.0% | 100.0% | 38 |
<!-- end -->

`asfiled backtest --data-through 2026-12-01`, first run, made after [docs/rules/PREREG.md](docs/rules/PREREG.md) was committed; a second run gave the same bytes:

<!-- table backtest -->
| Back-test 2018 to 2026, 9,920 company-quarters | MASE | Relative error (median) | Wins against last year | 80% interval coverage |
|---|---|---|---|---|
| same quarter last year | 1.296 | 11.3% |  | 77.8% |
| same quarter times latest growth | 0.863 | 5.6% | 68.0% | 79.1% |
| Foster AR(1) on seasonal differences | 0.879 | 6.3% | 67.7% | 79.3% |
| ridge (primary, chosen in advance) | 0.803 | 5.9% | 71.0% | 79.7% |
| gradient-boosted trees | 0.785 | 5.4% | 71.9% | 79.3% |
<!-- end -->

<!-- table difference -->
| Scaled error of last_year minus that of the model (above 0: model better) | Point | 95% interval, two-way | 95% interval, blocks of 4 |
|---|---|---|---|
| ridge | 0.493 | 0.435 to 0.553 | 0.407 to 0.586 |
| trees | 0.511 | 0.451 to 0.574 | 0.425 to 0.607 |
| foster | 0.418 | 0.352 to 0.485 | 0.319 to 0.526 |
| growth | 0.434 | 0.368 to 0.499 | 0.345 to 0.528 |
<!-- end -->

MASE is the mean of the absolute error divided by the company's average seasonal change, so 1.0 is the in-sample error of the one-line rule. The primary model and the baseline were fixed before any data was loaded; nothing was tuned after the tables were read. The trees are ahead of ridge (0.785 against 0.803), and the one-line growth rule alone has 0.434 of ridge's 0.493 gain over last year. The 80% intervals of ridge covered 64.3% of the rows of 2020 and 93.0% of those of 2022 ([docs/RESULTS.md](docs/RESULTS.md) section 3). The run with data through 2026-12-10 failed WF-8, so there is no early lock (status line above).

<!-- table exploratory_line -->
Added after pre-registration, exploratory, and not part of the headline or of a lock: a small feed-forward network (PyTorch) is behind ridge, with MASE 0.811 on the same 9,920 company-quarters, against 0.803 for ridge and 1.296 for last_year. The difference, the scaled error of ridge minus that of the network, is -0.007 (95% interval -0.020 to 0.005); it is not separated from zero. `scripts/exploratory_torch.py --data-through 2026-12-01`; rules: [docs/EXPLORATORY.md](docs/EXPLORATORY.md); tables: [docs/RESULTS.md](docs/RESULTS.md) section 5.
<!-- end -->

`asfiled score --release lock-2027-01`. There is no `lock-2026-12`: the early lock was missed on 2026-12-13, because the back-test with data through 2026-12-10 failed WF-8, and no other date replaces it (SPEC EL-7).

| Live quarter | Lock like the back-test origins, information date 2027-01-10 |
|---|---|
| Release, published (GitHub time), immutable | `lock-2027-01`, [X], [X] |
| Companies forecast, excluded, scored | [X], [X], [X] |
| MASE ridge, MASE last year | [X], [X] |
| 80% interval coverage | [X]% |

## Quick start

Requirements on macOS: `brew install postgresql@16 uv`. Free disk: 1 GB for the tests, 20 GB for the full history.

```
git clone <this repository> && cd point-in-time-sec
PGBIN="$(brew --prefix postgresql@16)/bin"; PGHOME="$HOME/.local/share/as-filed"; mkdir -p "$PGHOME"
"$PGBIN/initdb" -D "$PGHOME/pg16" -U asfiled --auth-local=trust --auth-host=scram-sha-256 --locale=C --encoding=UTF8
"$PGBIN/pg_ctl" -D "$PGHOME/pg16" -l "$PGHOME/pg16.log" -o "-p 5433 -c listen_addresses= -c unix_socket_directories=/tmp" start
"$PGBIN/createdb" -h /tmp -p 5433 -U asfiled asfiled
"$PGBIN/createdb" -h /tmp -p 5433 -U asfiled asfiled_test
```

Without any SEC access, on the committed fixtures:

```
uv sync --locked
uv run asfiled db migrate
uv run asfiled db migrate --test
CI=true uv run pytest -q
```

With SEC data: `cp .env.example .env`, put your own name and contact into `SEC_USER_AGENT`, then:

```
uv run --env-file .env asfiled fetch days
uv run --env-file .env asfiled fetch fsds 2009q2
uv run asfiled load fsds 2009q2
```

The first load should print 19 of 22 filings and 405 of 3,999 numbers kept. [docs/SPEC.md](docs/SPEC.md) section 15 lists every count. `CI=true` leaves out tests of steps that are not finished and tests that need files you do not have.

The complete history is 63 zips (5.66 GB transferred, one at a time, two requests a second at most) and 2.94 GB of database (2,941,180,951 bytes with the API filings, `asfiled db status`, `reports/store.csv`): `uv run --env-file .env asfiled fetch fsds --range 2011q1:2026q3 --load --delete`.

Ask a question (after the load of 2009q2):

```
"$PGBIN/psql" -h /tmp -p 5433 -U asfiled -d asfiled -c \
  "select item, ddate, qtrs, value, adsh, known_date from core.as_of('2009-06-25', array[796343]) order by 1, 2, 3"
```

Adobe's 10-Q for May 2009 was accepted at 21:17 on 2009-06-25. On that date the answer is empty. One day later it has 32 rows, 15 of them for 2009-05-31.

Without SEC access the same question works on the committed copy of that file in the test database: `uv run asfiled load fixture tests/fixtures/fsds_2009q2 --test`, then the query above with `-d asfiled_test`.

These steps were followed twice on 2026-12-01, each time in a new clone with a new database cluster: at 603e6d7, 1,296 tests passed with `CI=true` in 160 seconds; at 3471438, 1,296 passed in 226 seconds on a busier machine; both times ruff was clean and the two answers were 0 and 32 rows. GitHub Actions runs the same steps on every push (`.github/workflows/ci.yml`).

To reproduce a number of Results: take the commit that `reports/runs.csv` or the report file names, run `uv sync --locked` and the command that stands next to the number, and compare with the file in `reports/`; outputs are sorted, so two runs on the same store give the same bytes. Commands on the store need the full history. The leak table, the cohorts and the cost of the known-at rule were made before `asfiled api load` (272,323 filings), so they need the 64 quarterly files alone.

## Dashboard

`uv run asfiled dashboard` reads the committed tables of `reports/` and writes a static site to `site/`: `index.html` and `plotly.min.js` (the bundle of the pinned `plotly` package). The page needs no server and no network; open the file in a browser. Every plotted value is a cell of the CSV file named under its chart, passed through unchanged (no rounding, no recomputation), and the build is deterministic: the same tables give the same bytes. `tests/dashboard/` compares each plotted value with its cell, builds twice, and checks that the committed `site/` equals a fresh build. Nothing is published; the folder can be served as it is.

| Chart | What it shows | Source |
|---|---|---|
| Answers that differ | Stacked bars per shortcut: month-end cells with a period too early, too late, or the same period with another value | `leak.csv` |
| How early a shortcut shows a fact | Grouped bars per shortcut: median and 90th percentile of days early | `leak.csv` |
| Median days early by statement | Heatmap, income / cash flow / balance sheet against the four shortcuts | `leak_items.csv` |
| Back-test error by model | Grouped bars of MASE for the five models, on all origins and without 2020 | `backtest_overall.csv` |
| Gain over last year's quarter | Per model the point estimate with the two bootstrap intervals; above zero the model is better | `backtest_difference.csv` |
| 80% interval coverage | Per model the measured coverage with its bootstrap interval, next to the nominal level | `backtest_coverage.csv` |
| MASE by year | One line per model over the origin years | `backtest_year.csv` |
| MASE by sector | Heatmap of model against sector | `backtest_sector.csv` |
| Cohort funnel | Lines per cohort date: companies dropped by the first rule they fail, and eligible companies | `cohort_counts.csv` |

## R reproduction

The leak table and the back-test summary tables are computed a second time in R (`r/`) and compared with the Python tables cell by cell. Setup, once: `brew install r`, then `PKG_CONFIG_PATH="$(brew --prefix postgresql@16)/lib/pkgconfig" R_LIBS_USER="$PWD/r/library" Rscript r/setup.R`, which installs DBI, RPostgres and data.table into `r/library` (git-ignored) and writes their versions to `r/versions.txt`. Then, from the project folder:

```
export R_LIBS_USER="$PWD/r/library"
Rscript r/backtest.R   # reports/r_backtest_{overall,year,sector,size}.csv, from reports/backtest_forecasts.csv; base R only
Rscript r/leak.R       # reports/r_leak.csv, r_leak_items.csv, r_leak_inputs.csv, from the store on port 5433 (start the cluster as above, stop it after)
Rscript r/compare.R    # reports/r_check.csv and reports/r_check_differences.csv
```

`r/backtest.R` recomputes MASE, the medians, the win rate, the coverage and the tables by year, sector and size from the forecasts file. `r/leak.R` reads the versions of every number, the filing dates and the clocks of the items from the store, then rebuilds the month-end grid, the answer of each shortcut and the counts in R, without calling `core.leak_table`. It reads only the batches of the quarterly files, because the committed leak table was measured before the API filings were loaded; `Rscript r/leak.R --with-api` reads those too and writes `reports/r_leak_with_api*.csv`, which has no committed counterpart. `r/compare.R` compares two numbers as equal when they differ by at most 1e-9 of the larger one (of 1 for numbers below 1), a count must match exactly, text must be identical, and a row on one side only counts every one of its cells as different. The bootstrap tables (`backtest_difference.csv`, the intervals of `backtest_coverage.csv`) use a seeded NumPy generator and are not recomputed.

<!-- table r_check -->
| Table | Rows (Python, R) | Cells compared | Cells that differ | Largest relative difference |
|---|---|---|---|---|
| `leak.csv` | 4, 4 | 36 | 0 | 0 |
| `leak_items.csv` | 12, 12 | 48 | 0 | 0 |
| `backtest_overall.csv` | 10, 10 | 120 | 0 | 9.8e-15 |
| `backtest_year.csv` | 45, 45 | 315 | 0 | 2.4e-15 |
| `backtest_sector.csv` | 40, 40 | 280 | 0 | 3.1e-15 |
| `backtest_size.csv` | 15, 15 | 105 | 0 | 2.2e-15 |
<!-- end -->

Result: 904 cells compared, 0 differ (`reports/r_check.csv`). The counts of the leak table, including the 1,040,735 cells of the first shortcut, are equal to the unit. The decimals differ in the 14th digit or later: NumPy adds in pairs and R's `mean()` adds in order and then corrects with a second pass (this R has no long double: `capabilities("long.double")` is FALSE), so a mean of 9,920 values differs at that level (largest absolute difference 2.2e-14, `mean_width` of `trees` on all origins). That is far inside the tolerance and is not a finding about the data. One finding came from the scope and not from a cell: on the store as it is now, with the API filings loaded, the same code gives 352,218 leak facts against 349,200 and 1,040,759 cells against 1,040,735 for the first shortcut (`reports/r_leak_with_api.csv`, `reports/r_leak_with_api_inputs.csv`), so the committed table can only be reproduced from the quarterly files. `tests/r_check/` runs R on a copy of the tables, checks that R gives the same bytes again, that a changed outcome and a missing row are found, and that the tolerance is 1e-9; its tests skip where `Rscript` is missing (CI), and the leak test needs `-m full_store`.

## What it does not claim

- It does not say what the market knew. Press releases usually come before the 10-Q. The store says what had been reported in 10-K and 10-Q filings.
- It does not prove that nothing leaks. Tests on 1,000 random dates found 0 later facts. Tests find errors; they do not prove there are none.
- A second SEC feed is compared with the first. It comes from the same filings, so it is not independent.
- Not every fourth quarter exists. A year can be restated while its nine months never are, and a division can be sold in the fourth quarter. Then the filings hold no fourth quarter on one basis, and the store refuses the value (the share is in the first table of Results). [docs/SPEC.md](docs/SPEC.md) sections 10.2 and 10.5 show both cases.
- SEC's files have holes. `2016q3.zip` holds 7 of 480 10-K and 10-Q filings of companies of the store that were accepted from 2016-08-29 to 2016-09-27. The numbers appear later as comparatives, so they are late, and the cohort of 2016-09-30 misses almost all companies concerned. [docs/what-does-not-tie.md](docs/what-does-not-tie.md) has the causes of every mismatch class.
- 11.9% to 14.5% of the filings of each year from 2019 on, and 27.3% to 29.6% in 2011 to 2017, have no revenue item (`reports/tags.csv`): the filer has no revenue or uses a tag outside the list, for example `SalesRevenueGoodsNet` alone (up to 473 filings a quarter until 2019q2 and none in the counted quarters after it, `reports/tags_goods_only.csv`) or a utility's own revenue tag.
- Days, not minutes. A filing accepted at or after 17:30 New York time counts from the next business day. A filing that began before 17:30 and was accepted after it is dated one day late.
- No prices, no returns, no trading strategy.
- There is one lock, information date 2027-01-10, like the back-test origins. The early lock (2026-12-10, an extra origin) was missed on 2026-12-13, because the back-test with data through 2026-12-10 failed WF-8 (SPEC EL-7).
- One live quarter is one draw. The back-test over 36 quarterly origins is the evidence about accuracy. The locked release only shows that the live forecasts came first.
- 80% intervals are measured for coverage. Nothing is guaranteed.
- Nothing here is investment advice, and no share price is used.

## Repository map

| Path | Contents |
|---|---|
| `sql/core/` | as-of rules, fiscal quarters, trailing twelve months, leak table |
| `sql/schema/`, `sql/report/` | tables; cohort and panel |
| `src/asfiled/core/` | oracle, one-line rules, ridge, scorecard, bootstrap |
| `src/asfiled/` (rest) | downloader, loader, API loader, checks, harness, lock and score, reports, command line |
| `tests/spec/`, `tests/core/`, `tests/e2e/`, `tests/full/` | specification, property, end-to-end and full-store tests |
| `tests/fixtures/`, `tests/golden/` | toy fixtures; values transcribed from filing documents |
| `src/asfiled/dashboard.py`, `site/` | the static site built by `asfiled dashboard` |
| `r/` | R scripts that recompute the leak table and the back-test tables; `r/library` is git-ignored |
| `scripts/` | mutation drill, golden table, result tables, comparison of two back-tests |
| `reference/`, `manifest/` | items, closed days, list of loaded files with checksums |
| `reports/`, `tableau/` | tables produced by commands; `release/` comes with the first lock |
| `docs/` | see below |

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | rules, interfaces, worked examples |
| [docs/TESTING.md](docs/TESTING.md) | every test with its expected value, mutation drill, golden file |
| [docs/MEASUREMENT.md](docs/MEASUREMENT.md) | what is measured, how, and how results are worded |
| [docs/RESULTS.md](docs/RESULTS.md) | every result table, made from `reports/` |
| [docs/what-does-not-tie.md](docs/what-does-not-tie.md) | every class of mismatch with its cause, count and one filing |
| [docs/rules/PREREG.md](docs/rules/PREREG.md) | rules of the back-test and of both locks, committed before the first run |
| [docs/LOCK-CHECKLIST.md](docs/LOCK-CHECKLIST.md) | commands of the early lock, 2026-12-11 to 13 |
| [docs/DATA.md](docs/DATA.md) | sources, terms, sizes, open checks |
| [docs/PLAN.md](docs/PLAN.md) | milestones, stop lines, what is not done |
| [docs/AGENT-WORKFLOW.md](docs/AGENT-WORKFLOW.md) | Engineering workflow |
| [LOG.md](LOG.md), [CLAUDE.md](CLAUDE.md) | engineering log; repository rules |

## Data and licence

- Source: US Securities and Exchange Commission, EDGAR. SEC states that information on its site is public and may be copied and distributed without permission, and asks to be cited (<https://www.sec.gov/about/privacy-information>). No SEC seal or logo is used.
- SEC asks automated users to send a name and contact in the User-Agent and to stay at or below 10 requests a second. The code sends at most 2 a second and refuses to run without a contact, which you put in `.env`.
- The network commands are the only ones that need that contact. Everything else runs on committed fixtures.
- Raw SEC files stay out of the repository. `manifest/fsds.csv` lists each file with its SHA-256.
- The test fixtures hold one 2009 file with company addresses and phone numbers removed, and the rows of the twelve items of 19 companies for the golden tests.
- Discount-rate inputs of the later workbook come from the US Treasury and from Aswath Damodaran's public data pages, cited in the cells. Their files are not copied here.
- Code licence: MIT, see [LICENSE](LICENSE).

Details: [docs/DATA.md](docs/DATA.md).
