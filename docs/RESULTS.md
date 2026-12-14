# RESULTS

All tables between `table` marks are made from the files of `reports/` by `uv run python scripts/results.py --write`; nothing in them is typed. `reports/runs.csv` holds the command, the commit, the time and the hash of each table that an `asfiled` command or `scripts/golden_report.py` wrote. `full_store.csv`, `golden_first_run.txt`, `feed2_first_run.csv`, `backtest_run.json`, `exploratory_torch_summary.json` and the rehearsal file carry their commit inside. The row of `mutants.csv` in `runs.csv` is wrong: it names `asfiled backtest`, because the drill rewrote the file while the back-test ran and the back-test notes every table whose time changed; the drill itself does not write `runs.csv`. The file's own `commit` column (a7aae0a) is right (LOG, review of claims). Definitions and wording: [MEASUREMENT.md](MEASUREMENT.md). What does not match, with causes: [what-does-not-tie.md](what-does-not-tie.md).

## 1. Store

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

The golden answers were transcribed from the filing documents in passes that did not see the store's values; the limits of that are in [AGENT-WORKFLOW.md](AGENT-WORKFLOW.md) section 3.4. Four answers were named as doubtful before the first comparison (`reports/golden.csv`, column `doubtful`). The second feed is not independent: both feeds come from the same XBRL filings.

Two states of the store are measured. The cost of the known-at rule, the cohorts and the leak table were made from the 64 quarterly files before `asfiled api load` ran (272,323 filings, 8,372,416 numbers). The first row, the full-store tests FS-T1 to FS-T7, the second feed, the checks of balance sheets and quarters and the back-test include the API filings (272,595 filings, 8,382,731 numbers). All full-store tests but the timing FS-T5 ran as they are now at 9c2c675 (`reports/full_store.csv`). FS-T2, FS-T3 and FS-T6 gave the same counts as on the 64 quarterly files alone (LOG 2026-12-07), and FS-T1 found, besides 0 later facts, 0 breaks of P7 (bookkeeping) and 0 answers that differ from the ones computed again from `raw.filing` and `raw.num`.

Cost of the known-at rule (`asfiled report lag`):

<!-- table known_at -->
| What | Filings | Share |
|---|---|---|
| Filings accepted at or after 17:30 | 25,828 of 272,323 | 9.4843% |
| Filings whose known_date is later than SEC's filing date | 2,785 of 272,323 | 1.0227% |
| Filings where SEC's filing date decides (KA-3) | 0 of 272,323 | 0.0% |
<!-- end -->

Cohorts (`asfiled cohort build`, 300 companies at each date; the cohort of 2016-09-30 is affected by the hole of 2016q3, see what-does-not-tie):

<!-- table cohorts -->
| Cohort date | Eligible | Fails CO-1 first | Fails CO-3 first | Fails CO-4 first | Fails CO-5 first | Fails CO-6 first |
|---|---|---|---|---|---|---|
| 2014-09-30 | 1,285 | 1,835 | 1,093 | 1,603 | 800 | 25 |
| 2015-09-30 | 1,311 | 2,287 | 1,079 | 1,598 | 745 | 24 |
| 2016-09-30 | 1,228 | 2,796 | 975 | 1,595 | 641 | 29 |
| 2017-09-30 | 1,320 | 3,357 | 881 | 1,301 | 659 | 32 |
| 2018-09-30 | 1,260 | 3,744 | 906 | 1,219 | 649 | 32 |
| 2019-09-30 | 1,138 | 4,071 | 1,356 | 838 | 613 | 26 |
| 2020-09-30 | 1,530 | 4,434 | 859 | 668 | 737 | 30 |
| 2021-09-30 | 1,607 | 4,878 | 849 | 693 | 740 | 36 |
| 2022-09-30 | 1,633 | 4,839 | 993 | 883 | 753 | 40 |
| 2023-09-30 | 1,770 | 5,151 | 813 | 830 | 755 | 38 |
| 2024-09-30 | 1,749 | 5,583 | 690 | 766 | 714 | 38 |
| 2025-09-30 | 1,719 | 5,959 | 641 | 693 | 655 | 39 |
| 2026-09-30 | 1,656 | 6,356 | 625 | 645 | 622 | 40 |
<!-- end -->

## 2. Leak table

