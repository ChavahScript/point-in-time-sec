# Engineering workflow

Version 2, 2026-12-01. How this repository is built, what each step is meant to catch, and where the evidence is. The state column says what has happened; "planned" means it has not.

The repository's owner specified the work, decides what is merged and answers for the code.

The implementation, the tests and the documents are written by coding agents (Claude Code) in separate sessions with separate briefs. Commits carry the co-author line. The rules that every session follows are in [../CLAUDE.md](../CLAUDE.md).

## 1. The idea

An agent that writes code and then tests it will agree with itself. A wrong reading of a rule ends up in both, and everything is green. So the process is built around one question for each result: what else, made without seeing this, would have come out different if this were wrong?

1. **Specification first.** [SPEC.md](SPEC.md) fixes rules, interfaces, worked examples and expected values before any code exists. Every rule has an ID. Examples come from real filings with accession numbers where possible, and were computed twice with separate throwaway code.
2. **Tests from the specification, by another session than the code.** The test session gets SPEC.md and [TESTING.md](TESTING.md) and may not read the module. The code session may run the tests and may not change them. Changing an expected value needs a source, a specification edit and a log line.
3. **An independent second implementation.** The as-of rules exist twice: in SQL over PostgreSQL, and as plain loops in standard-library Python that read the raw text files themselves. Neither session reads the other side. Results are compared exactly, field by field, on fixtures, on random stores and on random dates of the full store.
4. **A held-out answer set.** Sixty golden values are transcribed from the printed statements of the filing documents on sec.gov, not from any XBRL feed, in a separate pass that does not see the store's answers. The file is committed before the first comparison, and the first-run count is the one that is printed. This is the only check that does not depend on the specification's own examples.
5. **Property tests.** Random filings, evenings, amendments, repeats and dates against rules that must always hold: nothing later than T is ever visible; deleting the future changes nothing; load order does not matter.
6. **Mutation checks.** Known mistakes are planted on purpose (ignore the cut-off, take the first version, use the wrong nine months, let the extra origin into training). Each must be caught by a named test. A mutant that survives is a missing test.
7. **Planted leaks.** The forecast harness has two switchable leaks for tests only. The leak tests must fail when they are on.
8. **Rules before results.** The rules file for the back-test and both locks is committed before the first run on real data. Primary model, baseline and metric were fixed on 2026-11-30. Forecasts are published as an immutable GitHub release before the companies report.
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

Arbitration: when two sides disagree, the specification and a primary source decide, on paper, before either side is changed. The log says which side was wrong.

## 3. What was found, how, and what changed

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
| "A weekday without `form.YYYYMMDD.idx` was closed" gave 573 closed days: some quarters hold `.idx.gz`, and eleven open days have no index | specification | reading all 64 listings | SPEC 7, `reference/edgar_open_days.csv`, 186 days |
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

The integration session read the SQL, the oracle, the tests and the golden rows, after all of them had been committed. It is not an independent reviewer of its own changes. An adversarial review of the code by a session that did not write it has not happened yet (section 4).

## 4. Evidence

| Claim | Evidence | State |
|---|---|---|
| Examples computed twice before code | SPEC section 0, LOG 2026-12-01 | done; the throwaway code was deleted, so the rerun is the tests |
| Specification reviewed against primary sources | section 3.1, LOG 2026-12-01, DATA section 10 for what is open | done |
| Tests written from the specification, before or without the code | commits that touch `tests/` and not the module: 2401d06, b8b1a74, 0c8094b, 83cf849, bb825c6, 620239f, 85f517c | done; `tests/ingest` and `tests/models` are tests by the sessions that wrote those modules and do not replace them |
| SQL and oracle written separately | 2069f8c to 0bd0ec9 and f63d0b1; section 3.3 | done; no disagreement on record |
| SQL equals oracle on fixtures, random stores, full store | `pytest -m m2_4`, `-m m2_5`, `-m full_store`; `reports/full_store.csv`: 348,097 answers, 289,078 quarters, 5,453 trailing sums, 0 mismatches | done |
| Property tests reach what they should | `pytest tests/core/test_properties.py -k generator_reaches`, 300 examples: evening acceptance 235, restatement 136, unchanged repeat 116, same-day pair 161 (each must be above 30) | done |
| Golden values matched at the first run | `pytest -m golden`, `reports/golden.csv`, `reports/golden_first_run.txt`: 60 of 60 | done; limits in section 3.4 |
| Mutants caught | `scripts/mutation.py`, `reports/mutants.csv`: 11 of 11, each with its first failing test | done |
| Planted leaks caught | `pytest -m m3_6`: PL-T1, PL-T2 | done |
| Adversarial review of code | none | planned; findings of integration are in section 3.2 |
| Rules committed before results | BK-T4: 2568561 is an ancestor of d4ac06f | done |
| Back-test runs twice with the same bytes | `shasum -a 256 -c` over 11 files, c9f193c | done |
| Forecasts published before results | `reports/lock-2026-12.json`, `reports/lock-2027-01.json` | planned; path tried on a past date (`reports/lock-rehearsal-2026-11-30.json`) |
| Store builds twice with the same bytes | E2E-T1, E2E-T2 | done |
| Fresh clone works | E2E-T3 in LOG | done |
| CI on GitHub | the workflow run | planned; nothing was pushed when this was written |
| A check by a person (golden rows, manual list, workbook cells) | none | to do, not claimed |

## 5. How to reproduce a number

1. Find the number in README; its command is in the same row.
2. Check out the commit that the report file names, then `uv sync --locked`.
3. Run the command. Commands that need SEC data need `SEC_USER_AGENT` in `.env`; `manifest/` lists every file with its SHA-256. If SEC has reposted a file, the hash differs and the loader stops and says so.
4. Compare with the file in `reports/`. Output files are sorted and byte-identical between runs (SPEC 30).

## 6. Limits

- Green tests show that the code does what the tests ask. They do not prove that nothing leaks.
- Independent here means: separate session, separate brief, different data path. It does not mean another organisation.
- A second SEC feed is not independent of the first.
