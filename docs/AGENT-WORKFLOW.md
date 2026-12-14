# Engineering workflow

Version 3, 2026-12-01. How this repository is built, what each step is meant to catch, and where the evidence is. The state column says what has happened; "planned" means it has not.

The repository's owner chose the project and answers for the code; no check by a person is claimed (section 4).

The specification, the implementation, the tests and the documents are written by coding agents (Claude Code) in separate sessions with separate briefs. Commit messages carry no co-author line (owner, 2026-12-02); this document is the record of how agents were used. The rules that every session follows are in [../CLAUDE.md](../CLAUDE.md).

## 1. The idea

An agent that writes code and then tests it will agree with itself. A wrong reading of a rule ends up in both, and everything is green. So the process is built around one question for each result: what else, made without seeing this, would have come out different if this were wrong?

1. **Specification first.** [SPEC.md](SPEC.md) fixes rules, interfaces, worked examples and expected values before any code exists. Every rule has an ID. Examples come from real filings with accession numbers where possible, and were computed twice with separate throwaway code.
2. **Tests from the specification, by another session than the code.** The test session gets SPEC.md and [TESTING.md](TESTING.md) and may not read the module. The code session may run the tests and may not change them. Changing an expected value needs a source, a specification edit and a log line.
3. **An independent second implementation.** The as-of rules exist twice: in SQL over PostgreSQL, and as plain loops in standard-library Python that read the raw text files themselves. Neither session reads the other side. Results are compared exactly, field by field, on fixtures, on random stores and on random dates of the full store.
4. **A held-out answer set.** Sixty golden values are transcribed from the printed statements of the filing documents on sec.gov, not from any XBRL feed, in a separate pass that does not see the store's answers. The file is committed before the first comparison, and the first-run count is the one that is printed. It is the only check that compares stored values with the printed statements instead of with another reading of the same XBRL data.
5. **Property tests.** Random filings, evenings, amendments, repeats and dates against rules that must always hold: nothing later than T is ever visible; deleting the future changes nothing; load order does not matter.
6. **Mutation checks.** Known mistakes are planted on purpose (ignore the cut-off, take the first version, use the wrong nine months, let the extra origin into training). Each must be caught by a named test. A mutant that survives is a missing test.
7. **Planted leaks.** The forecast harness has two switchable leaks for tests only. The leak tests must fail when they are on.
8. **Rules before results.** The rules file for the back-test and both locks is committed before the first run on real data. Primary model, baseline and metric were fixed on 2026-11-30. Forecasts are to be published as an immutable GitHub release before the companies report; no lock has happened yet (section 4).
9. **Adversarial review.** A session that did not write the code looks for an input that breaks it, quotes the requirement it violates, and does not see the author session's reasoning. A finding counts when it is reproduced. Findings, fixes and rejected findings are logged.
10. **Numbers from commands.** Every published number has its command next to it and its output in `reports/`. A value that was not measured is printed as [X]. Failed runs are kept.

## 2. Roles and what each may see

| Role | Writes | May read | May not read |
|---|---|---|---|
| Specification | `docs/` | sources, all documents | |
| Tests | `tests/spec/`, `tests/fixtures/`, `tests/core/`, `tests/e2e/` | SPEC, TESTING, interfaces | the module under test |
| SQL | `sql/` | SPEC, tests' results | `src/asfiled/core/oracle.py` |
| Oracle | `src/asfiled/core/oracle.py` | SPEC, tests' results | `sql/core/` |
| Tools (loader, API, command line, CI) | `src/asfiled/` | SPEC | golden values |
| Statistics (rules, ridge, scorecard, bootstrap) | `src/asfiled/core/` | SPEC | back-test results before the rules file is committed |
| Harness and lock | `src/asfiled/walk.py`, `lock.py`, `score.py` | SPEC, interfaces | the leak properties while writing them |
| Golden pass | `tests/golden/` | filing documents, TESTING section 7 | database, `reports/`, `data/raw/`, `data/api/`, oracle, SQL |
| Mutation | `scripts/mutation.py` and its table | everything | |
| Integration | documents, reports, fixes, one commit per finding | everything, after the builders had finished | |
| Review | findings | code, SPEC, tests | the code session's notes |

The isolation is a rule in each session's brief, not a technical barrier. It can be checked afterwards from the order of the commits and the paths each one touches: the oracle (f63d0b1) was committed before any comparison with the SQL, and the tests of the steps 2.3 and 2.6 (b8b1a74, 0c8094b) touch `tests/` only. All sessions use the same model family, so two of them can share a blind spot; that is why the golden values come from printed documents, and why the second implementation differs in language, data path and style.

