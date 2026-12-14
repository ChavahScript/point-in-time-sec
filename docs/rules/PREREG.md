# Rules for the back-test and for both locks

Written on 2026-12-01, before any back-test on real data has run. No forecast, error or score on real data was computed before this file was committed (check BK-T4 compares the order of the commits). The rules are those of [SPEC.md](../SPEC.md), sections 16 and 18 to 27; where this file is more exact, it says so.

After its first commit this file is not edited. A change is a new dated section at the end, with the reason, and a result made under the old rule stays in `reports/`.

- Code at the time of writing: commit 8c6d52407d924d76e1c1646c7bd9319020bb299e. Every run writes the commit it ran at into `reports/backtest_run.json` or `manifest.json`. A later change of the code that changes a forecast needs a dated section here.
- Information dates: 2026-12-10 and 2027-01-10.

## 1. Companies

Cohort dates: 30 September of 2014 to 2026 (13 cohorts). The cohort in force at an origin is the latest one on or before it. Everything is evaluated with facts known at the cohort date S.

A company is eligible if:

| ID | Rule |
|---|---|
| CO-1 | a 10-K became known in the 15 months up to S |
| CO-2 | non-financial US filer (load filter) |
| CO-3 | no refusal code for revenue in the last 12 fiscal quarters |
| CO-4 | 12 consecutive discrete revenue quarters are known at S, and the last one ends no more than 150 days before S |
| CO-5 | revenue over the last four of those quarters is at least 100,000,000 dollars, and all 12 quarters are above zero |
| CO-6 | `nciks` is 1 in the latest 10-K known at S |

Selection: the first 300 eligible companies (all, if fewer) in ascending order of the hexadecimal SHA-256 of `{cik padded to 10 digits}:as-filed-cohort-v1`. Sector by SIC code and size group by terciles of the last-four-quarter revenue, as in SPEC 18.

## 2. Origins

| Use | Origins | Count |
|---|---|---|
| panel rows | 10 January, April, July and October, 2014-10-10 to 2026-10-10 | 49 |
| burn-in forecasts, only for intervals | 2016-01-10 to 2017-10-10 | 8 |
| scored back-test | 2018-01-10 to 2026-10-10 | 36 |
| like-for-like lock | 2027-01-10 | 1 |
| early lock, an extra origin, not one of the back-test origins | 2026-12-10 | 1 |

A row or forecast of the extra origin never enters training, tuning, calibration or a back-test table (WF-7).

The end of the data is D of `backtest --data-through D`. A label that became known after D does not exist for that run. The first run on real data keeps its files in `reports/`; a run with a later D writes into `reports/backtest_{D}/` and must give the same forecasts for the same origins (WF-8).

## 3. Rows

At an origin T, a company of the cohort in force has a row if:

1. L is the latest quarter end with a known, non-null discrete revenue at T, and the 12 quarters that end at L are all known.
2. The target is the fiscal quarter that ends three months after L.
3. The target quarter end lies between T minus 75 days and T plus 55 days.
4. The scale exists: the mean of |y_t - y_(t-4)| over the last 16 seasonal differences (at least 8) of the unbroken run of quarters that ends at L, above 0.001 times the mean of |y| over that run.

More exact than SPEC 19, decided here: a company is also without a row (reason `nonpositive`) if the sum of its last four or of its four quarters before is zero or negative, because f5 and f9 do not exist then. f6 and f7 are missing if y1 is zero or negative; f8 is missing if y1 or y5 is.

Reasons for no row, in the order they are tested: `refused_calendar`, `no_revenue`, `missing_lags`, `stale`, `too_far`, `no_scale`, `nonpositive`. Counts per origin: `reports/panel_counts.csv`.

Features, with y1 the last known quarter, d_k = y_k - y_(k+4) and s the scale:

| Feature | Formula |
|---|---|
| f1 to f4 | d_1/s to d_4/s |
| f5 | (y1+y2+y3+y4 - y5-y6-y7-y8) / (y5+y6+y7+y8) |
| f6, f7 | change of receivables, of inventory, between one year before L and L, divided by y1 |
| f8 | operating margin of the quarter ending at L minus that of the quarter one year before |
| f9 | log10(y1+y2+y3+y4) |
| f10 | days from L to the day the revenue number at L was first known |
| f11 to f18 | sector, one column each |
| f19 to f22 | fiscal quarter of the target, one column each |
| f23 to f25 | 1 if f6, f7, f8 is missing (ridge only) |

f1 to f8 are clipped to [-5, 5]. A missing number is NaN for the trees and 0 for ridge. If a column holds no number at all in a fitting set of the trees, it is 0 there. Every number comes from `core.as_of` and `core.quarters` with t = T.

Label: the target quarter's discrete revenue when it first became known; `label_known` is that day. Labels are never updated by restatements. A label at or below zero is not used. Reasons for no label: `refused`, `not_fetched`, `no_later_filing`, `late`, `no_number`, `nonpositive`, `known_before`.

