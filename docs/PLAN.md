# PLAN: As-Filed

Version 1.3, 2026-12-01. Requirements: [SPEC.md](SPEC.md). Tests: [TESTING.md](TESTING.md). Dates are New York dates. A box is ticked in the commit that contains the proof, never before. CI on GitHub ran on every push and was green each time; the last run before the review of claims, 46784256677 on 3471438, passed 1,296 tests with 14 deselected and no skip. A marker in `tests/done.txt` means that the step's tests pass; `m3_7`, `m3_8` and `m3_9` are there because their tests pass on fixtures and on the rehearsal of 2026-11-30, while steps 3.7 to 3.9 stay open until their other conditions hold.

## 1. Overview

| Milestone | Result | State |
|---|---|---|
| M2 Store, tests, CI | a store that answers as-of questions at day level, checked against an oracle and golden values, with a leak table | done on 2026-12-01; CI green on GitHub (run 46784256677) |
| M3 Forecasts and two locks | back-test of five models, forecasts published before results, information dates 2026-12-10 and 2027-01-10 | back-test done (data through 2026-12-01); early lock missed on 2026-12-13 (WF-8 failed, EL-7); lock of 2027-01-10 open |
| M4 README, mismatch page, scores | every number reproducible, scores of the lock of 2027-01-10 (the early lock was missed, 3.9) | README and mismatch page done; scores open |
| M1 Workbook (later) | three-statement model and DCF, built by a script with live formulas | not started |
| Page (later) | one Tableau Public page | not started |

Step numbers are kept because tests cite them as markers (`m2_3` is step 2.3). M1 keeps its number and comes last.

Order rule: inside a milestone a step starts when the steps it uses are done. Steps that share no file may run in parallel. The SQL (2.3, 2.6, 2.9) and the oracle (2.4 and its quarters) are built in parallel and separately (OR-4).

Fixed dates, from SPEC 27: information dates 2026-12-10 and 2027-01-10; publication limits 2026-12-13 23:59 and 2027-01-18 23:59; scores 2027-03-20 and 2027-04-17. The early lock of 2026-12-10 was missed on 2026-12-13 (WF-8 failed, EL-7); the next lock, and the only one planned, is 2027-01-10.

## 2. Before the first step

- [x] At least 20 GB of free disk for the full history (10 GB to start): `df -h /System/Volumes/Data`
- [x] PostgreSQL 16 on port 5433 (SPEC 3.1): `select version()` prints 16.x
- [x] `uv run --no-project --python 3.13 python -V` prints 3.13.x
- [x] `.env` made from `.env.example` by the repository owner, with a contact in `SEC_USER_AGENT`. Only the network steps wait for it (EN-3)
- [x] CI green on GitHub after the first push: runs 46745338720, 46748322136, 46749910785 and 46751439826 on early commits, and 46784256677 on 3471438 (1,296 passed, 14 deselected, 376 s)

## 3. M1 Workbook (later)

Not needed by M2 to M4. SPEC 28.

- [ ] 1.1 Company chosen by the rule of SPEC 28.1, with the evidence in LOG.md. Linter and its tests (`m1_1`)
- [ ] 1.2 Inputs with one filing link per number (`reference/workbook_inputs.csv`), X9 = 0
- [ ] 1.3 `workbook build` writes history and checks with live formulas; X1 to X4 and X6 to X8 show 0 after recalculation in a named program
- [ ] 1.4 Drivers, schedules, forecast; X5 and X13 show 0
- [ ] 1.5 DCF, sensitivity, Compare; X10 to X12 show 0 and X14 gives the toy answer
- [ ] 1.6 Ten cells recomputed separately (SPEC 28.6); differences and causes listed
- [ ] 1.7 Slides (SPEC 28.8)

Stop line: a three-statement model and DCF with live formulas, one filing link per input and checks at zero in a named program. Nothing is said about a check by a person.

## 4. M2 Store, tests, CI

