# MEASUREMENT: what is measured, how, and what may be said

Version 1.3, 2026-12-01. Definitions are in [SPEC.md](SPEC.md); this file says how to run, report and word them. The measured tables are in [RESULTS.md](RESULTS.md), made from `reports/`; the tables of section 5 are the form.

## 1. Rules

1. A number is published only if a command in this repository produced it, from a named commit, with its output in `reports/`.
2. Every table prints: command, commit, date, number of rows, number of companies.
3. Baselines are printed in the same table as the model.
4. Nothing is tuned after a result is seen. A change after a result is a new dated section in PREREG and a second table; the first table stays.
5. [X] stays [X] until measured. "About" and "roughly" are not used.
6. A disappointing number is printed at the same size as a pleasing one.

## 2. What is measured

| ID | Quantity | Unit | Command | Output |
|---|---|---|---|---|
| ME1 | companies, filings, numbers kept; filings by quarter file | count | `asfiled db status --write`, `asfiled check counts` | `reports/store.csv`, `reports/counts.csv` |
| ME2 | random dates tested, later facts found | count | `pytest -m full_store` (FS-T1) | `reports/full_store.csv` |
| ME3 | answers compared with the oracle, mismatches | count | `pytest -m full_store` (FS-T2, FS-T6) | `reports/full_store.csv` |
| ME4 | golden values matched at the first run, and after corrections | of 60 | `pytest -m golden`, `scripts/golden_report.py --write` | `reports/golden_first_run.txt`, `reports/golden.csv` |
| ME5 | values compared with the second feed, exact matches, causes of mismatches | %, counts | `asfiled check feed2` | `reports/feed2.csv` |
| ME6 | balance sheets that tie | % | `asfiled check identity` | `reports/identity.csv` |
| ME7 | Q1 + Q2 + Q3 equals nine months; Q4 against printed Q4; refused rows by code and year; derived revenue quarters at or below zero | %, counts | `asfiled check quarters` | `reports/quarters.csv` |
| ME8 | filings whose time agrees | of 50 | `asfiled check tz` | `reports/tz.csv` |
| ME9 | leak table | %, days | `asfiled leak` | `reports/leak.csv` |
| ME10 | days from quarter end to known_date, by filer status and year | median, 90th percentile | `asfiled report lag` | `reports/lag.csv` |
| ME11 | first-reported revenue quarters later changed, and by how much | %, median % | `asfiled report restated` | `reports/restated.csv` |
| ME12 | cohort sizes, refusals by reason | count | `asfiled cohort build` | `reports/cohort_counts.csv` |
| ME13 | back-test accuracy, five models | section 5 | `asfiled backtest --data-through D` | `reports/backtest_*.csv` (first run, D = 2026-12-01), `reports/backtest_2026-12-10/` (from 2026-12-11) |
| ME14 | interval coverage and width | %, scaled | `asfiled backtest` | `reports/backtest_coverage.csv` |
| ME15 | live quarter, each lock by itself | section 5 | `asfiled score` | `reports/score-2026-12.csv`, `reports/score-2027-01.csv` |
| ME16 | workbook (later): inputs, checks, recomputed cells | count | `asfiled workbook lint` | `reports/workbook.csv` |
| ME17 | run times: load per quarter, as_of, quarters, back-test | seconds | printed by each command | `reports/timing.csv` |
| ME18 | mutation drill: mutants tried, caught, first failing test | count | `scripts/mutation.py --write` | `reports/mutants.csv` |
| ME19 | cost of the known-at rule | % | `asfiled report lag` | `reports/known_at.csv` |

## 3. Baselines

| Question | Baseline |
|---|---|
| Is the store right? | the filing documents (golden), a second implementation, a second feed |
| Does timing matter? | the true clock against period end, +45/+90 days, latest value |
| Does a model help? | `last_year`, then `growth`, then `foster`. A model that does not beat `last_year` has no value, whatever its other scores |
| Is an interval useful? | `last_year` with its own conformal interval: compare coverage and width together |
| Is the workbook forecast useful? | the one-line rule on the Compare tab |

## 4. Statistics

| Quantity | Statistic | Uncertainty |
|---|---|---|
| ME2 | count of violations | zero found is reported as "found none in [X] dates", never as a rate; the dates share facts, so they are not independent trials |
| ME4 | matched of 60 | none; list every miss |
| ME5 | share of exact matches | Wilson 95% interval; also by item. Values of one company are related, so print the number of companies |
| ME9 | share of cells that differ; median days over facts | no interval: it is a count over the whole grid, not a sample. Print cells and facts |
| ME13 | mean scaled error (MASE), median relative error, win rate | bootstrap over origins and companies (SPEC 26) on the difference to `last_year`; blocks of four origins as a sensitivity |
| ME14 | coverage | same bootstrap on the indicator covered or not; nominal 80% printed next to it |
| ME15 | same as ME13 for one quarter, one table per lock, never pooled (EL-8) | company-only bootstrap, labelled "does not cover a shock shared by the quarter" |