What the history shows, and what it does not (`git log --date=iso`; all times 2026-12-01, New York):

- Several commits of one purpose fall in the same second, which points to one session committing in a row: the SQL of `as_of`, quarters, trailing sums and the leak table with the cohort SQL (2069f8c to 429bfe0, 16:14:39 to 16:14:40); the oracle and `tests/spec/test_oracle.py` (f63d0b1 and fe68634, both 16:28:07); the statistics modules and their vectors (bace3be to c5d459a, 16:31:35); panel, harness and reports with `tests/models` (8fffce2 to fd553c0, 16:40:27 to 16:40:28); lock and score with their tests (f3fa136 and a5462b5, 16:41:28).
- So `tests/spec/test_oracle.py` comes from the oracle's side, not from a session that could not read the oracle, and its later cases (7689be9) were found by planting 36 mistakes in a copy of the oracle. The checks of the oracle that do not come from its own side are the comparison with the SQL and the golden file.
- The SQL of steps 2.3 and 2.6 was committed at 16:14:39, its tests from the specification (b8b1a74, 0c8094b) at 16:30:39 and 16:31:24. Git shows that the test commits touch `tests/` only; it does not show that the tests were written first, or that their session did not read `sql/core/`. That is a rule of the brief.
- After a change of the specification one session changed code and tests in one commit: LD-5 (f996bfd: loader, oracle, `tests/spec/test_m2_1.py`, `tests/spec/test_oracle.py`) and AP-3 (afee7c0: API loader, `tests/spec/test_m3_7.py`). For those two rules the tests are not independent of the change.
- The static dashboard (e6ea6ab) and the R reproduction (e630cca) came with their tests in the same commit, from the same session; their answer keys are the committed tables of `reports/`. The R scripts are a second implementation from the definitions of the tables, but they read the same store as the SQL, so they check the code, not the data. One review session afterwards reran the R comparison (904 cells, 0 differ) and the leak test on the store.
- The exploratory network of [EXPLORATORY.md](EXPLORATORY.md), added after pre-registration on 2026-12-06, came from one session that also wrote its tests and had read `walk.py`. The order of the commits is: rules (6bfc29a), tests (c2d38d2, 71110ce), module (46cb97e), first run on real data (c6664af). The tests are not independent of the module. Mistakes planted in a scratch copy of the module before it was committed were each caught by a named test; the message of 71110ce lists them and the test each one failed.
- `sql/core/` has not changed since 16:14:40 (`git log -- sql/core`); every later fix touched Python, data or documents.

Arbitration: when two sides disagree, the specification and a primary source decide, on paper, before either side is changed. The log says which side was wrong.

## 3. What was found, how, and what changed

A number in this section without a file in `reports/` or a test comes from a scratch run of the session that found it (573 closed days, 50 of 200 trials, 36 planted mistakes, 99 worked examples, 3,000 random stores). Those scripts were not kept, so these numbers cannot be rerun from the repository; the tests that the findings produced can.

### 3.1 Before any code existed

Found on 2026-12-01, when the draft specification was checked against sources and recomputed by a session that had not written it.

| Finding | How it showed | Change |
|---|---|---|
| A restated year minus a nine-month number that was never restated gives 26,448 million for Microsoft's fiscal 2016 Q4, which no filing reports | recomputing the example at a later date | QT-8: refuse (`basis_unknown`) |
| A division sold in the fourth quarter gives negative revenue | an invented company | QT-9 |
| A linear solver returned numbers for identical columns in 50 of 200 random trials | running the solver | RG-3: rank test |
| Interval ranks from `(1 - 0.8)/2` are one too small at n = 9, 19, 99, 299 | recomputing the table | IV-1: exact ranks |
| A holiday list misses days on which EDGAR was closed and lists one on which it was open | reading the daily index | closed days from the index |
| The API's fiscal year end is not rounded (0103 for a December company) | reading three companies | AP-9 |
| The origin 2026-10-10 needs filings that the plan fetched after the back-test | walking the plan | newest quarter before the back-test |
| A workbook candidate failed its own selection rule (22.5% of assets acquired) | reading its 10-K | replaced |

Found on the same day, when the early lock was added and every rule was read again for that date: the extra origin could have entered training, tuning and calibration of the January lock (WF-7); the end of the data was not a parameter of the back-test (WF-8); the comparative check did not cover a 10-K (AP-8). The rest is in [../LOG.md](../LOG.md).

### 3.2 While building and integrating (2026-12-01)