More exact than SPEC 19, decided here:

- `no_number`: a later filing covers the target quarter and has no revenue number for it.
- `known_before`: the quarter had a value on an earlier day, the store refused it at T, so its first value is not later than T. The row stays and is never scored or trained on.
- `not_fetched`: the company is not in the cohort 2026-09-30, the data reach past 2026-09-30, the target quarter end plus 90 days is after 2026-09-30, and no filing of the company after 2026-09-30 is stored.
- `late` is also the reason of a label that became known after D.

Training target: z = (label - y4) / s, clipped to [-5, 5] in training only.

## 4. Models

| Model | Forecast |
|---|---|
| `last_year` | y4, the same fiscal quarter one year before the target |
| `growth` | y4 times y1/y5, limited to [0.5, 2.0]; y4 if y5 is zero or negative |
| `foster` | y4 + phi (y1 - y5) + delta, least squares on the last 20 quarters, at least 10 pairs, phi limited to [-0.9, 0.9] |
| `ridge` | y4 + s times the ridge forecast of z; alpha in {0.1, 1, 10, 100, 1000}; columns standardised; intercept not penalised |
| `trees` | y4 + s times the forecast of scikit-learn `HistGradientBoostingRegressor(loss="absolute_error", max_iter=200, min_samples_leaf=50, l2_regularization=1.0, early_stopping=False, random_state=0)`; `max_leaf_nodes` in {7, 15, 31}, `learning_rate` in {0.05, 0.10}; one thread |

A forecast below zero becomes zero. The primary model is `ridge` and the baseline is `last_year`. Both were chosen on 2026-11-30, before any data was loaded. No model is added. All five are always printed.

## 5. Walk-forward

For each origin T:

1. R(T) is the set of grid rows with origin before T and a label known on or before T.
2. Fewer than 500 rows: no forecast of `ridge` and `trees` at T.
3. V is the last 4 origins in R(T), v the first of them. Every grid point is fitted on the rows of R(T) with origin before v and a label known on or before v, and scored by the mean of |z_hat - z| on the rows of V, z not clipped. The smallest wins; a tie goes to the stronger setting (larger alpha; fewer leaves, then the smaller rate). With fewer than 300 fitting rows: alpha = 10, 7 leaves, rate 0.05.
4. Refit on all of R(T) and forecast the rows of T.

## 6. Intervals

80% split conformal intervals on scaled residuals r = (label - forecast) / s of the same model, pooled over companies, from the forecasts at the 8 grid origins before T whose label was known on or before T. Ranks floor(0.10 (n+1)) and ceil(0.90 (n+1)), computed exactly. Fewer than 200 residuals: no interval. Lower end not below zero. Coverage is measured and never claimed; nothing is rescaled after the fact.

## 7. Measures

- Scaled error |actual - forecast| / s. MASE is its mean. Also: median scaled error; median relative error in percent of the same quarter last year (rows where that is above zero; their number is printed); win rate against `last_year`, a tie counts one half; coverage and mean width of the intervals.
- Common sample: rows where all five models have a forecast and a label exists. What each model loses is printed.
- Headline: `ridge` against `last_year`, MASE, all rows of the common sample. Everything else is description: sector, size group, calendar year of the origin, and all rows without the origins of 2020. A group under 30 rows shows its count only.
- Uncertainty: bootstrap over origins and companies (SPEC 26), 2,000 draws, seed 20270110, PCG64, percentiles 2.5 and 97.5, on the difference (scaled error of `last_year` minus that of the model). Sensitivity: the same with blocks of four consecutive origins; the blocks do not overlap, start at the first origin, and the last one may be shorter. Coverage gets the same bootstrap.
- A live quarter: companies only, labelled "company sampling only; a shared shock of that quarter is not covered".
- A disappointing result is printed as it is. The start year, the sample, the metric and the models are not changed afterwards.

## 8. Locks

| | Early lock | Like-for-like lock |
|---|---|---|
| Tag | `lock-2026-12` | `lock-2027-01` |
| Inputs | everything known by the end of 2026-12-10 | everything known by the end of 2027-01-10 |
| Cohort | 2026-09-30 | 2026-09-30 |
| Data | quarter files to 2026q3 and the API filings accepted from 2026-10-01 | the same, through 2027-01-10 |
| Training origins | grid origins to 2026-10-10 | grid origins to 2026-10-10 |
| Tuning origins | 2026-01-10 to 2026-10-10, if each has a label by then | the last 4 that have a label by then |
| Calibration origins | 2025-01-10 to 2026-10-10 | 2025-01-10 to 2026-10-10 |
| Published by | 2026-12-13 23:59 New York | 2027-01-18 23:59 New York |
| Scores | 2027-03-20 and 2027-04-17 | 2027-03-20 and 2027-04-17 |