- [x] 2.1 Scaffold, schema, command line, CI, downloader, loader, toy fixtures. Done when: `m2_1` passes locally and in CI; with `SEC_USER_AGENT` also `fetch days` and the fixture `fsds_2009q2`
- [x] 2.2 Real files: 2009q2, then 2025q2, 2025q3, 2026q2 and 2026q3. Done when: `m2_2` passes, counts as in SPEC 15, CK-1 printed for the two pairs, projected database size in LOG.md
- [x] 2.3 `as_of.sql`: known-at rule, versions, `as_of`. Done when: `m2_3` passes
- [x] 2.4 `oracle.py`, written separately from the SQL. Done when: `m2_4` passes; SQL and oracle agree on every fixture, and the first disagreements with their causes are in LOG.md
- [x] 2.5 Property tests P1 to P7 and the first mutation drill. Done when: `m2_5` passes, the generator counts are in LOG.md, MU1, MU2, MU3, MU5 and MU7 are caught
- [x] 2.6 `quarters.sql`, `ttm.sql`, P8 and P9. Done when: `m2_6` passes with the Microsoft, Adobe and toy tables; MU4, MU9 and MU10 are caught. If QT-9 cannot be made to work, leave it out, mark QT-T12 as not done for 2020 Q4, and say so in README and SPEC 32; QT-8 must be there
- [x] 2.7 Full history 2011q1 to 2026q3, one zip at a time; 13 cohorts; CK-1 to CK-8. Done when: `m2_7` passes, reports exist, CK-3 is 50 of 50 or the day-level wording stays and the cause is logged
- [x] 2.8 Golden file: 20 company-quarters transcribed from the filing documents in a separate pass that does not see the store's answers (TESTING section 7), committed before GD-T1 runs. Done when: `m2_8` passes, or every miss has a written cause
- [x] 2.9 `leak.sql`. Done when: `m2_9` passes and `reports/leak.csv` exists
- [x] 2.10 End-to-end and full-store tests (FS-T1, FS-T2, FS-T3, FS-T5), README results for M2, run from a fresh clone. Done when: `m2_10` passes and `reports/full_store.csv` exists

Stop line: a public store with green CI that answers as-of questions at day level, agrees with a separate Python implementation on [X] keys, matches [X] of 60 golden values, and has a leak table. No statement about forecasting is true yet.

## 5. M3 Forecasts and two locks

Two locks were planned. The early lock (3.9) was missed on 2026-12-13: the back-test with data through 2026-12-10 failed WF-8, so no lock was made, and no other date replaces it (SPEC EL-7, GN5; LOG 2026-12-13; section 11). The next lock, and the only one planned, is 3.10, information date 2027-01-10.

- [x] 3.1 `docs/rules/PREREG.md` from SPEC 18 to 27, for the back-test and both locks. Done when: committed before any back-test on real data has run (BK-T4); pushing is the repository owner's act
- [x] 3.2 `rules.py`. Done when: `m3_2` passes
- [x] 3.3 `scorecard.py`. Done when: `m3_3` passes
- [x] 3.4 `bootstrap.py`. Done when: `m3_4` passes, BS-T5 included; MU8 is caught
- [x] 3.5 `ridge.py`. Done when: `m3_5` passes
- [x] 3.6 Panel and harness; P10 and P11. Done when: `m3_6` passes, the planted leaks PL-T1 and PL-T2 and MU11 are caught
- [ ] 3.7 Newest quarter: API loader, filings from 2026-10-01 through 2026-12-10. (Through 2026-12-01 done: 272 filings, 14 decided on the manual list, CK-10 0 missing.) Done when: `m3_7` passes and the manual list is empty or decided. It comes before the back-test, because the origin 2026-10-10 and its labels need these filings
- [ ] 3.8 Back-test with data through 2026-12-10, run once, repeated once for the hash. (First run with data through 2026-12-01 done and repeated, 11 of 11 hashes equal. The run with data through 2026-12-10 was made on 2026-12-13 and repeated, 11 of 11 hashes equal, and failed WF-8 against the first run; its files are kept in `reports/backtest_2026-12-10/` (LOG 2026-12-13).) Done when: `m3_8` passes and `reports/backtest_*.csv` exist
- [ ] 3.9 Early lock `lock-2026-12`, information date 2026-12-10 (SPEC 27.7). Missed on 2026-12-13, so this box stays open: the back-test with data through 2026-12-10 failed WF-8, no lock was made, and no other date replaces it (EL-7; LOG 2026-12-13; section 11). SPEC 32 no. 33 and PREREG 10, added afterwards, do not undo the miss. (Prepared: [LOCK-CHECKLIST.md](LOCK-CHECKLIST.md), rehearsal on 2026-11-30.) Done when: `m3_9` passes, the release is published by 2026-12-13 23:59 and verified, output saved in `reports/lock-2026-12.json`
- [ ] 3.10 Like-for-like lock `lock-2027-01`, information date 2027-01-10: steps 3.7 and 3.8 again with data through 2027-01-10 (WF-8), then the lock. Done when: published by 2027-01-17 (hard stop 2027-01-18 23:59) and verified, output saved in `reports/lock-2027-01.json`