| Finding | Wrong side | How it showed | Change |
|---|---|---|---|
| "A weekday without `form.YYYYMMDD.idx` was closed" gave 573 closed days: some quarters hold `.idx.gz`, and eleven open days have no index | specification | reading all 64 listings | SPEC 7: 186 closed days in `reference/edgar_closed_days.csv`, 11 open days in `reference/edgar_open_days.csv` |
| 26 rows of 2025q2 have a tab inside a quoted segment | specification | the loader stopped | SPEC 4.3, LD-1 |
| 2012q1 has one key with two values among 149,427 | specification | the loader stopped, as LD-5 said | LD-5: refuse the number, not the file |
| A month-end tie goes to the earlier month end | specification | one of 2,000 values of CK-4 | AP-3; 35 of 35 facts in SEC's files |
| `2016q3.zip` holds 7 of 480 filings of four weeks | source | CK-1 and CK-6, then CK-10 | stated; CK-10 is new |
| The second feed had its own class names, the reports had no commit | code | tests written from TESTING (CK-T5, CK-T7) | code changed |
| The planted leak PL-T1 and the WF-7 part of PN-T6 could not fail on the first invented data | test data | the mutation drill | data changed |
| BS-T5 does not fail for mutant MU8 | test list | the mutation drill | BS-T8 is new |
| Missing oracle cases for QT-8, FC-4, TT-4 and line ends | tests | 36 mistakes planted in a scratch copy of the oracle | cases added (7689be9) |
| Two generator situations sat near their limit and failed with other draws | test | the run with `CI=true` | draws changed (309dadd) |
| HT-T1 failed on a busy machine | test | the mutation drill at a load of 30 | gap measured on the client's side, without tolerance |

### 3.3 SQL against the oracle

No disagreement between the SQL and the oracle is on record. Before the two met, the SQL had matched 99 worked examples of SPEC and a throwaway model in plain Python on 3,000 random stores, and the oracle had matched its own worked examples and 36 planted mistakes. Then they agreed on every fixture and date (OR-T4, QT-T10, TT-T3), on the random stores of P2, and on the full store: 348,097 answers, 289,078 quarters and 5,453 trailing sums, 0 mismatches. Two things keep that from meaning little: the mutants show that the comparison can fail (MU1, MU3 and MU5 fail P2), and the golden file does not use either implementation. The leak table has no oracle; all 36 numbers of `reports/leak.csv` were computed again by a throwaway plain-Python program from SPEC 13, and were equal.

### 3.4 What the golden file is and is not

- Two sessions made it. The first transcribed g13 to g20. The second drew g01 to g12 from the cohort (2ee123f, committed before any of these documents was opened) and transcribed them. The second session had read the documents of g13 to g20 before the work was split, and printed the committed rows of g13 to g20 to copy their format. The two halves are not independent readings of each other.
- The second session had run the load of the full history and had seen counts, keys and filing links of the store, never a stored value.
- The two files were joined without a change of a row (4b5a896), and the comparison ran once on that commit: 60 of 60 answers equal, 56 numbers and 4 `expect_none`, in the SQL and in the oracle (`reports/golden_first_run.txt`). There was no transcription error to correct.
- Doubtful, named before the comparison: g06 net income and total assets (revised income statement, no revised balance sheet), g07 revenue (unaudited quarterly table), g08 total assets (printed only before the load window, so no value is expected). In g02, g04, g06, g07, g08 and g10 the net income attributable to the registrant was taken, where the document prints the amount with noncontrolling interests too.
- TESTING 7 does not say what `expect_none` means for one item alone. It is read as: the store has no value for that item, whatever the other two are.
- `golden fetch` skips exhibits. The numbers of g08 are in an exhibit 13, which was fetched in a separate call of the same client.

### 3.5 Limits of the integration session

The integration session read the SQL, the oracle, the tests and the golden rows, after all of them had been committed. It is not an independent reviewer of its own changes. An adversarial review of the code by a session that did not write it had not happened when the build ended (section 4).

### 3.6 Review of claims and reproducibility (2026-12-01, evening)

A session that had not seen the build read README, the documents, `reports/`, LOG and the history, reran what was cheap and changed documents only.