`asfiled leak --d0 2012-01-31 --d1 2026-09-30`: 740 companies that were ever in a cohort, twelve items, 177 month ends. Made from the store of the quarterly files, before any API filing was loaded, so "latest value" means the latest value up to 2026q3. The whole table was computed a second time by a separate plain-Python program from the definitions of SPEC 13; all 36 numbers were equal.

<!-- table leak_full -->
| Clock | Cells | Differ | Period too early | Period too late | Same period, other value | Facts | Early facts | Median days early | 90th percentile |
|---|---|---|---|---|---|---|---|---|---|
| period_end | 1,040,735 | 60.93% | 60.92% | 0.01% | 0.00% | 349,200 | 99.99% | 38 | 60 |
| plus_45_90 | 1,039,480 | 11.62% | 0.63% | 11.00% | 0.00% | 349,200 | 2.45% | 6 | 118 |
| latest_value | 1,039,415 | 8.90% | 0.00% | 0.00% | 8.90% | 349,200 | 9.24% | 365 | 728 |
| both | 1,040,735 | 63.95% | 60.92% | 0.01% | 3.02% | 349,200 | 99.99% | 38 | 60 |
<!-- end -->

By item group (days only):

<!-- table leak_items -->
| Items | Clock | Facts | Early facts | Median days early | 90th percentile |
|---|---|---|---|---|---|
| income | period_end | 112,522 | 99.99% | 38 | 60 |
| income | plus_45_90 | 112,522 | 2.48% | 6 | 117 |
| income | latest_value | 112,522 | 12.27% | 367 | 729 |
| income | both | 112,522 | 99.99% | 38 | 60 |
| cash_flow | period_end | 62,024 | 100.00% | 38 | 60 |
| cash_flow | plus_45_90 | 62,024 | 2.39% | 7 | 120 |
| cash_flow | latest_value | 62,024 | 7.84% | 365 | 728 |
| cash_flow | both | 62,024 | 100.00% | 38 | 60 |
| balance_sheet | period_end | 174,654 | 99.99% | 38 | 60 |
| balance_sheet | plus_45_90 | 174,654 | 2.44% | 7 | 117 |
| balance_sheet | latest_value | 174,654 | 7.78% | 364 | 727 |
| balance_sheet | both | 174,654 | 99.99% | 38 | 60 |
<!-- end -->

24 facts were known on or before the period end that they name, because the filing carries a wrong date; they are why `period_end` is late in 99 cells.

## 3. Back-test, origins 2018-01-10 to 2026-10-10

<!-- table run -->
| What | Value |
|---|---|
| Command | `asfiled backtest --data-through 2026-12-01` |
| Commit | d4ac06f00d297b8bbb4014f98f7c55fe91bb9559 |
| Data through | 2026-12-01 |
| Finished (UTC), seconds | 2026-12-01T23:28:58+00:00, 186 |
| Panel | db691a19196d2e81bebb1e995c0202323aec1586360b2b4442652379a4cf323b |
| Forecasts file | d8d7a77ab9828c784d70f8106b33ec223e9ba6eacf71833fd0df1da8a3ca1557 |
<!-- end -->

Headline, fixed in advance: ridge against last_year, MASE, all rows of the common sample.

<!-- table overall -->
| Sample | Model | Rows | Companies | MASE | Median scaled error | Median relative error % | Win rate | Coverage | Mean scaled width | Fallbacks | Share of the worst 1% of rows |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | last_year | 9,920 | 618 | 1.296 | 0.937 | 11.27 |  | 77.8% | 3.48 | 0 | 8.2% |
| all | growth | 9,920 | 618 | 0.863 | 0.458 | 5.63 | 68.0% | 79.1% | 2.57 | 334 | 11.5% |
| all | foster | 9,920 | 618 | 0.879 | 0.501 | 6.26 | 67.7% | 79.3% | 2.60 | 1,320 | 11.5% |
| all | ridge | 9,920 | 618 | 0.803 | 0.461 | 5.85 | 71.0% | 79.7% | 2.31 | 43 | 11.9% |
| all | trees | 9,920 | 618 | 0.785 | 0.430 | 5.37 | 71.9% | 79.3% | 2.26 | 24 | 12.3% |
| without_2020 | last_year | 8,835 | 615 | 1.235 | 0.914 | 11.09 |  | 79.5% | 3.48 | 0 | 7.5% |
| without_2020 | growth | 8,835 | 615 | 0.785 | 0.434 | 5.38 | 68.9% | 81.1% | 2.56 | 272 | 11.2% |
| without_2020 | foster | 8,835 | 615 | 0.793 | 0.472 | 5.95 | 68.8% | 81.2% | 2.59 | 1,084 | 10.7% |
| without_2020 | ridge | 8,835 | 615 | 0.728 | 0.441 | 5.66 | 71.9% | 81.6% | 2.29 | 38 | 11.0% |
| without_2020 | trees | 8,835 | 615 | 0.709 | 0.409 | 5.17 | 72.8% | 81.3% | 2.25 | 24 | 11.4% |
<!-- end -->