Sample rules.

- Common sample: rows where all five models have a forecast and the outcome exists (WF-6). Print how many rows each model loses.
- Rows without outcome are counted by reason: no later filing, late, refused, nonpositive.
- Refusals are not random: companies that restate or sell a division drop out for up to three years. Print how many cohort candidates fail CO-3 in each year, next to the cohort sizes.
- Groups under 30 rows show the count only (SC-4).
- MASE is dominated by companies with a small scale. Print the median scaled error next to the mean, and the share of the total that the worst 1% of rows contribute.
- One year, 2020, will look unlike the others. Print tables with and without 2020 origins; the headline uses all.

Multiple looks. Five models, eight sectors, three sizes and nine years give many cells. Only one comparison is the headline: `ridge` against `last_year`, all rows, MASE. Everything else is description. Do not print "significant" for a sector.

## 5. Result tables to fill

### 5.1 Store

| | Value |
|---|---|
| Quarter files loaded | [X] of 63 |
| Companies, filings, numbers | [X], [X], [X] |
| Rejected numbers by reason | [X] |
| Random dates tested, later facts found | [X], [X] |
| Keys compared with the oracle, mismatches | [X], [X] |
| Golden: first run, after correction | [X] of 60, [X] of 60 |
| Second feed: values, exact, causes 1 to 5 | [X], [X]% ([X]-[X]), [X] |
| Balance sheets that tie | [X]% of [X] |
| Nine months equals the three quarters | [X]% of [X] |
| Derived Q4 equals printed Q4 (2012-2020) | [X]% of [X] |
| Derived Q4 refused: `missing_ytd`, `basis_unknown`; derived revenue quarters at or below zero | [X]%, [X]%, [X] |
| Time zone | [X] of 50 |

### 5.2 Leak

| Clock | Cells | Differ % | Period too early % | Period too late % | Same period, other value % | Facts | Early facts % | Median days early | 90th percentile |
|---|---|---|---|---|---|---|---|---|---|
| period_end | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |
| plus_45_90 | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |
| latest_value | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |
| both | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |

Also by item group: revenue, operating income and net income; cash-flow items; balance-sheet items.

### 5.3 Back-test, origins 2018-01-10 to 2026-10-10

| Model | Rows | Companies | MASE | Median scaled error | Median relative error % | Win rate | Coverage % | Mean scaled width | Fallbacks |
|---|---|---|---|---|---|---|---|---|---|
| last_year | [X] | [X] | [X] | [X] | [X] | | [X] | [X] | [X] |
| growth | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |
| foster | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |
| ridge | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |
| trees | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] | [X] |

| Difference to last_year in scaled error (above 0: model better) | Point | 95% interval, two-way | 95% interval, blocks of 4 |
|---|---|---|---|
| ridge | [X] | [X] to [X] | [X] to [X] |
| trees | [X] | [X] to [X] | [X] to [X] |
| foster | [X] | [X] to [X] | [X] to [X] |
| growth | [X] | [X] to [X] | [X] to [X] |

By sector (8 rows), by size (3 rows), by year (9 rows): model columns as above, MASE and coverage only, with row counts.

### 5.4 Live quarters

One table per lock. The early lock is an extra origin and not one of the back-test origins; the numbers of 5.3 are not a baseline for it in the same sense as for the second lock (EL-9).

| | Early lock, information date 2026-12-10 | Like-for-like lock, information date 2027-01-10 |
|---|---|---|
| Release, `publishedAt` (UTC), `isImmutable` | lock-2026-12, [X], [X] | lock-2027-01, [X], [X] |
| Cohort, excluded by reason, forecast | [X], [X], [X] | [X], [X], [X] |
| Forecasts whose quarter had not ended at publication | [X] | [X] |
| Scored by 2027-03-20, by 2027-04-17, no outcome | [X], [X], [X] | [X], [X], [X] |
| (cik, target) pairs that are in both locks | [X] | [X] |

| Model | MASE | Median relative error % | Win rate | Coverage % |
|---|---|---|---|---|
| five rows as in 5.3, once per lock | [X] | [X] | [X] | [X] |

One paragraph each, per lock: the biggest miss and why; the sector that surprised; what the interval got wrong.

### 5.5 Workbook (later)

