# Engineering log

Newest entry last. Dates are New York dates. Ten lines or fewer per entry. Numbers only if a command produced them; the command stands next to the number.

Template:

```
## YYYY-MM-DD subject
- Changed: what exists now that did not before
- Ran: command, result
- Findings: what was wrong, how it was found, what was changed
- Open: questions, with the section of SPEC or DATA
```

Also log, as they happen: a changed default (SPEC section 32), a CHECK that was settled and how, a reposted SEC file, a failed run, a changed expected value, a cut, an error found after publication.

## 2026-12-01 specification drafted and checked

- Changed: the specification, test list, data notes and measurement plan were drafted on 2026-11-30, then checked against primary sources and recomputed with separate throwaway code on 2026-12-01. No code, data or result exists.
- Ran (2026-11-30 and 12-01, outside this repository, code deleted): the worked examples of SPEC 7 to 13 and 16 to 28, computed twice; a synthetic load of 4.32 million rows in PostgreSQL 16.13 for the size and time estimates of SPEC 5 and 31.
- Ran today: a script over the calendar and digest vectors; the five cohort digests (SPEC 18), the golden and re-performance digests (TESTING 5 and 7), 49, 8 and 36 origins (SPEC 19) and the month-end window of 2026-12-10 (SPEC 27.7) all came out as printed.
- Findings of the check: a restated year gave a fourth quarter nobody reported (26,448 million for Microsoft's fiscal 2016) and a sold division gave negative revenue, so the basis rules QT-8 and QT-9 were added; the linear solver does not notice dependent columns, so RG-3 asks for a rank test; interval ranks computed in floating point are one too small, so IV-1 asks for exact ranks; a holiday list misses EDGAR closures, so closed days come from the daily index; the API's fiscal year end is not rounded, so AP-9 copies it; a workbook candidate (Badger Meter) failed its rule and was replaced; the newest quarter moved before the back-test.
- Changed today: early lock with information date 2026-12-10 added (SPEC 27.7, EL-1 to EL-10). Gaps it showed and that were fixed: the extra origin could have entered training, tuning and calibration of the January lock (WF-7); the end of the data was not a parameter (WF-8); AP-8 did not cover a 10-K; labels of companies that left the cohort (AP-11); filings decided after a lock (AP-12); the window of 8-K notes (27.3); one rules file for both locks (27.1).
- Changed today: golden values are transcribed from the filing documents in a separate pass; the workbook is a later milestone written by a script; everything but the network commands works without `.env` (EN-3).
- Note: while a workbook candidate was checked, one page under sec.gov/cgi-bin was opened, which robots.txt disallows. Its content is not used; DL-8 forbids it for the code.
- Not checked: the open rows of DATA section 10, among them the time zone of `accepted` beyond three filings, the full list of closed days, the tie rule of SEC's month-end rounding, the posting date of 2026q4.zip, the immutability setting, the Docker fallback, the text of Foster (1977). The rules added today have no worked example beyond their dates. The network was not used today.
- Open: 32 defaults in SPEC section 32; the CHECK list in DATA section 10.

## 2026-12-01 LD-5 changed: refuse the number, not the file

- Found: loading 2012q1 stopped under the old LD-5. One key of 149,427 has two values in the same file (10-K for 2011, cash at the end of 2008, same version, no segment, no co-registrant). 58 other quarters have no such case. SEC's readme calls this key unique (SPEC 4.2)
- Changed: none of the rows of such a key is kept; they are counted as `two_values` and the key is printed without values; more than 25 such keys in one file still abort the batch (LD-3 rule 9, LD-5, OR-6, LD-T6, OR-T5). Loader, oracle and tests changed in one commit, from the specification
- Why: either value would be a guess; losing a whole quarter or a whole 10-K for one number would be worse
- Command and result: `pytest tests/ingest/test_load.py tests/spec/test_m2_1.py tests/spec/test_oracle.py`, 240 passed
- Open: the manifest column `two_values` is empty for the 59 files loaded before this change; none of them had a case, or they would have aborted

## 2026-12-01 Correction to the entry above

- The count of keys was first written as 149,540, from a throwaway script that also counted durations of 12 quarters. The loader's own count is 149,427 (149,426 numbers kept and 1 refused key, 2 rows `two_values`). SPEC LD-5 and the entry above carry the corrected number
- Full history: 63 files 2011q1 to 2026q3 loaded, 5,664,071,116 bytes of zips

## 2026-12-01 tests from the specification

- Changed: tests of TESTING 5 for steps 2.1 to 2.3, 2.5 to 2.10, 3.2 to 3.9 and 1.1, property tests P1 to P11, end-to-end hashes, full-store tests, `scripts/mutation.py`. Written from SPEC and TESTING without reading `sql/core/` or `src/asfiled/core/`
- Generator of P1 to P7, 300 examples (`pytest tests/core/test_properties.py -k generator_reaches`): evening acceptance 214, restatement 140, unchanged repeat 135, same-day pair 162; also acceptance at 17:30 135, filed after 197 and before 173 the acceptance day, closed weekday skipped 46, amended form 197, two tags of one item 55
- Mutants (`scripts/mutation.py --write`, reports/mutants.csv): 11 of 11 caught; 10 by every test that TESTING 6 names. BS-T5 does not fail for MU8, because redrawing origins alone covers about as well in that simulation; BS-T2 and the exact-draw test fail
- Full store (`pytest -m full_store -k "fs_t1 or fs_t2 or fs_t5"`, reports/full_store.csv): 3,950,823 answers at 1,000 dates, 0 later facts; 101,202 answers and 84,378 quarters against the oracle, 0 mismatches
- Found by the drill and the planted leak: PL-T1 and the WF-7 part of PN-T6 could not fail on the first invented data (every label was known before the next origin, or after it); the data of both tests was changed
- Failing: CK-T5 (names of the classes) and CK-T7 (counts.csv has no commit column; other reports not made yet); GD-T3 and BK-T1 to BK-T4 wait for the golden file and the back-test
- Open: FS-T3 on all 13 cohorts (only 2026-09-30 is stored), FS-T4, E2E-T3

## 2026-12-01 generator of the property tests strengthened

- Found: with the fixed draws that Hypothesis uses when `CI` is set, `CI=true pytest -q` failed once in the generator test and in SF-T8, which runs it again; two situations were near the limit of 30 (two tags of one item 32)
- Changed: closed weekdays and a second tag of the same item are drawn more often. Counts over 300 examples now (`pytest tests/core/test_properties.py -k generator_reaches`, one local run): evening acceptance 235, restatement 136, unchanged repeat 116, same-day pair 161, closed weekday skipped 212, two tags of one item 219

## 2026-12-01 AP-3 changed: a tie goes to the earlier month end

- Found: CK-4 (`asfiled check feed2`, first run) gave 1,999 of 2,000 equal and one `period`: Wolverine World Wide, 0000110471-14-000008, capital spending, end 2013-06-15. Both month ends are 15 days away; the quarterly file has 2013-05-31 and AP-3 said the later one
- Checked: 37 facts with such an end date in the stored companyfacts of the 300 cohort companies; 35 are in the quarterly files, all at the earlier month end (two companies, April and June), 2 are in neither place
- Changed: SPEC AP-3, its vector 2023-02-14 and default 7, DATA check 2, `api.round_ddate` and the tests of AP-T1, in one commit. The expected value was wrong, the source is SEC's own file
- Effect: no filing loaded from the API so far has such a date (`ties` 0). The published first-run number of CK-4 stays 1,999 of 2,000
- Open: no tie on 14 February was seen

## 2026-12-01 before the first back-test on real data

- Rules: `docs/rules/PREREG.md` is committed (2568561) and unchanged. The code that makes forecasts is the code of that commit; changes since then touch the API rounding of ties (no tie in the loaded filings), reports and the rehearsal option
- Data: 64 quarterly files and the API filings accepted from 2026-10-01 to 2026-12-01 17:30 (fetched after 17:50). D of this first run is 2026-12-01; the run with D = 2026-12-10 follows on 2026-12-11 and may only add outcomes (WF-8)
- Ran: `uv run asfiled panel build --rehearse 2026-11-30`, 49 grid origins, 13,788 rows, SHA-256 db691a19..., 123 s; `uv run pytest -q -m m3_6`, 87 passed (P10, P11, PL-T1, PL-T2, WF-T1 to WF-T6); `uv run pytest -q -m full_store -k fs_t4`, 46 training sets, 0 late labels, 0 late features, 0 rows off the grid
- Decided on the manual list, before any forecast was made: 14 filings, all accepted after 2026-10-10 (`reports/api_manual.csv`)

## 2026-12-01 mutation drill: a test added for MU8

- Ran: `uv run python scripts/mutation.py --write` at 0cb1b7e, 11 of 11 caught, 578 s; 10 by every test that TESTING 6 named. BS-T5 cannot fail for MU8: in its simulation the quarter shock dominates
- Changed: BS-T8 is new (the companies carry the spread, so one fixed draw of companies gives too narrow an interval); TESTING 6 names it for MU8 instead of BS-T5, which stays as a test
- Found: HT-T1 failed under load (30) during MU3 and stood first in the table. The gap was measured at the server, where a delayed start shortens it; it is now measured on the client's side, without the tolerance of 10 ms. A client with a gap of 0.45 s fails

## 2026-12-01 golden comparison

- Joined: g01 to g12 and g13 to g20 into one `golden_20.csv`, byte for byte (4b5a896). The rows of the 19 companies are in `tests/fixtures/golden_rows` (`asfiled export oracle`, 1,070 filings, 39,716 numbers)
- Ran once: `uv run pytest -q -m golden`, 41 passed, 60 of 60 answers equal (56 numbers, 4 `expect_none`), in the SQL and in the oracle (`reports/golden_first_run.txt`). No transcription error, no store error
- Limits: the two halves are not independent of each other. The second pass had read the documents of g13 to g20 before the work was split and printed the committed rows of g13 to g20 to copy their format; it knew counts, keys and links of the store, no stored value
- Doubtful, named before the comparison: g06 net income and total assets, g07 revenue, g08 total assets (`reports/golden.csv`, column `doubtful`)
- Read: `expect_none` for one item alone means that the store has no value for that item (TESTING 7 does not say it)

## 2026-12-01 checks on the full store

- `check counts`: 2016q3 at 82.7% and 2024q1 at 88.3% of the year before. 2016q3 is a hole of the source: `check index --first 2016-08-15 --last 2016-10-07` finds 473 of 480 filings of 21 open days missing (2016-08-29 to 2016-09-27). 2024q1 is the calendar: 205 10-Ks were filed on Monday 2024-04-01, the last day for smaller filers
- `check days`: no filing accepted on a closed day. 25 open days have no filing in the store: 16 in the hole of 2016, 6 in 2011 (few filers sent XBRL then), 2020-11-27, 2021-06-18 and 2022-07-05
- `check tz`: 50 of 50, so default 1 of SPEC 32 is settled. `check identity`: 542,971 of 543,784 pairs equal, 270 off by at most one dollar, 543 more (classes in `reports/identity_summary.csv`)
- `check feed2`: 1,999 of 2,000 at the first run, 2,000 after AP-3 was corrected
- `api load`: 258 filings at once, 14 on the manual list, decided from the face of their statements; `check index --first 2026-10-01 --last 2026-11-30 --cohort 2026-09-30`: 272 filings of cohort companies in the daily index, all stored
- `leak`: 740 companies, 26.6 s. The table was computed again by a throwaway plain-Python program from SPEC 13: all 36 numbers equal (526 s)
- FS-T1 to FS-T7: 0 later facts in 3,950,823 answers; SQL against oracle 348,097 answers, 289,078 quarters, 5,453 trailing sums, 0 mismatches; 316,647 fourth quarters, 0 misses; 46 training sets clean; 300 panel rows computed again from the oracle on truncated filings, 0 differences
- Open: the six open days of 2011 and the three of 2020 to 2022 were not looked up in the daily index

## 2026-12-01 first back-test on real data

- Ran: `OMP_NUM_THREADS=1 uv run asfiled backtest --data-through 2026-12-01` at 69ce7c9, 249 s; again at d4ac06f, 186 s; `shasum -a 256 -c` over the 11 tables: 11 OK
- Result: 9,920 company-quarters of 618 companies at 36 origins. MASE last_year 1.296, growth 0.863, foster 0.879, ridge 0.803, trees 0.785. Ridge against last_year 0.493 (two-way 0.435 to 0.553, blocks of four 0.407 to 0.586). Coverage 77.8 to 79.7%, but 64.3% in 2020 and 93.0% in 2022 (ridge)
- Read: the trees are ahead of the primary model; most of the gain over last_year is already in the growth rule; ridge chose the smallest alpha and the trees the largest setting of the grid at the newest origin, so the grids end where the choice is. Nothing is changed after this: no model, grid, sample or metric (PREREG)
- Rehearsal: `panel build --rehearse 2026-11-30` and `lock --info-date 2026-11-30 --dry-run` (235 s): 288 companies, 12 excluded, 257 targets not ended, 11,310 calibration forecasts equal to the back-test, SHA256SUMS OK (`reports/lock-rehearsal-2026-11-30.json`). `score` ran on it in a scratch folder: 0 outcomes yet, as it must be. Nothing was published

## 2026-12-01 quarter checks and two slow queries

- Found: `check quarters` ran for more than 40 minutes without an end. Two causes. psycopg prepares a statement on its fifth run and PostgreSQL may then use a generic plan; `db.connect` now sets `plan_cache_mode = force_custom_plan`. And the query of CK-7 joined the inlined `core.quarters` with the 10-Ks of the day, so the quarters were computed once per 10-K: 15 s for 100 companies, 0.4 s when the quarters are a materialized step, with the same rows. After both: 105 s for all 3,717 days with a 10-K
- Ran: `uv run --env-file .env asfiled check quarters`. CK-7: 148,040 of 177,347 fiscal years tie (83.5%); of the misses 14,790 are within 1,000 dollars and 4,084 below 0.1% (rounding), 10,433 larger and not checked one by one. Fourth quarters refused: `missing_ytd` 4.76%, `basis_unknown` 2.84% of 201,590. Derived revenue quarters at or below zero: 3,016. CK-8: 777 of 845 printed fourth quarters equal
- Ran: `uv run pytest -q -s -m full_store -k fs_t5` with a load average of 2.4 to 2.8: `as_of` for 300 companies p50 0.17 s, max 0.31 s; `quarters` p50 0.67 s, max 1.15 s (targets 5 s and 30 s)
- Open: the target of SPEC 31 for `quarters` is met by random companies; for 100 cohort companies with long histories `quarters` took 0.77 s on 2025-09-30 (throwaway timing, not in `reports/`)

## 2026-12-01 quick start from zero (E2E-T3)

- Ran: the commands of README in a new folder with a new cluster (initdb, port 5433, the main cluster stopped meanwhile), at 0207ce1: `uv sync --locked`, `db migrate`, `db migrate --test`, `CI=true uv run pytest -q`: 1,296 passed, 14 deselected, 160 s; ruff clean
- Found: the question of README needs `load fsds 2009q2`, which needs SEC access; `load fixture` refuses the main database. README now says how to ask it in the test database: 0 rows on 2009-06-25, 32 rows (15 for 2009-05-31) on 2009-06-26
- Local, all steps and `needs_data`: `uv run pytest -q`, 1,299 passed, 3 skipped (the workbook linter, a later milestone), 8 deselected (full store), 171 s

## 2026-12-01 review of claims and reproducibility

- Ran at 109bf07: README steps in a new clone with a new cluster (socket in a git-ignored folder, the main cluster untouched): 1,296 passed, 14 deselected, 226 s, ruff clean, fixture 19 of 22 filings and 405 of 3,999 numbers, question 0 and 32 rows (15 for 2009-05-31); the same answers in the full store. `asfiled db status` equals `reports/store.csv`. `scripts/results.py`: no table differs. `gh run list`: five CI runs, all green; 46784256677 on 109bf07 passed 1,296
- Found: the row of `reports/mutants.csv` in `reports/runs.csv` names `asfiled backtest` and a hash of an older file (53 of 54 rows match their files). The drill rewrote the table while the back-test ran; `track_runs` notes every table whose time changed, and `scripts/mutation.py` notes nothing. The row is left as written; the file's own `commit` column (a7aae0a) is right
- Found and corrected: database 2.8 GB was `pg_size_pretty` (2805 MB, binary) next to decimal GB, now 2,941,180,951 bytes; `edgar_open_days.csv` holds 11 days, not 186; the golden rows hold 19 companies, not 20; CI "not run" in PLAN and AGENT-WORKFLOW; runs.csv said to cover every file; the generator counts were one random draw (reruns 208, 123, 125, 171 and 162, 89, 90, 115)
- Added: which tables predate the API filings (272,323 filings), what the history shows about sessions (AGENT-WORKFLOW 2), README order results, quick start, limits
- CI after one push of this review: run 46789042343 on 970a148 (with the fixes of the review of the code), 1,310 passed, 14 deselected, 264 s, green. The scratch clone at 8533ea6 gave 1,302 passed in 216 s
- Open: the `runs.csv` row and its code (PLAN 11); merge commits 72daa03 and 8fcccca lack the co-author line, f996bfd and 9dca50e lack a prefix (history is not rewritten); `tests/spec/test_m2_9.py` says "By hand" in a docstring (tests unchanged by this review)

## 2026-12-01 review of the code

- Read: SPEC 7 to 27 next to `sql/`, `src/asfiled/`, `scripts/` and the tests, by a session that had not seen the build, looking for input that breaks the code. Nothing found changes a stored value, a result in `reports/` or a forecast. `core.filing_clock.known_date` of all 272,595 stored filings equals the oracle's rule (throwaway script outside the repository, 0 differ)
- Fixed, each with a test that failed first: `compare_backtests.py` passed a line that only the later back-test has at an old origin (WF-8, 8d00318); `fetch fsds --range --load` left the views behind when a later quarter failed (DM-5, 055d4f7); a dry-run lock listed `asfiled backtest` among its commands although it made the back-test in memory (7a86b0e); LD-5 counted a repeat seen before the other value as `duplicate_same` (ca02c38, counts only: 2012q1 has `duplicate_same` 0); the oracle raised on a `fye` that does not start with a month instead of counting it as none (FC-1, 5542f04; no such fye in the 64 files)
- Read with that: `reports/lock-rehearsal-2026-11-30.json` names `asfiled backtest --data-through 2026-11-30`, which did not run; its 11,310 equal calibration forecasts were compared with a back-test made in memory from the same panel. The file stays as written
- Reproduced (the SQL, `panel.py` and `walk.py` are those of d4ac06f): the back-test of `data/panel/panel_grid.csv` with data through 2026-12-01, 11 of 11 files equal to `reports/` (111 s); the panel built again from the store, SHA-256 db691a19..., equal, and its back-test equal again
- WF-8 rehearsal: `OMP_NUM_THREADS=1 uv run python scripts/rehearse_wf8.py OUT --through 2026-11-15`, then `uv run python scripts/compare_backtests.py OUT/backtest reports`: 13,788 rows, no feature cell differs, 50,825 and 11,070 lines in both, 100 new outcomes, 0 problems (136 s, 45e2668)
- Open: `score` takes the width as (hi80 - lo80) / scale, which is below U - L (SPEC 24) where the lower end was set to 0; FS-T1 and FS-T4 compare the code with its own columns and can fail only if a filter breaks; the lock records when it ran, not when the submissions it read were fetched, and falls back per company to an older folder (the counts are in the manifest); `api load` counts a decided filing whose decision does not answer its reason as undecided; `check index` keeps the first copy of a day's index, also one fetched before that day ended

## 2026-12-01 static dashboard

- Added: `asfiled dashboard` (`src/asfiled/dashboard.py`) writes `site/index.html` and the Plotly bundle from nine tables of `reports/`; plotly 6.9.0 added with `uv add` (a charting library is not in the standard library; it is used only here)
- Tests: `tests/dashboard/` (15), written next to the code by the same session; the answer keys are the committed CSV files, read by a separate reader in the tests. They compare each plotted value with its cell, build twice (equal bytes), compare the committed `site/` with a fresh build, change one cell and one rounding to see the check fail, and refuse a missing table
- Ran: `uv run asfiled dashboard`, then `uv run pytest -q tests/dashboard`: 15 passed. A headless render of the page showed all nine charts
- Open: nothing is published; GitHub Pages waits for the owner

## 2026-12-01 R reproduction of the leak table and the back-test summary

- Added: `r/` (`setup.R`, `common.R`, `backtest.R`, `leak.R`, `compare.R`), R 4.6.2 from Homebrew, packages DBI, RPostgres and data.table built from source into `r/library` (git-ignored; versions in `r/versions.txt`; Homebrew R has no CRAN binaries). R is a second implementation from the definitions of the tables, not a port of the Python code; the leak part reads only stored versions, filing dates and item clocks from the store on port 5433 (cluster started with the README command, stopped afterwards)
- Tests: `tests/r_check/` (9), written next to the code by the same session; the answer keys are the committed Python tables of `reports/`. They run R on a copy of `reports/`, require the same bytes again, plant a changed outcome, a rounding of 1e-12 and 1e-6 and a missing row, and recount the comparison in Python; the leak test needs `-m full_store`. They skip where `Rscript` is missing
- Ran: `Rscript r/backtest.R`, `Rscript r/leak.R`, `Rscript r/leak.R --with-api`, `Rscript r/compare.R`. Result in `reports/r_check.csv`: 904 cells compared, 0 differ at tolerance 1e-9 (relative, floor 1); counts equal to the unit, decimals differ at 1e-14 and later (summation order)
- Found: the first run of `r/leak.R` on the whole store gave 352,218 leak facts, not 349,200. The API filings loaded after the committed table add them. The committed table is reproduced when only the batches with source `fsds` are read; with the API batches the numbers are in `reports/r_leak_with_api.csv`. Not a bug in either side; the scope of the committed table is now stated in README
- Not done: the bootstrap tables (seeded NumPy generator) are not recomputed in R; CI has no R, so the R tests skip there
- Ran: `CI=true uv run pytest -q`: 1,335 passed, 15 deselected, 147 s; `uv run ruff check .` clean. The new files needed step markers `m4_1` and `m4_2` (registered in pyproject, listed in `tests/done.txt`, and added to `STEPS` of `tests/spec/test_done_rule.py`, which checks that every test file names a step; no expected value changed)

## 2026-12-02 Commit messages edited

- Changed: commit messages were edited on 2026-12-02 (message text only: every tree, date and author is unchanged), so every commit id changed. Commit ids cited before that date, in this log, docs/ and results files, map to their new ids in [docs/commit-map.csv](docs/commit-map.csv) (old,new; full ids).
- Ran: `git filter-repo --message-callback` (message text only), then compared the tree of HEAD before and after: identical. CLAUDE.md and docs/AGENT-WORKFLOW.md now say commit messages carry no co-author line.

## 2026-12-06 FS-T1 and FS-T4 against values computed again; the other open points of the review

- Changed: FS-T1 computes every `as_of` answer again from `raw.filing` and `raw.num` (known dates by SPEC 7 with `reference/edgar_closed_days.csv`, IT-1, AO-1 to AO-6), judges P1 by those known dates and requires the store's answer to equal it; it no longer reads `core.filing_clock` (41867ac). FS-T4 computes the label of every training row and the features of its origin again with the oracle from the raw rows, the features from the filings known at the origin only, as FS-T7 does for a sample; it no longer reads `label_known` or `features_known` of the panel and now needs the main database (6b3fd25). The formulas of FS-T7 moved to `tests/support/panel_support.py` unchanged (2503303). Written from SPEC and TESTING without reading `sql/core/`, `walk.py` or `panel.py`
- Ran on the store as it is (API filings through 2026-12-01): `uv run pytest -q -m full_store -k fs_t1`, then `-k fs_t4` and `-k fs_t7`: all pass, FS-T1 on the same 1,000 dates and 3,950,823 answers as in `reports/full_store.csv`. That file was restored afterwards; it keeps the runs of the earlier tests until FS-T4 runs on the lock day (LOCK-CHECKLIST 3)
- Planted in memory (a scratch plugin, not committed): a label date moved to the day after its origin lets the harness put that row into training sets before its label was known; the earlier FS-T4 passed on it, the new one fails. A changed feature, and a known date one day early, make FS-T4 and FS-T1 fail too
- Rehearsal of LOCK-CHECKLIST 6 without network (`SEC_USER_AGENT` unset, no `--env-file`): `panel build --rehearse 2026-11-30` and `lock --info-date 2026-11-30 --dry-run` gave the panel hashes and every data file of `reports/lock-rehearsal-2026-11-30.json` byte for byte (288 companies, 12 excluded, 257 targets not ended, 11,310 calibration forecasts equal to the back-test); only `manifest.json` differs (commit, time, back-test source, `uv.lock`). `panel build` rewrote one row of `reports/runs.csv`; that change was not kept
- Deferred, width in `score`: it takes (hi80 - lo80) / scale, which is below U - L (SPEC 24) where the lower end was floored at 0, while `width` of the back-test is U - L, so live and back-test widths would not compare. Not on the lock path (`score` runs from 2027-03-20), but the fix changes a score computation; U - L is the same for all forecasts of a model in a release and can be taken from one whose lower end is above 0
- Deferred, fetch time in `lock`: it records when it ran, not when the submissions it read were fetched, and a company missing from the newest folder takes an older one, seen only in the counts of `submissions_folders`. The fix is in `lock`; until then by hand on 2026-12-12: `submissions_folders` names one folder, and `manifest/api.csv` shows that its submissions were fetched after Friday 22:00 and within two hours before publication (27.3)
- Deferred, undecided count of `api load`: it prints as undecided every filing that the load put on the manual list, also one whose decision does not settle its reason (`accept` on a tag reason; any decision on `no_history`, `no_report_date`, `no_facts` or `conflicting_facts`), so it can stay above 0 after every row is decided. The 14 decisions of `reports/api_manual.csv` settle theirs. The fix is in `api load`, which the checklist runs; on the lock day such a row needs `tag:NAME` or `skip` (LOCK-CHECKLIST 5)
- Deferred, cached index of `check index`: it keeps the first copy of a day's index in `data/api/checks/index/`, also one fetched before EDGAR finished that day's index (about 22:00), so a later run can miss filings of that day. The last run (`reports/runs.csv`, 2026-12-01 23:17 UTC) ended with 2026-11-30, so no copy is incomplete, and on 2026-12-11 the days from 2026-12-01 on are fetched fresh. The fix is in `check index`, which the checklist runs
- Found: `uv run pytest -q` failed once in `test_p10_a_random_small_stores` (M3.6) on the random draw seed 409, how `times_ten`, at the assertion before P10, "the store cannot show a leak of labels": that store has no label known later than the next origin. P10 (both changes) and P11 hold on that draw, checked with the assertion switched off in memory; `CI=true` draws are fixed and pass. A failing draw is kept in `.hypothesis/` and replayed by every later local run until it passes (the replay without the assertion removed this one). The test is on the lock path (LOCK-CHECKLIST 3) and was not changed (PLAN 11)

## 2026-12-06 exploratory network, added after pre-registration

- Read first: PREREG 4 ("No model is added. All five are always printed."), MEASUREMENT 1 rule 4 and 7 ("add a sixth model" is among what not to do after a disappointing result) and PLAN risk 12. Read as rules of the pre-registered back-test, its headline and the locks, which a labelled model in its own files leaves as they are; the headline of section 3 of RESULTS was not disappointing. PREREG is not edited (a dated section would also change `prereg.md` of the lock); `docs/EXPLORATORY.md` holds the rules of the network, committed before its first run (6bfc29a, tests 71110ce)
- Changed: torch 2.15.0, CPU wheels, in the optional group `exploratory` (c9928cf), because the network needs a library for small neural networks; only `src/asfiled/exploratory.py` and its tests import it, `uv sync --locked` does not install it, and the default environment is unchanged; `uv.lock` and its hash change. Tests EX-T1 to EX-T8 (marker `m5_1`, deselected unless asked for), the module and `scripts/exploratory_torch.py` (46cb97e), a CI job `exploratory`, RESULTS section 5 and one README line from `scripts/results.py`
- Ran: `OMP_NUM_THREADS=1 uv run --group exploratory python scripts/exploratory_torch.py --data-through 2026-12-01` twice at 46cb97e, 27 seconds each; the same forecasts file (SHA-256 00c1ddbe...) and the same tables (`reports/exploratory_torch_summary.json`, c6664af). On the 9,920 company-quarters of the common sample: MASE `mlp` 0.811, ridge 0.803, last_year 1.296; ridge minus `mlp` -0.007 (two-way 95% interval -0.020 to 0.005), so the network is behind ridge and the difference is not separated from zero; coverage 79.9%. No other file of `reports/` changed
- Found: the first version of the clip test (EX-T1) passed without the clip, because the absolute error gives the same gradient for any target beyond a forecast; it was made stronger before the module was committed (71110ce, which lists the planted mistakes and the test that caught each)
- Found again: `test_p10_a_random_small_stores` failed in `uv run pytest -q` on the local draw seed=4088, how=times_ten, at "the store cannot show a leak of labels" (PLAN 11). Checked on that draw outside Hypothesis, in a rolled-back transaction: ridge and trees forecast, P11 holds, P10 holds for times_ten and delete. The draw stays in `.hypothesis/`, so every later local run of the whole suite on this machine fails on it until the owner decides (PLAN 11). A fresh clone at c6664af passed `CI=true uv run pytest -q` and `-m m5_1` against the local test database
- Open: the job `exploratory` has not run on GitHub; it installs torch from the PyTorch CPU index

## 2026-12-07 review: the patterns of the readiness check, the replayed draw of P10

- Found by a review, before `docs/PUBLIC-READINESS.md` was pushed: its first version wrote the search patterns of checks 1g and 1i into their own cells (the owner's names and account handle; words of personal notes), so each search found its own cell and the recorded "none" was wrong; 1i also left out hits in `docs/SPEC.md` and `site/plotly.min.js`. CLAUDE.md section 5: no names are committed
- Changed: the patterns are out of the tracked file; 1g and 1i read lists that the owner keeps in `private/`; 1g, 1h and 1i say what the tree and the history show, from their commands run on 2026-12-07
- Changed: PLAN 11 names the draw that `.hypothesis/` replays now (seed=4088, how=times_ten) instead of seed 409, says that an empty `.hypothesis/` is no sure pass, and gives the date, the two routes and the place of the owner's decision. `tests/spec/test_m3_6.py`, `tests/conftest.py` and LOCK-CHECKLIST are on the lock path and stay unchanged
- Ran: `uv run pytest -q -m m3_6` in a clone with the code and tests of 66c598b and a copy of `.hypothesis/`: failed in `test_p10_a_random_small_stores` at "the store cannot show a leak of labels", seed=4088, how=times_ten; the same test with `--hypothesis-seed` did not replay the saved draw. Before each commit of this entry: `CI=true uv run pytest -q` passed, `uv run pytest -q` failed only in that test on that draw, ruff clean
- Open: the owner's decision on that test before 2026-12-11 (PLAN 11)

## 2026-12-07 EX-T7 on another platform: bootstrap bounds to 1e-9

- Found: GitHub Actions run 47756104929 (job `exploratory`, ubuntu-24.04 x86_64, commit 66c598b) failed EX-T7 and passed the other 12 tests. The hashes fit and `sample`, `overall` and `coverage` were equal; only `comparisons` differed, and the log printed no differing value there because pytest truncated the diff (the `point` values it printed were equal). On the Mac all 13 pass
- Ran (a scratch script on the Mac, not committed): the recomputation with the code as it is equals the committed tables exactly. With the mean of each draw taken by `math.fsum` over the same products (order-free, correctly rounded), 5 of 97 floats moved, and with another association order of the BLAS sums 4 of 97; all were bootstrap bounds in `comparisons`, moved by at most 3.5e-16 relative (1 to 2 units in the last place). `comparisons[0].lo` is -0.019792242793959917 committed and -0.01979224279395991 with `fsum`; `comparisons[1].hi` is 0.5462110101959436 and 0.5462110101959435
- Why: each bootstrap draw is a weighted mean computed with two BLAS matrix products. The last bits of such sums depend on the order of addition, which differs between BLAS libraries and CPUs (Accelerate on macOS arm64, OpenBLAS on Linux x86_64). The committed tables are right; the test asked for bit equality of a part that depends on the platform (TESTING 10 step 2)
- Changed (TESTING 10 step 3): EXPLORATORY 4 says why another platform can print other last digits in the bounds. EXPLORATORY 5, EX-T7: on another platform than the run's (`system`, `machine` and `numpy` of `run.platform`), the bounds `lo`, `hi`, `lo_blocks_of_4` and `hi_blocks_of_4` of each entry of `comparisons` may differ by up to 1e-9 of the larger magnitude, and everything else is exact; on the run's platform all of it is exact. EX-T7 does that, and its message now lists every differing path with both values. TESTING has no row of its own for EX-T7 and is unchanged
- Ran: `uv run --group exploratory pytest -q -m m5_1`, 13 passed. Planted in memory (a scratch plugin, not committed): on another platform EX-T7 passes with the committed files, and with every bound two units in the last place higher and the two `fsum` values above; it fails and names the path with one bound times 1 + 1e-6 or 1 + 2e-9, and with the `mase` of `mlp` or `coverage.lo` one unit in the last place higher. On the run's platform one bound one unit higher fails. `CI=true uv run pytest -q` without torch: 1,336 passed, 28 deselected, 170 s; ruff clean
- Note: the cause was found by a session that read `src/asfiled/core/bootstrap.py` and `src/asfiled/exploratory.py`; the test was changed by a separate session that did not read them (CLAUDE.md 2)
- Open: confirm on the next CI run of job `exploratory`

## 2026-12-07 the owner's exception to CLAUDE.md section 6: unpushed commits folded

- Decided by the owner on 2026-12-07: fold the fix of readiness checks 1g and 1i into the commit that added `docs/PUBLIC-READINESS.md`, so that no commit holds their search patterns. None of the four commits concerned had been pushed. Done: the commit that added the file is now cafb6c7, with the fix in it, and the two commits that followed the fix were made again with the same changes as c2840fb and 5bbca36, keeping their authors and author dates. Nothing on `origin` was rewritten and nothing was force-pushed
- Checked: the old and the new tip differ only in four LOG lines and in rows 1, 1g, 1h and 1i and the last paragraph of `docs/PUBLIC-READINESS.md`, which no longer cite the folded commits. `git log -p --all --format=` and `git log --all --format=%B` hold none of the owner's names, and the history of `docs/PUBLIC-READINESS.md` holds none of the patterns of 1g and 1i

## 2026-12-07 the owner's decision on the P10 test: a draw without a late label is discarded

- Found: `test_p10_a_random_small_stores` (P10 (a), M3.6) asserted that its random store has a label known later than the next origin, before it checked P10 and P11. Two local draws had none and failed there: seed 409, how `times_ten` (2026-12-06), and seed=4088, how=times_ten, which `.hypothesis/` kept and replayed (2026-12-06 and 2026-12-07, PLAN 11). P10 and P11 held on both
- Decided by the owner on 2026-12-07: route A of PLAN 11, by TESTING 10. On paper, P10 (PN-5, WF-4) and P11 (WF-1, WF-3) hold for every store and are unchanged, and SPEC says nothing about the generator of P10 (a), so SPEC is not edited. A store without such a label cannot show a leak of labels, so the draw is not a test case: `hypothesis.assume` discards it and Hypothesis draws another. The assertions of P10 and P11 are unchanged; TESTING P10 (a) says so. `tests/conftest.py` and the Hypothesis profiles are unchanged
- Ran (a): `uv run pytest -q -m m3_6` in this tree with its `.hypothesis/`: 89 passed, 1,275 deselected, 598 s (load average 30 to 43). Hypothesis keys its database by the source of the test, so the saved draw stays in `.hypothesis/` under the old key and is no longer replayed; the draws of `CI=true`, fixed by the same key, are new ones too
- Ran (b), scratch scripts outside the repository: the body of the test on seed 4088 and seed 409, each with `times_ten` and `delete`, in a rolled-back transaction: 59 and 62 panel rows, longest wait for a label 92 and 91 days, ridge and trees forecast; before the change each stopped at "the store cannot show a leak of labels", after it each raised `UnsatisfiedAssumption` at the `assume`. Both draws saved under the new key in a copy of `.hypothesis/` and replayed with `--hypothesis-show-statistics`: reuse phase 0 passing, 0 failing, 2 invalid; generate phase 12 passing, 0 invalid; 1 passed, 101 s
- Ran (c): the test alone with `--hypothesis-show-statistics` under `--hypothesis-seed` 1 to 20: 20 passed, 84 to 164 s each; every run had 12 valid draws and stopped at `max_examples=12`; 1 draw was discarded in all, under seed 12, by the `assume` (the statistics name its line). `CI=true`: 12 valid, 0 discarded, 1 passed, 98 s
- Ran (d): PL-T1 and PL-T2 passed in (a); each asserts that P10 or P11 fails with its leak switched on. On their store (seed 7), in the scratch script: without a leak P10 and P11 hold; PL-T1 makes P11 and P10 fail; PL-T2 makes P11 fail, P10 holds
- Note: Hypothesis 6.170.27 stops drawing once the discarded draws exceed 458 + 100 per valid one, and fails the test (`Unsatisfiable`) only if no draw is valid. A change that made nearly every store lack a late label would thus pass with fewer than 12 valid draws; `--hypothesis-show-statistics` shows the counts

## 2026-12-07 FS-T4 checks f11 to f25 and features_known again

- Found by the review of 2026-12-07: FS-T4 checked less than TESTING 9 says and the entry of 2026-12-06 claimed. `rows_again` and `expected_features` computed f1 to f10, the scale, last_year, n_quarters, last_quarter_end and target_end again, not f11 to f22 (sector, fiscal quarter of the target), and 6b3fd25 had removed the check of `features_known` against the origin with nothing in its place
- Changed (test only): FS-T4 counts again every training row whose `features_known` is after its origin (`features_after_origin`, the second clause of P11), and compares f11 to f25 of every training row, exactly, with the columns that the harness builds from the row (`walk.features`, `walk.ridge_features`). They are computed again from `raw.filing` with the known dates of SPEC 7 and `reference/edgar_closed_days.csv`, never from the panel's columns: the sector from the SIC code of the latest filing (by known date, acceptance, accession) known at the cohort date in force at the origin (SPEC 18, EL-6, SPEC 32 no. 24); the fiscal quarter of the target by FC-2, with the year end month of FC-1 at the origin; f23 to f25 from f6 to f8 computed again. SPEC and TESTING are unchanged: the test now does what TESTING 9 says
- Ran: `uv run pytest -q -m full_store -k fs_t4`: 1 passed, 864 s (load average 33 to 43, next to other runs): 46 training sets, 13,434 rows, labels_after_t 0, features_after_origin 0, labels_differ 0, features_differ 0, rows_off_grid 0; store of 272,595 filings, 8,382,731 numbers, 7,889,753 versions. The run rewrote `reports/full_store.csv`, which was restored with `git checkout -- reports/full_store.csv`
- Planted in memory (a scratch plugin, not committed) in three training rows of origin 2016-01-10: `features_known` one day after the origin, another sector, another fiscal quarter of the target. FS-T4 failed, 851 s: features_after_origin 42 (the sets that hold that row), features_differ 2 (f12 and f13 of one row, f19 and f20 of the other), every other count 0. `reports/full_store.csv` restored again
- Open: FS-T7 (300 sampled rows, TESTING 9) compares the same columns as FS-T4 did before, not f11 to f25; not changed here

## 2026-12-07 full-store tests and final checks at 4796e2d

- Changed: PLAN 11, the row of the P10 test (decided on 2026-12-07, route A, 7dc3f31), and LOCK-CHECKLIST 3 and 5 on that test (687dcab); LOCK-CHECKLIST 1, 3 and 5 on FS-T4: `1 passed` is required, and a skip or any failure means no lock (4796e2d)
- Ran at 4796e2d: `uv run pytest -q -m full_store`: 9 passed, 1,355 deselected, 1,079 s. FS-T1, rewritten in 41867ac and without a recorded passing run until now, printed: 1,000 dates, 3,950,823 answers, 0 later facts, 0 bookkeeping, 0 mismatches, on a store of 272,595 filings, 8,382,731 numbers and 7,889,753 versions. README line 51 and RESULTS line 11 show 1,000, 3,950,823 and 0 from the run of the old test at b83f23f (272,323 filings, without bookkeeping or mismatches); another session words them. Also: FS-T2 and FS-T6 0 mismatches (101,202 and 246,895 answers), FS-T3 0 misses of 316,647, FS-T4 46 sets and 13,434 rows with every count 0, FS-T7 0 differences in 300 rows, the reference closed days equal to `ref.closed_day`, the R leak table equal to the committed one; FS-T5 was timed on a busy machine (`quarters` p50 3.56 s)
- The run rewrote `reports/full_store.csv` and nothing else; it was restored with `git checkout -- reports/full_store.csv`, as after every full-store run of this session, so `reports/` is unchanged
- Final checks at 4796e2d with the main tree's `.hypothesis/` (load average 26 to 43, other jobs on the machine): `uv run pytest -q -m m3_6`: 89 passed, 1,275 deselected, 379 s. `uv run pytest -q -m full_store -k fs_t4`: 1 passed, 1,363 deselected, 314 s. `uv run pytest -q`: 1,339 passed, 3 skipped, 22 deselected, 472 s. `CI=true uv run pytest -q`: 1,336 passed, 28 deselected, 424 s. `OMP_NUM_THREADS=1 uv run --group exploratory pytest -q -m m5_1`: 13 passed, 1,351 deselected, 60 s; the 10 packages it installed, torch among them, were removed again with `uv sync --locked`. `uv run ruff check .` and `uv run ruff format --check .`: clean. None of these runs failed. This entry is the only change after 4796e2d, and no test reads LOG.md

## 2026-12-07 records corrected after the review: FS-T1, the network, PLAN 11, the readiness check

- Found by the review of 2026-12-07: README 51 and RESULTS 11 showed FS-T1 from the test before its rewrite in 41867ac; its lines in `reports/full_store.csv` named b83f23f (now 313dff6) and 272,323 filings and had no bookkeeping or mismatch lines, because every later rewrite of the file had been restored, and FS-T4's lines were older than 6b3fd25. RESULTS 5 said that the network uses the intervals of the five models, did not say how far its tests are independent, and gave no platform. The last row of PLAN 11 was out of date, and PLAN and AGENT-WORKFLOW cited two clone runs by ids that are not on `main`. PUBLIC-READINESS had a wrong line (1d), "subjects" for message bodies (1b), two sizes of one file and counts without a command. EXPLORATORY had no version line for 5bbca36
- Ran at 9c2c675, tree clean, load average 5.5 to 6.3: `uv run pytest -q -m full_store`: 9 passed, 1,355 deselected, 321 s. FS-T1: 1,000 dates, 3,950,823 answers, 0 later facts, 0 bookkeeping, 0 mismatches, on 272,595 filings. FS-T2, FS-T3, FS-T6 and FS-T7 gave the counts of their committed lines of 313dff6 and 5ef0408: 101,202 and 246,895 answers, 84,378 and 204,700 quarters, 1,959 and 3,494 trailing sums, 316,647 fourth quarters, 300 panel rows, every mismatch, miss and difference 0. FS-T4: 46 sets, 13,434 rows, every count 0. FS-T5: `as_of` p50 0.31 s, max 0.42 s; `quarters` p50 0.82 s, max 1.28 s
- That run rewrote every line of `reports/full_store.csv`. It was restored, and `uv run pytest -q -m full_store -k "not fs_t5"` ran at 9c2c675 (load 4.1 to 8.8): 8 passed, 1,356 deselected, 311 s. Its lines equal those of the first run; that file is committed (ddab79b). FS-T5 keeps its run at load 2.0 to 2.5 (754be48), because MEASUREMENT 6 takes timings on an idle machine. `uv run asfiled db status` gave the same counts before and after: 9,944 companies, 272,595 filings, 8,382,731 numbers, 7,889,753 versions
- Changed (9cb9340, 5873999, ef4362c, a1dc333, 1d4e7bb): README, RESULTS 1 and AGENT-WORKFLOW 5 give the leak table, the cohorts and the cost of the known-at rule as results of the quarterly files alone (272,323 filings and 8,372,416 numbers, now the sums of `manifest/fsds.csv`) and the full-store tests as runs on the store with the API filings. RESULTS 5: the interval method (`exploratory.add_intervals`), what EX-T7 checks against what, the platform (a new row of `scripts/results.py`) and what 5bbca36 allows on another platform. PLAN 11, last row: closed. PLAN (header, 2, 4.4) and AGENT-WORKFLOW (3.6, 4): 603e6d7 and 3471438 instead of 0207ce1 and 109bf07; `git cat-file -t` finds all four as objects of this clone, and `git merge-base --is-ancestor` puts only the new two on `main` and `origin/main`; this log keeps the old ids (entry of 2026-12-02). PUBLIC-READINESS 1b, 1d, 3, 5, 6 and 8, with commands and their values of today. EXPLORATORY: version 2
- Ran at 1d4e7bb: `CI=true uv run pytest -q`: 1,336 passed, 28 deselected, 153 s (load average 4.3 to 5.2); `uv run ruff check .` and `uv run ruff format --check .`: clean; `uv run python scripts/results.py`: different: none. This entry is the only change after 1d4e7bb, and no test reads LOG.md