| Finding | How it showed | Change |
|---|---|---|
| `reports/runs.csv` names `asfiled backtest` and an older hash for `reports/mutants.csv`: the drill rewrote the file while the back-test ran, `track_runs` notes every table whose time changed during a command, and `scripts/mutation.py` does not note its runs. Five files of `reports/` have no row | the SHA-256 of each of the 54 rows compared with its file: 53 equal, this one not | README and RESULTS say what `runs.csv` covers; the row stays as written; the code fix is open (PLAN 11) |
| README gave the database as 2.8 GB next to 5.66 GB of zips: `pg_size_pretty` prints 2805 MB in binary units | `asfiled db status` rerun: 2,941,180,951 bytes, equal to `reports/store.csv` | 2.94 GB in README and SPEC 31 |
| This file said `reference/edgar_open_days.csv` has 186 days | row counts: 11 there, 186 in `edgar_closed_days.csv` | section 3.2 |
| TESTING 7 said the golden rows hold 20 companies | `tests/golden/golden_20.csv`: 20 cases of 19 companies; `golden_rows/sub.txt`: 19 | TESTING 7 |
| PLAN and this file said CI had not run | `gh run list`: five runs on GitHub, all green | PLAN 2, section 4 |
| `tests/done.txt` holds `m3_7` to `m3_9` while PLAN leaves 3.7 to 3.9 open | both files read | PLAN says what a marker means |
| The generator counts of section 4 are one random draw | two reruns printed other counts | both reruns in section 4 |
| README did not say that the leak table and FS-T1 to FS-T3 and FS-T6 were measured before the API filings were loaded | the `filings` column of `reports/full_store.csv`, times in `reports/runs.csv` | README and RESULTS name both states of the store |
| Two commit subjects lack a prefix (f996bfd, 9dca50e; new ids in docs/commit-map.csv) | `git log` | none: commit messages were edited once, on 2026-12-02, and these subjects were left as they were |

Rerun and equal: the README steps in a new clone at 3471438 with a new cluster (1,296 passed, 14 deselected, 226 s; ruff clean; fixture load 19 of 22 filings and 405 of 3,999 numbers; the question gave 0 rows on 2009-06-25 and 32 rows, 15 for 2009-05-31, on 2009-06-26, also in the full store); `uv run python scripts/results.py`: no table differs from `reports/`; the free-text numbers of README and `what-does-not-tie.md` against their report files (no-revenue ranges, the hole of 2016q3: 473 of 480 and 58 of 1,013, 455 companies, 3, 22 and 19 in the cohorts, 740 companies, rejected rows, identity and quarter classes); BK-T4's order (2568561 is an ancestor of d4ac06f); the headline comparison named in MEASUREMENT 4 at 60d1477 (15:57), eleven minutes before the first SEC file was fetched (21:08 UTC in `manifest/fsds.csv`). Personal data and secrets: none in tracked files or in the files of any commit (`git grep`, and `git log -p` over the whole history, searched for names, e-mail addresses, home paths, keys and tokens). Not rerun: anything that needs SEC, the full-store tests, the drill and the back-test.

### 3.7 Review of the code (2026-12-01, evening)

A session that had not seen the build read the specification next to `sql/`, `src/asfiled/`, `scripts/` and the tests and looked for input that breaks them. Every change came with a test that failed before it. It read both the SQL and the oracle, so its change of the oracle (FC-1) is not independent of the SQL; it follows the text of the specification.

| Finding | Wrong side | How it showed | Change |
|---|---|---|---|
| `compare_backtests.py`, the check of WF-8 before the early lock, passed a forecast that only the later back-test has at an old origin | code | reading WF-8 next to the script; a test with such a line | counted as a problem (8d00318) |
| A dry-run lock listed `asfiled backtest` among its commands although it made the back-test in memory; `reports/lock-rehearsal-2026-11-30.json` names that command, and its 11,310 equal calibration forecasts were compared with the in-memory back-test | code | reading `lock.backtest_records` | the manifest names its back-test source (7a86b0e); the report stays as written |
| `fetch fsds --range --load` refreshed the views only after the last quarter, so a failed quarter left the earlier ones out of the views (DM-5) | code | reading the error path; a test with a refused second quarter | refresh in a `finally` block (055d4f7) |
| The oracle raised on a `fye` that does not start with a month instead of counting it as none (FC-1), so on that input it could not disagree with the SQL | code | reading FC-1 next to the oracle | oracle changed, same cases as SQL tests (5542f04) |
| LD-5 counted a repeat seen before the other value as `duplicate_same` | code | reading LD-5 next to the loader | counted as `two_values` (ca02c38); counts only |

Rerun and equal: the back-test of the committed panel (11 of 11 files); the panel built again from the store (SHA-256 db691a19...) and its back-test; every stored filing's known date against the oracle's rule (272,595, 0 differ). WF-8 was rehearsed on an earlier end of the data, 2026-11-15, with `scripts/rehearse_wf8.py` (45e2668): no feature differs, 100 outcomes are added, 0 problems. Open points are in LOG.

## 4. Evidence