| | Value |
|---|---|
| Company, 10-Ks used | [X], [X] |
| Inputs, with link | [X], [X] |
| Numbers that a later 10-K changed | [X] |
| Checks at zero (X1 to X13; X14 is a dated note) | [X] of 13 |
| Program and version that recalculated the file | [X] |
| Cells recomputed separately, differences, causes | 10, [X], [X] |
| Q4 2026 revenue: workbook, one-line rule, actual | [X], [X], [X] (actual after the company reports) |

### 5.6 Cost of the known-at rule

| | Value |
|---|---|
| Filings accepted at or after 17:30 | [X]% |
| Filings whose known_date is later than SEC's filing date | [X]% |
| Filings where SEC's filing date decides (KA-3: it is later than the candidate day) | [X]% |

## 6. How to run it

1. Clean tree, tagged commit, `uv sync --locked`, `OMP_NUM_THREADS=1`.
2. `asfiled db status` before and after; the counts must not change.
3. Run the command. Do not look at partial output of the back-test; read the finished tables once and write down what they say before opening any plot.
4. Run it a second time. The hashes must match.
5. Commit `reports/` alone, message `data: ...`, with the command in the body.

Record with every run: commit, database counts, batch hashes, `uv.lock` hash, macOS and chip, PostgreSQL version, date and time.

Timing numbers are taken on an idle Mac on power, the median of five runs, with the load average printed. A timing without its load average is not published.

## 7. Disappointing results

| Result | What to do | What to write |
|---|---|---|
| `last_year` beats every model | print the table; use `last_year` on the Tableau page as the reference line | "No model beat the one-line rule on this sample." |
| ridge wins, but the interval includes zero | print both | "The difference is [X] (95% interval [X] to [X]); it is not separated from zero." |
| coverage is 65% or 95% | print coverage and width, by year | "The 80% intervals covered [X]%." Do not rescale afterwards |
| the +45/+90 rule agrees almost always | print it | "For this universe a fixed lag is close to acceptance times; it was late by a median of [X] days." |
| restatements are rare | print it | "[X]% of first-reported quarters were later changed." |
| the second feed disagrees on many values | classify 100 one by one | "[X]% agree; the rest fall into [X] causes." |
| golden misses | list them | "[X] of 60 matched at the first run; [X] were transcription errors, [X] store errors, [X] specification errors." |
| a lock was missed | say so | "The December lock was missed; the January lock stands by itself." or "The January lock was missed; the next quarter is locked on [X]." |
| the two locks disagree | print both | "The December and the January forecasts of the same quarter differ by [X]; they are not independent." |
| an error is found after the lock | erratum release, score both | "Forecasts as published, and as corrected; the correction changed [X] values." |
| the live quarter is bad | print it first | "In the one live quarter the error was [X] against [X]; the back-test said [X]." |

What not to do: drop the bad sector, move the start year, change the metric, add a sixth model, remove outliers after seeing them, call a tie a win.

## 8. Wording

| Say | Do not say | Why |
|---|---|---|
| reported in 10-K and 10-Q filings by date T | known to the market by date T | press releases come first |
| tests on [X] random dates found no later fact | proved no look-ahead | tests are not proofs |
| a second SEC feed agrees on [X]% of [X] values | independently verified | same filings, same XBRL |
| a separate implementation in Python, written without reading the SQL | an independent oracle | same specification |
| transcribed from the filing documents, held out from the store | audited, checked by a person | it was a separate pass; no check by a person is recorded |
| published on GitHub on [date] before the companies reported | timestamped by a git tag | a tag date can be set by anyone; the release time is GitHub's |
| immutable release | tamper-proof | title and notes can be edited; the account owner can delete the release |
| 80% intervals covered [X]% | calibrated 80% intervals | coverage is measured, exchangeability fails |
| error against last year's quarter | beats the market, alpha, signal | no prices |
| ridge and gradient-boosted trees (scikit-learn) | AI model, deep learning | it is tabular regression |
| three-statement model and DCF from filings; ten cells recomputed separately | audited, checked by a person | it was not |
| a range of value under stated inputs | fair value, undervalued, price target | no price is used |
| at day level | to the second | until CK-3 passes, and even then the rule is by day |
| [X] companies that met a written rule | all US companies | cohort |
| one live quarter, two locks that overlap | track record, two quarters | one draw and a later look at mostly the same quarter |

## 9. Checklist before a number leaves the repository

- The command runs on a clean clone and gives the same number.
- The commit is public.
- The table shows rows, companies and dates.
- The sentence uses a left-column phrase of section 8.
- The number is the same in README.md, on the Tableau page and wherever else it is quoted.
