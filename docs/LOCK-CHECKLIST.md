# Checklist of the early lock, 2026-12-11 to 2026-12-13

Note of 2026-12-13: the December lock run was not made. Section 2 and the back-test of section 3 ran on 2026-12-13, and `compare_backtests.py` in section 3 failed WF-8, so there was no lock: the early lock is missed, and no other date replaces it (SPEC EL-7; LOG 2026-12-13). SPEC 32 no. 33 and PREREG 10, added afterwards, do not undo that. The next lock is `lock-2027-01`, information date 2027-01-10. For it, sections 1 to 5 are used with the replacements of SPEC 27.5 and the dates of SPEC 27.2:

- 2027-01-10 for 2026-12-10, `lock-2027-01` for `lock-2026-12`, `release/lock-2027-01` for `release/lock-2026-12`, and `reports/backtest_2027-01-10/` for `reports/backtest_2026-12-10/`.
- Data and back-test from Monday 2027-01-11; publication target Saturday 2027-01-16; hard stop Monday 2027-01-18, 23:59 (a holiday, EDGAR closed). In section 4, `api fetch --through` the day of the exclusion check.
- A lock not published by the hard stop is followed by `lock-2027-04`, information date 2027-04-10, which needs a dated section of PREREG (SPEC 27.2, PREREG 8).

Version 1, 2026-12-01. The rules are in [SPEC.md](SPEC.md) 27 and 27.7 and in [rules/PREREG.md](rules/PREREG.md); this file only holds the commands in order. Times are New York times. Nothing here is automatic: each step is started by hand, and the publication needs the repository owner's account.

What was tried before: the whole path up to publication, with the past date 2026-11-30 as a rehearsal (section 6). A rehearsal is made with `--dry-run`, is marked as one in its files, and is not published.

## 1. Limits

| What | When |
|---|---|
| Information date | Thursday 2026-12-10, end of day |
| Fetch starts | not before Friday 2026-12-11 (EL-2) |
| Publication target | Saturday 2026-12-12 |
| Hard stop | Sunday 2026-12-13, 23:59; `lock` refuses after it (EL-7) |
| No lock at all | if a leak test fails (P10, P11, PL-T1, PL-T2, WF-T1 to WF-T7, FS-T4), if two runs differ, or if the manual list has an undecided filing that concerns a forecast company (GN5, AP-12). Any failure of FS-T4 counts, also a label or feature that differs between the oracle and the panel while no label is late, and so does a skip of FS-T4 on the lock day: it is a leak test, and a difference is not explained away (CLAUDE.md section 1: refuse instead of guess) |

EDGAR accepts nothing from Friday 22:00 to Monday 06:00, so an exclusion check on that weekend is complete.

## 2. Friday 2026-12-11: data

```
df -h /System/Volumes/Data
"$PGBIN/pg_ctl" -D "$PGHOME/pg16" -l "$PGHOME/pg16.log" -o "-p 5433 -c listen_addresses= -c unix_socket_directories=/tmp" start
git status --short
uv sync --locked
uv run asfiled db migrate
uv run asfiled db migrate --test
uv run asfiled db status
```

`git status` prints nothing, `db migrate` prints "nothing to do", at least 12 GB are free. `PGBIN` and `PGHOME` as in README.

Closed days, then the newest filings (about 600 requests, 7 minutes at the last try):

```
uv run --env-file .env asfiled fetch days
git diff --stat reference/edgar_closed_days.csv
uv run asfiled db migrate
uv run --env-file .env asfiled api fetch --cohort 2026-09-30 --through 2026-12-10
uv run asfiled api load --through 2026-12-10
```

Manual list. Fill the columns `decision` and `note` of `reports/api_manual.csv` from the face of the filing's statements, never from a guess, then load again until it prints 0 undecided:

```
uv run asfiled api load --through 2026-12-10
```

Decisions follow the same rule as on 2026-12-01: `accept` if the filing prints the changed comparative on its face, `tag:NAME` for the best-ranked tag whose numbers are the printed total and whose comparatives equal the stored ones, `skip` otherwise. A decision is never made because of a forecast.

Completeness against the daily index (the index of a day is built from about 22:00 on that day):

```
uv run --env-file .env asfiled check index --first 2026-10-01 --last 2026-12-10 --cohort 2026-09-30
```

Every missing filing must be on the manual list or be explained in LOG.md (DATA check 18).

Commit: `git add -- reference manifest reports LOG.md`, message `data: add the API filings through 2026-12-10`.

## 3. Friday 2026-12-11: panel, back-test, leak tests

```
uv run asfiled panel build
OMP_NUM_THREADS=1 uv run asfiled backtest --data-through 2026-12-10
shasum -a 256 reports/backtest_2026-12-10/backtest_*.csv > data/first-run.sha256
OMP_NUM_THREADS=1 uv run asfiled backtest --data-through 2026-12-10
shasum -a 256 -c data/first-run.sha256
uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10
uv run pytest -q -m m3_6
uv run pytest -q -m m3_6 -k test_p10_a_random_small_stores --hypothesis-show-statistics
uv run pytest -q -m full_store -k fs_t4
uv run pytest -q
```

