# Engineering workflow

Version 1, 2026-12-01. How this repository is built, what each step is meant to catch, and where the evidence is. The state column says what has happened; "planned" means it has not.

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
| Mutation | nothing that is committed except the table | everything | |
| Review | findings | code, SPEC, tests | the code session's notes |

The isolation is a rule in each session's brief, not a technical barrier. It is checked afterwards from the order of the commits and the paths each one touches. All sessions use the same model family, so two of them can share a blind spot; that is why the golden values come from printed documents, and why the second implementation differs in language, data path and style.

Arbitration: when two sides disagree, the specification and a primary source decide, on paper, before either side is changed. The log says which side was wrong.

## 3. What review has found so far

These were found on 2026-12-01, when the draft specification was checked against sources and recomputed by a session that had not written it. All of it happened before any code existed.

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

## 4. Evidence

| Claim | Evidence | State |
|---|---|---|
| Examples computed twice before code | SPEC section 0, LOG 2026-12-01 | done; the throwaway code was deleted, so the rerun is the tests |
| Specification reviewed against primary sources | section 3, LOG 2026-12-01, DATA section 10 for what is open | done |
| Tests written from the specification, before or without the code | commits that touch `tests/` and not the module | planned |
| SQL and oracle written separately | commits, LOG entry with the first disagreements | planned |
| SQL equals oracle on fixtures, random stores, full store | `pytest -m m2_4`, `-m m2_5`, `-m full_store`; `reports/full_store.csv`: [X] answers, [X] mismatches | planned |
| Golden values matched at the first run | `pytest -m golden`, `reports/golden.csv`: [X] of 60 | planned |
| Mutants caught | `reports/mutants.csv`: [X] of 11 | planned |
| Planted leaks caught | `pytest -m m3_6`: PL-T1, PL-T2 | planned |
| Adversarial review of code | LOG entries: [X] findings, [X] reproduced, [X] fixed | planned |
| Rules committed before results | BK-T4 | planned |
| Forecasts published before results | `reports/lock-2026-12.json`, `reports/lock-2027-01.json` | planned |
| Runs twice with the same bytes | E2E-T1, E2E-T2, WF-T2 | planned |
| Fresh clone works | E2E-T3 in LOG | planned |
| A check by a person (golden rows, workbook cells) | none | to do, not claimed |

## 5. How to reproduce a number

1. Find the number in README; its command is in the same row.
2. Check out the commit that the report file names, then `uv sync --locked`.
3. Run the command. Commands that need SEC data need `SEC_USER_AGENT` in `.env`; `manifest/` lists every file with its SHA-256. If SEC has reposted a file, the hash differs and the loader stops and says so.
4. Compare with the file in `reports/`. Output files are sorted and byte-identical between runs (SPEC 30).

## 6. Limits

- Green tests show that the code does what the tests ask. They do not prove that nothing leaks.
- Independent here means: separate session, separate brief, different data path. It does not mean another organisation.
- A second SEC feed is not independent of the first.