<!-- table difference -->
| Scaled error of last_year minus that of the model (above 0: model better) | Point | 95% interval, two-way | 95% interval, blocks of 4 |
|---|---|---|---|
| ridge | 0.493 | 0.435 to 0.553 | 0.407 to 0.586 |
| trees | 0.511 | 0.451 to 0.574 | 0.425 to 0.607 |
| foster | 0.418 | 0.352 to 0.485 | 0.319 to 0.526 |
| growth | 0.434 | 0.368 to 0.499 | 0.345 to 0.528 |
<!-- end -->

Interval coverage, with the same two-way bootstrap:

<!-- table coverage -->
| Model | Rows | Coverage (nominal 80%) | 95% interval | Mean scaled width |
|---|---|---|---|---|
| last_year | 9,920 | 77.8% | 74.5% to 81.0% | 3.48 |
| growth | 9,920 | 79.1% | 75.3% to 82.8% | 2.57 |
| foster | 9,920 | 79.3% | 75.5% to 82.8% | 2.60 |
| ridge | 9,920 | 79.7% | 76.0% to 83.1% | 2.31 |
| trees | 9,920 | 79.3% | 75.5% to 82.9% | 2.26 |
<!-- end -->

By sector. Many utilities are not in the cohorts, because they use other revenue tags (SPEC 6).

<!-- table sector -->
| sector | Rows | Companies | MASE last_year | MASE growth | MASE foster | MASE ridge | MASE trees | Coverage last_year | Coverage ridge |
|---|---|---|---|---|---|---|---|---|---|
| health | 1,148 | 86 | 1.265 | 0.860 | 0.827 | 0.773 | 0.767 | 78.7% | 79.6% |
| manufacturing_durable | 1,723 | 92 | 1.235 | 0.854 | 0.870 | 0.758 | 0.759 | 77.4% | 79.6% |
| manufacturing_nondurable | 1,085 | 67 | 1.273 | 0.976 | 0.973 | 0.869 | 0.855 | 74.4% | 76.1% |
| mining_construction | 657 | 39 | 1.328 | 0.973 | 0.979 | 0.857 | 0.840 | 75.3% | 76.0% |
| services_other | 1,442 | 84 | 1.388 | 0.856 | 0.892 | 0.827 | 0.808 | 80.1% | 81.3% |
| technology | 1,714 | 117 | 1.352 | 0.720 | 0.758 | 0.726 | 0.681 | 78.2% | 82.3% |
| trade | 1,159 | 71 | 1.262 | 0.899 | 0.933 | 0.861 | 0.841 | 79.1% | 79.8% |
| transport_utilities | 992 | 71 | 1.253 | 0.896 | 0.909 | 0.843 | 0.822 | 77.6% | 79.5% |
<!-- end -->

By size group:

<!-- table size -->
| size_group | Rows | Companies | MASE last_year | MASE growth | MASE foster | MASE ridge | MASE trees | Coverage last_year | Coverage ridge |
|---|---|---|---|---|---|---|---|---|---|
| large | 3,338 | 200 | 1.293 | 0.823 | 0.836 | 0.773 | 0.756 | 78.8% | 81.6% |
| mid | 3,337 | 250 | 1.281 | 0.847 | 0.862 | 0.779 | 0.762 | 78.3% | 79.8% |
| small | 3,245 | 273 | 1.315 | 0.920 | 0.939 | 0.861 | 0.840 | 76.4% | 77.6% |
<!-- end -->

By calendar year of the origin:

<!-- table year -->
| year | Rows | Companies | MASE last_year | MASE growth | MASE foster | MASE ridge | MASE trees | Coverage last_year | Coverage ridge |
|---|---|---|---|---|---|---|---|---|---|
| 2018 | 1,099 | 328 | 1.435 | 0.878 | 0.898 | 0.818 | 0.801 | 81.2% | 79.7% |
| 2019 | 1,039 | 347 | 1.218 | 0.876 | 0.878 | 0.807 | 0.798 | 75.6% | 78.3% |
| 2020 | 1,085 | 389 | 1.797 | 1.493 | 1.574 | 1.415 | 1.409 | 64.5% | 64.3% |
| 2021 | 1,121 | 334 | 1.697 | 1.295 | 1.210 | 1.086 | 1.094 | 72.6% | 75.6% |
| 2022 | 1,139 | 335 | 1.440 | 0.757 | 0.749 | 0.736 | 0.691 | 89.7% | 93.0% |
| 2023 | 1,135 | 346 | 1.031 | 0.657 | 0.671 | 0.582 | 0.570 | 77.4% | 87.4% |
| 2024 | 1,127 | 319 | 0.840 | 0.532 | 0.563 | 0.514 | 0.480 | 84.9% | 85.9% |
| 2025 | 1,097 | 311 | 0.904 | 0.520 | 0.585 | 0.534 | 0.506 | 80.9% | 79.1% |
| 2026 | 1,078 | 320 | 1.314 | 0.773 | 0.799 | 0.757 | 0.739 | 73.0% | 72.6% |
<!-- end -->

Rows lost on the way to the common sample, and rows without an outcome:

<!-- table samples -->
| Model | Panel rows | No forecast | No outcome | Scorable | Common sample |
|---|---|---|---|---|---|
| last_year | 10,165 | 0 | 245 | 9,920 | 9,920 |
| growth | 10,165 | 0 | 245 | 9,920 | 9,920 |
| foster | 10,165 | 0 | 245 | 9,920 | 9,920 |
| ridge | 10,165 | 0 | 245 | 9,920 | 9,920 |
| trees | 10,165 | 0 | 245 | 9,920 | 9,920 |
<!-- end -->

<!-- table no_outcome -->
| Reason for no outcome | Rows |
|---|---|
| late | 1 |
| no_later_filing | 178 |
| no_number | 15 |
| nonpositive | 5 |
| refused | 46 |
<!-- end -->

Only one comparison is the headline. Everything else is description; no sector, size or year is called better or worse than another on the strength of these tables.

## 4. Live quarters

Nothing is published yet. The early lock, information date 2026-12-10, was missed on 2026-12-13: the back-test with data through 2026-12-10 failed WF-8, and no other date replaces it (SPEC EL-7; [../LOG.md](../LOG.md) 2026-12-13). The files of that back-test are kept in `reports/backtest_2026-12-10/`. The next lock, and the only one planned, is `lock-2027-01`, information date 2027-01-10 ([LOCK-CHECKLIST.md](LOCK-CHECKLIST.md)); its scores follow on 2027-03-20 and 2027-04-17.

## 5. Added after pre-registration

`mlp`, a small feed-forward network fitted with PyTorch, was added on 2026-12-06, after the tables of section 3 had been read. It is exploratory. It is not one of the five models of [rules/PREREG.md](rules/PREREG.md), not in the tables of section 3, not in the headline and not in a lock. Its settings, its sample and the one comparison named in advance, the network against ridge, were committed in [EXPLORATORY.md](EXPLORATORY.md) (6bfc29a, with the tests in 71110ce) before its first run on real data; none of these was changed after its result was read. Because the settings were chosen after the results of section 3 were known, the numbers below are description, not a test fixed in advance.

The network uses the panel, features, targets, origins, training rows and label dates of the five models, and their interval method: 80% split conformal intervals, here from the network's own residuals (`exploratory.add_intervals`, EXPLORATORY 2). The five are printed next to it on the same rows; their lines equal those of section 3 (test EX-T7). The network and its tests came from one session, and the tests were changed after a scratch copy of the module had been read and mistakes planted in it (71110ce); EX-T7 recomputes the network's lines with the module's own `summary_tables`, and only the five models' lines are checked against a file made before the network existed, `reports/backtest_overall.csv`.