| Claim | Evidence | State |
|---|---|---|
| Examples computed twice before code | SPEC section 0, LOG 2026-12-01 | done; the throwaway code was deleted, so the rerun is the tests |
| Specification reviewed against primary sources | section 3.1, LOG 2026-12-01, DATA section 10 for what is open | done |
| Tests written from the specification without reading the code | commits that touch `tests/` and not the module: 2401d06, b8b1a74, 0c8094b, 83cf849, bb825c6, 620239f, 85f517c | done as a rule of the briefs; for 2.3 and 2.6 the SQL was committed first (section 2). `tests/spec/test_oracle.py`, `tests/ingest` and `tests/models` are tests by the sessions that wrote those modules and do not replace them |
| SQL and oracle written separately | 2069f8c to 0bd0ec9 and f63d0b1; section 3.3 | done; no disagreement on record |
| SQL equals oracle on fixtures, random stores, full store | `pytest -m m2_4`, `-m m2_5`, `-m full_store`; `reports/full_store.csv`: 348,097 answers, 289,078 quarters, 5,453 trailing sums, 0 mismatches | done |
| Property tests reach what they should | `pytest tests/core/test_properties.py -k generator_reaches -s`, 300 examples, random draws outside CI. Evening acceptance, restatement, unchanged repeat, same-day pair: 235, 136, 116, 161 (LOG); reruns in the review of claims 208, 123, 125, 171 and 162, 89, 90, 115. Each must be above 30 | done |
| Golden values matched at the first run | `pytest -m golden`, `reports/golden.csv`, `reports/golden_first_run.txt`: 60 of 60 | done; limits in section 3.4 |
| Mutants caught | `scripts/mutation.py`, `reports/mutants.csv`: 11 of 11, each with its first failing test | done |
| Planted leaks caught | `pytest -m m3_6`: PL-T1, PL-T2 | done |
| Adversarial review of code | section 3.7: five findings, each fixed with a test that failed first | done 2026-12-01; open points in LOG |
| WF-8 can be checked before the run with data through 2026-12-10 | `scripts/rehearse_wf8.py OUT --through 2026-11-15`, then `scripts/compare_backtests.py OUT/backtest reports`: 0 problems, 100 new outcomes | done 2026-12-01 |
| Review of claims and reproducibility | section 3.6 | done 2026-12-01 |
| Headline fixed before any data | MEASUREMENT 4 at 60d1477 (15:57) names ridge against last_year; the first SEC file was fetched at 21:08 UTC (16:08 New York, `manifest/fsds.csv`) | done |
| Rules committed before results | BK-T4: 2568561 is an ancestor of d4ac06f | done |
| Back-test runs twice with the same bytes | `shasum -a 256 -c` over 11 files, c9f193c | done |
| Forecasts published before results | `reports/lock-2027-01.json` | planned; path tried on a past date (`reports/lock-rehearsal-2026-11-30.json`). The early lock was missed on 2026-12-13, because the back-test with data through 2026-12-10 failed WF-8 (EL-7), so `reports/lock-2026-12.json` will not exist |
| Store builds twice with the same bytes | E2E-T1, E2E-T2 | done |
| Fresh clone works | E2E-T3 in LOG: at 603e6d7, 1,296 passed in 160 s; again at 3471438 in the review of claims, 1,296 passed in 226 s | done; same machine and account (PLAN 4.4) |
| CI on GitHub | `gh run list`: 46745338720, 46748322136, 46749910785, 46751439826 on early commits (1 test each: no step was in `done.txt` yet); 46784256677 on 3471438: 1,296 passed, 14 deselected, no skip, 376 s | done, all green |
| A check by a person (golden rows, manual list, workbook cells) | none | to do, not claimed |

## 5. How to reproduce a number

1. Find the number in README; its command is in the same row.
2. Check out the commit that the report file names, then `uv sync --locked`.
3. Run the command. Commands that need SEC data need `SEC_USER_AGENT` in `.env`; `manifest/` lists every file with its SHA-256. If SEC has reposted a file, the hash differs and the loader stops and says so.
4. Compare with the file in `reports/`. Output files are sorted and byte-identical between runs (SPEC 30).
5. Use the state of the store the number was made on. The cost of the known-at rule, the cohorts and the leak table were made from the 64 quarterly files before `asfiled api load` (272,323 filings); a store that already holds the API filings gives other counts for them. The full-store tests of `reports/full_store.csv` ran on the store with the API filings (272,595 filings).

## 6. Limits

- Green tests show that the code does what the tests ask. They do not prove that nothing leaks.
- Independent here means: separate session, separate brief, different data path. It does not mean another organisation.
- A second SEC feed is not independent of the first.