- The first run on real data (data through 2026-12-01) keeps `reports/`; this run writes `reports/backtest_2026-12-10/`. `compare_backtests.py` must print 0 problems: same forecasts, only outcomes added (WF-8). When the two runs record other platforms, it also prints how many ridge values passed within 1e-9 and the largest difference; those are not problems (SPEC 32 no. 33, PREREG 10).
- Every hash line must say OK (WF-5).
- `uv run pytest -q -m m3_6` draws random stores for P10 (a). A draw whose store has no label known later than the next origin is discarded, and Hypothesis draws again (decided by the owner on 2026-12-07, route A of PLAN 11: discard such a draw instead of failing on it; TESTING P10). The commands run as written: `.hypothesis/` stays as it is and no seed is fixed. A failure of `test_p10_a_random_small_stores` is a failing leak test (section 5).
- Hypothesis does not promise a new draw for each discarded one: the test fails only if no draw is valid, so it can pass with fewer than 12 stores checked. The second `m3_6` command must print `1 passed`, and its statistics must show 12 passing test cases, summed over the phases it prints. Fewer than 12 counts as a failing leak test (owner, 2026-12-07; section 5).
- `uv run pytest -q -m full_store -k fs_t4` must print `1 passed`. A skip, for example for a missing main database, panel or `reference/edgar_closed_days.csv`, is a failure on the lock day.
- All tests green. Do not change code or settings after the tables have been read (PREREG).
- Do not update macOS or numpy between this back-test and the lock of section 4. `lock` makes the calibration forecasts again and compares them with this back-test exactly (`calibration_forecasts_equal_to_backtest`, section 4); the tolerance of SPEC 32 no. 33 does not apply there. The update of macOS from 26.2 to 27.2.1 changed the last digits of ridge (LOG 2026-12-13).

Commit: `git add -- reports LOG.md`, message `data: add the back-test with data through 2026-12-10`. `git status` must be empty afterwards.

## 4. Saturday 2026-12-12: lock, exclusion check, publication

Fresh submissions for the exclusion check. They go into a folder of their own; do not `api load` this folder before the publication:

```
uv run --env-file .env asfiled api fetch --cohort 2026-09-30 --through 2026-12-12
uv run asfiled lock --info-date 2026-12-10 --out release/lock-2026-12
cd release/lock-2026-12 && shasum -a 256 -c SHA256SUMS && cd ../..
```

Read before publishing:

- `manifest.json`: `dry_run` is false, `commit` does not end in `-dirty`, `submissions_folders` is `2026-12-12` for every company, `calibration_forecasts_equal_to_backtest` is above 0.
- `exclusions.csv`: each excluding line has an accession number and a time, or the reason `no_panel_row`.
- `forecasts.csv`: five models per company, no forecast below 0, `info_date` 2026-12-10 on every line.
- SEC's proposal on semiannual reports (DATA check 12): one look at the page.

If more than two hours pass between the fetch and the publication, fetch again with `--through 2026-12-13` and run `lock` again (27.3).

Commit and publish (repository owner; SPEC 27.5). The setting "Enable release immutability" comes first:

```
git add -- release/lock-2026-12 reports manifest && git commit -m "data: add the files of lock-2026-12"
git push
git tag lock-2026-12 && git push origin lock-2026-12
gh release create lock-2026-12 --draft --verify-tag --title "Forecasts locked, information date 2026-12-10" --notes-file release/lock-2026-12/NOTES.md release/lock-2026-12/*.csv release/lock-2026-12/prereg.md release/lock-2026-12/manifest.json release/lock-2026-12/SHA256SUMS
gh release edit lock-2026-12 --draft=false
gh release view lock-2026-12 --json tagName,publishedAt,isImmutable,targetCommitish,assets > reports/lock-2026-12.json
gh release verify lock-2026-12
```

Read the draft in the browser before the `--draft=false` line. Afterwards commit `reports/lock-2026-12.json` and write a LOG entry with `publishedAt` and `isImmutable`. If `isImmutable` is false, say exactly that (PLAN risk 14).

## 5. If something fails

| Failure | What to do |
|---|---|
| SEC answers 403 | stop for 10 minutes or longer, never route around it |
| a leak test, WF-8 or the hash fails | no lock; LOG entry with the first failing line; January stays |
| `test_p10_a_random_small_stores` fails, or its statistics show fewer than 12 passing test cases | no lock, as for any leak test: only a draw without a late label is discarded (owner, 2026-12-07), every other failure counts, and so do fewer than 12 stores checked. LOG entry with the draw that Hypothesis prints (seed, how); a later run that passes does not undo it |
| FS-T4 fails or is skipped | no lock, whatever it reports: other than 46 training sets, a label known after T, `features_known` after the origin, a label or feature that differs between the oracle and the panel (also without a late label), a row off the grid. It is a leak test; a difference is not explained away on the lock day (CLAUDE.md section 1: refuse instead of guess). LOG entry with the rows it prints; January stays |
| a filing stays undecided | `skip` it with a note; its company is then excluded by `already_reported_filing` if the filing covers the target |
| not published by 2026-12-13 23:59 | missed; no other date replaces it (EL-7); LOG entry, README line |
| an error is found after publication | erratum release `lock-2026-12-erratum`, score both (27.5) |

## 6. Rehearsal

See LOG.md of 2026-12-01 and `reports/lock-rehearsal-2026-11-30.json` for what was run and how long it took:

```
uv run asfiled panel build --rehearse 2026-11-30
OMP_NUM_THREADS=1 uv run asfiled lock --info-date 2026-11-30 --dry-run
```

The output goes to `data/dry-run/lock-2026-11/` (git-ignored) and its notes start with the word REHEARSAL. Without `--dry-run` the command refuses that date, because PREREG.md names only 2026-12-10 and 2027-01-10.

A dry run without a back-test file for its date makes the back-test in memory from the same panel; its `manifest.json` says so in the field `backtest`. So the dry run does not try WF-8. That is tried with an earlier end of the data from the same store (2.5 minutes, nothing in `reports/` is written; 0 problems on 2026-12-01, LOG):

```
OMP_NUM_THREADS=1 uv run python scripts/rehearse_wf8.py data/wf8 --through 2026-11-15
uv run python scripts/compare_backtests.py data/wf8/backtest reports
```