Stop line after 3.9: five models were back-tested on what was known at 36 origins, with the rules written down first, and forecasts of the next unreported quarter for [X] companies were published on GitHub before the companies reported. This extra origin is reported on its own line. Accuracy of the live quarter is unknown until March 2027. Not reached: 3.9 was missed on 2026-12-13.

Stop line after 3.10: five models were back-tested on what was known at 36 origins, with the rules written down first, and forecasts of the next unreported quarter for [X] companies, at a date that is like the back-test origins, were published on GitHub before the companies reported. With the early lock missed (3.9), this is the one lock. Accuracy of the live quarter is unknown until March 2027.

## 6. M4 README, mismatch page, scores

- [x] 4.1 `export tableau`: three CSV files, checked against `reports/`
- [ ] 4.2 Tableau page (later; needs a person's account). SPEC 29
- [x] 4.3 `docs/what-does-not-tie.md`: every mismatch class (golden, feed 2, identity, quarters, refused companies), counts from `reports/`, one accession number each; README tables filled
- [ ] 4.4 Quick start followed on a clean machine or in a new user account (followed twice on 2026-12-01 in a new clone with a new cluster, at 603e6d7 and at 3471438, same machine and account: it worked; LOG); what stopped it is fixed and in LOG.md
- [ ] 4.5 Scores on 2027-03-20 and 2027-04-17, one table per lock, one page on the biggest miss

Stop line: every number in README equals a number in `reports/`. After 4.5: the live scores, good or bad.

## 7. Order and what can run in parallel

| Group | Steps | Waits for |
|---|---|---|
| A | 2.1 without network | nothing |
| B | 2.3, 2.4, tests of 2.3 to 2.6 (each separately) | the published interfaces of SPEC 5 to 12 |
| C | 3.2, 3.3, 3.4, 3.5 (pure functions) | nothing but 2.1 |
| D | 2.5, 2.6, 2.9 on toy fixtures | B |
| E | 2.2, 2.7, 2.8, 3.7 | `SEC_USER_AGENT` |
| F | 3.1, 3.6 on toy and synthetic panels | C, D |
| G | 3.8, 3.9 | E, F; 3.8 not before 2026-12-11 for the headline run |

## 8. Go or no-go tests

| ID | Test | If it fails |
|---|---|---|
| GN2 | 2009q2 counts match; the four recent quarters load; CK-1 shows no drop above 10% between 2025 and 2026 | SEC refuses the client: stop, find the cause, never route around it. Counts dropped: list the quarters and fill them through the API loader, or start the sample earlier |
| GN3 | P1 to P5 green on toy fixtures | drop `operating_cash_flow` and `capex` (no year-to-date items), keep P1 to P3 |
| GN4 | M2 steps 2.1 to 2.7 done when the newest quarter is to be fetched for a lock | cut list items 1 to 5 at once; forecasts without trees; otherwise no lock at that date |
| GN5 | P10, P11, WF-1 to WF-8 green; two runs give one hash; PREREG older than the first back-test | no lock. Never lock with a failing leak test |

A missed lock costs one date, not the project. The back-test is still true. A missed early lock is not replaced by another date (EL-7); a missed January lock moves to the information date 2027-04-10.

## 9. What to cut, in this order

1. Two of the three Tableau exports (keep errors by sector).
2. Boosted trees. Keep ridge. (WF-6 then says four models.)
3. Load window 2011: start at 2012q1 (cohorts then start 2015-09-30, panel rows 2015-10-10).
4. Second feed sample: 2,000 to 500 values.
5. Sensitivity with blocks of four origins.
6. `operating_cash_flow` and `capex`.
7. History before 2015 (cohorts then start 2018-09-30, the scored back-test 2020-01-10).
8. Cohort 300 to 150.
9. The Tableau page.

Never cut: P1 to P3 and P10, the one-line rules, the rules file before the back-test, the immutable release, the golden file as a separate pass, the log.

A cut is a LOG line, a line in section 11, and an edit of SPEC section 32 and PREREG (before its commit).

## 10. Risks

| # | Risk | Sign | Answer |
|---|---|---|---|
| 1 | SQL and oracle share a mistake | golden misses | golden file from the documents; fix the specification first |
| 2 | Tests follow the code instead of the specification | a test changed together with the code it tests | TESTING section 10; tests written before the code is read |
| 3 | Disk fills | `df` under 5 GB | one zip at a time; stop rule in DL-6; projection after four quarters |
| 4 | SEC blocks the address | 403 or 429 | stop for 10 minutes or longer; never retry in a loop |
| 5 | 2026q4.zip not posted in time | no file in January | planned: the API loader is the main path for the newest quarter |
| 6 | Filing counts fell in 2025-2026 files | CK-1 | API loader for those quarters, or print the gap |
| 7 | Restatements break Q4 | CK-7 misses; many `basis_unknown` | same-vintage rule, basis rule; refuse instead of guess; print refusals by code. If more than 10% of fourth quarters are refused, say so next to every forecast table |
| 8 | Revenue tag changes in 2018; utilities use other tags | jumps exactly at a tag change; few companies in SIC 49xx | section 6 order; count (CK-5); default 3 in SPEC 32 |
| 9 | Property tests pass for the wrong reason | no mutant fails | mutation drill; generator must produce evening filings, amendments and repeats |
| 10 | Back-test peeks | scores too good; trees far better than ridge | P10, P11, planted leaks; recheck label dates |
| 11 | The extra origin leaks into another origin | grid forecasts change when it is added | WF-7, WF-T5, MU11 |
| 12 | One-line rule wins | ridge MASE above last_year | print it; no new models (MEASUREMENT section 7) |
| 13 | Intervals cover badly | coverage far from 80% | print coverage and width; do not widen after the fact |
| 14 | Immutability setting missing | `isImmutable` false | publish anyway, keep `publishedAt`, save hashes in two places, say exactly that |
| 15 | Companies report early | 8-K 2.02 before publication | exclusion rule; second run within two hours of publication |
| 16 | The early lock is hurried | a failing leak test near the limit | GN5: no lock |
| 17 | `SEC_USER_AGENT` is not set in time | no `.env` on 2026-12-11 | everything without network goes on; no early lock; January stays |
| 18 | SEC moves to semiannual reports | a final rule | scoring windows change; check before each lock |
| 19 | Wrong database | port 5432 | DSN check EN-2; never use 5432 |
| 20 | Homebrew Python used by mistake | import errors, uv warning | `uv run` only |
| 21 | Personal data in commits or pyproject | `git log --format=%ae`, `grep -n email pyproject.toml` | noreply address, `--author-from none`, check before a push |

## 11. Not done

What is out of the current scope, and to-dos that need a person. Cuts are added here with date and reason.

| Item | Why | Where |
|---|---|---|
| Workbook, its linter and slides | later milestone (2026-12-01) | M1, SPEC 28 |
| Tableau page | needs a person's Tableau Public account | 4.2, SPEC 29 |
| A check of golden rows or workbook cells by a person | nobody has done it; not claimed | TESTING 7, SPEC 28.6 |
| Opening the workbook in Microsoft Excel | no licence on the development machine | SPEC 28 |
| The 473 filings that `2016q3.zip` lacks (2026-12-01) | the API loader covers the newest quarter only; the hole is printed instead (risk 6) | CK-10, what-does-not-tie |
| Goods-only count of five quarter files (2026-12-01) | they were loaded before the count existed; loading them again is not worth 300 MB | CK-5 |
| `ProfitLoss` fallback, companies in multi-registrant filings: effect on the golden values | no golden case uses them | SPEC 32, 18 and 20 |
| `score` takes the scaled width as (hi80 - lo80) / scale, below U - L of SPEC 24 and of the back-test where the lower end was floored at 0 (review of the code, 2026-12-01; deferred 2026-12-06) | not on the lock path, but the fix changes a score computation; due with a test that fails first before the first score on 2027-03-20 | LOG 2026-12-06, `src/asfiled/score.py` |
| `lock` records when it ran, not when the submissions it read were fetched, and takes an older folder for a company missing from the newest one (review of the code, 2026-12-01; deferred 2026-12-06) | the fix is in `lock`; until then checked by hand: one folder in `submissions_folders`, fetch times in `manifest/api.csv` | LOG 2026-12-06, LOCK-CHECKLIST 4 |
| `api load` prints as undecided a filing whose decision does not settle its reason (review of the code, 2026-12-01; deferred 2026-12-06) | the fix is in `api load`, which the lock checklist runs; such a row gets `tag:NAME` or `skip` | LOG 2026-12-06, LOCK-CHECKLIST 5 |
| `check index` keeps the first copy of a day's index, also one fetched before that day's index was complete (review of the code, 2026-12-01; deferred 2026-12-06) | the fix is in `check index`, which the lock checklist runs; no cached copy is incomplete now | LOG 2026-12-06, `src/asfiled/index_check.py` |
| `test_p10_a_random_small_stores` asserted that its random store has a label known later than the next origin; on some local draws it had none, and the test failed before P10. Seed 409 was found first and left `.hypothesis/` when a replay passed with the assertion switched off. Seed 4088, how `times_ten`, found later on 2026-12-06, was the draw that `.hypothesis/` kept and replayed, so on this machine `uv run pytest -q -m m3_6` and `uv run pytest -q` of LOCK-CHECKLIST 3 failed on it. P10 and P11 held on both draws | decided by the owner on 2026-12-07: route A, by TESTING 10, in 7dc3f31. Such a draw is discarded with `hypothesis.assume` and Hypothesis draws another; P10, P11 and SPEC are unchanged, and the lock-day commands stay as they are (LOCK-CHECKLIST 3 and 5). The saved draw stays in `.hypothesis/` under the key of the old test and is no longer replayed | LOG 2026-12-06 and 2026-12-07, `tests/spec/test_m3_6.py` |
| A check of the 14 manual-list decisions by a person | nobody has done it; not claimed | `reports/api_manual.csv` |
| Timing table on an idle machine (ME17) | the machine was busy all day (load 25 to 40); FS-T5 is printed with that remark | MEASUREMENT 6 |
| Docker fallback of SPEC 3.1 | not tried | DATA section 10 |
| Labels after 2026-09-30 of companies outside the 2026-09-30 cohort | not fetched | SPEC AP-11 |
| The row of `reports/mutants.csv` in `reports/runs.csv` (2026-12-01) | it names `asfiled backtest` and an older hash: `track_runs` notes every table whose time changed during a command, and `scripts/mutation.py` does not note its runs. A fix needs a test that fails first and a new drill (578 s) | LOG, review of claims |
| Co-author line of two merge commits, e7aca51 and 7e1de0f (72daa03 and 8fcccca before 2026-12-02): git wrote their messages, so they lacked the co-author line that CLAUDE.md asked for until then (review of claims, 2026-12-01) | closed. On 2026-12-02 the messages of all commits were edited with `git filter-repo` (message text only; trees, dates and authors unchanged), and CLAUDE.md 6 now says no co-author line: `git log --format=%B \| grep -ci co-authored` gives 0 on `main` and on `origin/main` (2026-12-07). LOG records two rewrites of history: that edit, and on 2026-12-07 the owner's fold of four commits that had not been pushed | LOG 2026-12-01 (review of claims), 2026-12-02 and 2026-12-07; `docs/commit-map.csv` |
| Early lock `lock-2026-12`, information date 2026-12-10 (2026-12-13) | missed: the back-test with data through 2026-12-10 failed WF-8 (`uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10` at c48e6e3: 1,791 and 5,031 problems), so no lock was made (EL-7, GN5), and no other date replaces it. SPEC 32 no. 33 and PREREG 10, added afterwards, do not undo the miss. The next lock is 2027-01-10 | 3.9, SPEC 27.7, LOG 2026-12-13 |