The run table names the platform of the run (`run.platform`). There the command ran twice with the same bytes (LOG 2026-12-06), and EX-T7 recomputes every table exactly. On a platform with another `system`, `machine` or `numpy`, EX-T7 lets the four bootstrap bounds of each comparison differ by up to 1e-9 of the larger magnitude, because their last bits depend on the BLAS library and the CPU (EXPLORATORY 4 and 5, since 5bbca36).

<!-- table exploratory_run -->
| What | Value |
|---|---|
| Command | `scripts/exploratory_torch.py --data-through 2026-12-01` |
| Commit | 46cb97e88d61c75d08683b004e053c38421974b7 |
| Data through | 2026-12-01 |
| Finished (UTC), seconds | 2026-12-07T04:02:50+00:00, 27 |
| Panel | db691a19196d2e81bebb1e995c0202323aec1586360b2b4442652379a4cf323b |
| Pre-registered forecasts read | d8d7a77ab9828c784d70f8106b33ec223e9ba6eacf71833fd0df1da8a3ca1557 |
| Forecasts of the network | 00c1ddbe6af49a52dd8fa2ad6e3a1b8c38e294a901b393677bfd4710f0af0b17 |
| Platform (`run.platform`) | system macOS-26.2-arm64-arm-64bit-Mach-O, machine arm64, python 3.13.18, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.9.1, OMP_NUM_THREADS 1 |
| torch | 2.15.0 |
<!-- end -->

<!-- table exploratory_overall -->
| Sample | Model | Rows | Companies | MASE | Median scaled error | Median relative error % | Win rate | Coverage | Mean scaled width | Fallbacks |
|---|---|---|---|---|---|---|---|---|---|---|
| all | last_year | 9,920 | 618 | 1.296 | 0.937 | 11.27 |  | 77.8% | 3.48 | 0 |
| all | growth | 9,920 | 618 | 0.863 | 0.458 | 5.63 | 68.0% | 79.1% | 2.57 | 334 |
| all | foster | 9,920 | 618 | 0.879 | 0.501 | 6.26 | 67.7% | 79.3% | 2.60 | 1,320 |
| all | ridge | 9,920 | 618 | 0.803 | 0.461 | 5.85 | 71.0% | 79.7% | 2.31 | 43 |
| all | trees | 9,920 | 618 | 0.785 | 0.430 | 5.37 | 71.9% | 79.3% | 2.26 | 24 |
| all | mlp | 9,920 | 618 | 0.811 | 0.468 | 5.80 | 69.5% | 79.9% | 2.39 | 34 |
| without_2020 | last_year | 8,835 | 615 | 1.235 | 0.914 | 11.09 |  | 79.5% | 3.48 | 0 |
| without_2020 | growth | 8,835 | 615 | 0.785 | 0.434 | 5.38 | 68.9% | 81.1% | 2.56 | 272 |
| without_2020 | foster | 8,835 | 615 | 0.793 | 0.472 | 5.95 | 68.8% | 81.2% | 2.59 | 1,084 |
| without_2020 | ridge | 8,835 | 615 | 0.728 | 0.441 | 5.66 | 71.9% | 81.6% | 2.29 | 38 |
| without_2020 | trees | 8,835 | 615 | 0.709 | 0.409 | 5.17 | 72.8% | 81.3% | 2.25 | 24 |
| without_2020 | mlp | 8,835 | 615 | 0.737 | 0.443 | 5.58 | 70.2% | 81.7% | 2.38 | 30 |
<!-- end -->

<!-- table exploratory_comparison -->
| Scaled error of the model minus that of mlp (above 0: mlp better) | Point | 95% interval, two-way | 95% interval, blocks of 4 |
|---|---|---|---|
| ridge | -0.007 | -0.020 to 0.005 | -0.022 to 0.006 |
| last_year | 0.485 | 0.427 to 0.546 | 0.403 to 0.577 |
<!-- end -->

Interval coverage of the network, with the same two-way bootstrap:

<!-- table exploratory_coverage -->
| Model | Rows | Coverage (nominal 80%) | 95% interval | Mean scaled width |
|---|---|---|---|---|
| mlp | 9,920 | 79.9% | 76.3% to 83.2% | 2.39 |
<!-- end -->