A missed early lock is not replaced. A missed January lock is followed by one on 2027-04-10, which needs a dated section here. No lock is made while a leak test (P10, P11, WF-1 to WF-8) fails. An error found after publication gets an erratum release; both are scored.

Exclusions, with the time of the check as the limit; the check runs again within two hours before publication:

| Reason | Rule |
|---|---|
| `already_reported_filing` | a 10-Q or 10-K (amendments and transition reports too) whose period, rounded to a month end, is the target quarter end or later was accepted before publication |
| `already_reported_8k` | an 8-K (or 8-K/A) with item 2.02 was accepted after the target quarter end and before publication |
| `no_panel_row` | no row at the date of the lock (section 3) |

Listed, not excluded: `note_701_801` (items 7.01 or 8.01 without 2.02, accepted after L) and `note_202_before_end` (item 2.02 accepted after L, on or before the target quarter end, and after the first filing that covers L).

The two locks forecast the same quarter of most companies. They are scored in two tables, never pooled with each other or with the back-test; the number of (company, target) pairs in both is printed. The early lock lies two months after a back-test origin and one month before the next, so the accuracy and coverage of the back-test are no promise for it.

## 9. Files

`reports/backtest_forecasts.csv`: one line per scored origin, company and model, with data_through, origin, cik, model, target_end, sector, size_group, forecast, lo80, hi80, width, setting, n_train, fallbacks, n_residuals, scale, last_year, actual, label_known, no_outcome. `reports/backtest_burn_in.csv`: the same for the burn-in. All other `reports/backtest_*.csv` are computed from the first file alone.

A release holds `forecasts.csv` (info_date, cik, name, sector, size_group, last_known_quarter_end, target_quarter_end, target_fy, target_fq, model, point_usd, lo80_usd, hi80_usd, scale_usd, last_year_usd, n_train, setting), `cohort_2026-09-30.csv`, `exclusions.csv` (cik, name, reason, accession, accepted_new_york), `prereg.md` (a copy of this file), `backtest.csv`, `manifest.json` and `SHA256SUMS`.

Two runs give the same bytes of the forecasts and tables. The manifest and `backtest_run.json` also hold times and commands.

## 10. WF-8 between two platforms (2026-12-13)

Added on 2026-12-13. Sections 1 to 9 are not edited.

The rule, copied word for word from SPEC section 32, no. 33: "`forecast`, `lo80`, `hi80` and `width` of `ridge` lines may differ by up to 1e-9 of the larger magnitude; every other model and field exact; one platform, or one not recorded, exact". WF-8 (SPEC 23) says when, also word for word: "if the `platform` that the two runs record in their `backtest_run.json` differs in `system`, `machine` or `numpy`, the `forecast`, `lo80`, `hi80` and `width` of a `ridge` line may each differ by up to 1e-9 of the larger magnitude. Every other model and every other field stays exact, and everything stays exact when both runs record the same platform or either records none."

WF-8 in sections 2 and 8 is read with this rule: the same forecasts for the same origins in section 2, and WF-8 among the leak tests of section 8. "Two runs give the same bytes" in section 9 means two runs on one platform.

The reason. Decided by the owner on 2026-12-13, after the back-test with data through 2026-12-10 failed WF-8 by at most 5.08e-14 relative after an update of macOS from 26.2 to 27.2.1, and before any data of 2027 exists. The first run on real data (data through 2026-12-01, in `reports/`) recorded macOS 26.2, the run with data through 2026-12-10 macOS 27.2.1; both recorded arm64, Python 3.13.18 and numpy 2.5.5. `uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10` at c48e6e3 found 1,791 problems in the burn-in and 5,031 in the forecasts. Each was a `forecast`, `lo80`, `hi80` or `width` of a `ridge` line, at most 1.66e-14 and 5.08e-14 relative; `last_year`, `growth`, `foster` and `trees` were equal in every line. The same code, `uv.lock` and inputs give the same differences on macOS 27.2.1. Ridge solves a linear system, and numpy's BLAS and LAPACK here are Apple's Accelerate, which comes with macOS. 1e-9 is the bound that EX-T7 allows for bootstrap bounds for the same kind of cause; a ridge value off by 1e-6 relative still fails (WF-T7). Commands and counts: SPEC 32 no. 33 and LOG.md of 2026-12-13.

What this section does not change:

- It does not undo the missed early lock. The early lock was missed on 2026-12-13, because WF-8 failed; by SPEC EL-7 no other date replaces it. `lock-2026-12` is not made. The next lock is `lock-2027-01` (section 8).
- It changes no forecast, interval or setting. It changes what `scripts/compare_backtests.py` counts as the same (69b4f67), not the code that makes the forecasts.
- The failed run stays in `reports/backtest_2026-12-10/`, as committed in c48e6e3 (line 5 of this file: a result made under the old rule stays in `reports/`).
