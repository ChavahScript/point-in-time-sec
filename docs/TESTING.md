# TESTING: As-Filed

Version 1.2, 2026-12-01. Requirement IDs refer to [SPEC.md](SPEC.md). How the work is split so that tests and code stay independent: [AGENT-WORKFLOW.md](AGENT-WORKFLOW.md).

## 1. Layers

| Layer | Folder | Taken from | Purpose |
|---|---|---|---|
| Specification tests | `tests/spec/` | this file and SPEC.md, before the code is read | fixed inputs, fixed expected outputs |
| Property tests | `tests/core/test_properties.py` | section 5 and the invariants of SPEC.md | random filings and dates; rules that must always hold |
| Golden tests | `tests/golden/golden_20.csv` (values), `tests/spec/test_golden.py` (comparison) | the filing documents on sec.gov/Archives, in a separate pass that does not see the store's answers | the specification itself is right |
| End-to-end | `tests/e2e/` | this file | empty database to answer, twice, same bytes |
| Full-store tests | `tests/full/` | this file | the real database, read-only, started by hand |
| Mutation drill | none; a procedure | section 6 | the tests can fail |

Three views of one answer: the SQL, the oracle (same specification, different language, different data path, written separately), the golden file (filing documents). A disagreement is a finding, not a nuisance: log it before fixing it.

## 2. Markers and `tests/done.txt`

Every test has a marker for its plan step: `m1_1`, `m2_1` to `m2_10`, `m3_2` to `m3_9`. Extra markers: `golden`, `full_store`, `needs_data` (wants a file in `data/`), `needs_sec_fixture` (wants a committed file that only a SEC download can produce), `slow`.

Files that need a SEC download once, and therefore `SEC_USER_AGENT`: `tests/fixtures/fsds_2009q2/`, `reference/edgar_closed_days.csv`, the recorded daily-index listings of HT-T8, the recorded responses of AP-T7, `tests/fixtures/golden_rows/`. Until such a file exists, a test that wants it is skipped with the reason "not built yet: needs SEC_USER_AGENT", and the pytest summary shows the skip. A skip is not a pass: a step whose tests are skipped is not done and its marker stays out of `tests/done.txt`. HT-T8 and AP-T7 also run on invented files of the same layout, which are named `synthetic_*`. All other tests run on the toy fixtures (`toy_a`, `toy_cal`, `leak_toy`, `msft_fy2017`, `adbe_fy2025`, `closed_days.csv`), without `.env` and without the network.

`tests/done.txt` lists finished markers, one per line. `tests/conftest.py` does two things when the variable `CI` is set: it deselects tests whose step marker is not in the file, and it deselects `needs_data`. Without `CI` both run. `full_store` tests run only when asked for with `-m full_store`. Tests without a step marker always run; SF-T0 is one, so that an empty `done.txt` does not make pytest exit with "no tests ran" (exit code 5). So tests for work in progress fail on a development machine, and green CI means "everything that is claimed to be done passes".

A marker is added in a commit of its own, right after the step is green. Removing a marker needs a LOG line.

`m5_1` marks the tests EX-T1 to EX-T8 of the exploratory network, which was added after pre-registration ([EXPLORATORY.md](EXPLORATORY.md)). It is not a step of the plan or of the locks and is not in `done.txt`. `tests/exploratory/conftest.py` deselects these tests unless `-m` names `m5_1`, so `uv run pytest -q` and `CI=true uv run pytest -q` do not run them.

## 3. Commands

| Purpose | Command |
|---|---|
| one step | `uv run pytest -q -m m2_3` |
| everything on this machine (unfinished steps fail) | `uv run pytest -q` |
| what CI will run | `CI=true uv run pytest -q` |
| real database, read-only; 206 s for FS-T1, T2, T3 and T6 on 2026-12-01, load average 27 to 34 (`uptime`) | `uv run pytest -q -m full_store` |
| long property run | `uv run pytest -q --hypothesis-profile=full -m m2_5` |
| exploratory network, added after pre-registration; needs `uv sync --locked --group exploratory` | `uv run --group exploratory pytest -q -m m5_1` |

Hypothesis profiles (in `conftest.py`): `ci` 100 examples, `local` 300 (default), `full` 2,000; no deadline; failing examples are printed and kept in `.hypothesis/` (git-ignored).

Database rules: tests use `ASFILED_TEST_DSN` only (EN-2). Each test runs in a transaction that is rolled back. Refreshing the two views inside a transaction is allowed in PostgreSQL.

## 4. CI

File `.github/workflows/ci.yml`, step M2.1. Versions and commit hashes were read from GitHub on 2026-11-30.

```yaml
name: ci
on:
  push:
    branches: [main]
  pull_request:
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_USER: asfiled
          POSTGRES_PASSWORD: ci
          POSTGRES_DB: asfiled_test
          POSTGRES_INITDB_ARGS: "--locale=C --encoding=UTF8"
        options: >-
          --health-cmd "pg_isready -U asfiled -d asfiled_test"
          --health-interval 5s
          --health-timeout 5s
          --health-retries 10
        ports:
          - 5432:5432
    env:
      ASFILED_TEST_DSN: host=localhost port=5432 dbname=asfiled_test user=asfiled password=ci
      OMP_NUM_THREADS: "1"
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          fetch-depth: 0
      - uses: astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d  # v10.4.0
      - run: uv sync --locked
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run asfiled db migrate --test
      - run: uv run pytest -q
```

Notes. GitHub sets `CI=true`. `fetch-depth: 0` fetches the whole history; with the default of one commit, BK-T4 would see nothing. The password is a throwaway for a container that lives for one job. The locale is C, as in SPEC 3.1, so that text order is the same. CI never calls SEC. `db migrate --test` applies `sql/core` files only if they exist.

A second job, `exploratory` (added 2026-12-06), runs the tests EX-T1 to EX-T8 of the network added after pre-registration ([EXPLORATORY.md](EXPLORATORY.md)) with the same database service: `uv sync --locked --group exploratory` (torch, CPU wheels), `uv run --group exploratory asfiled db migrate --test`, then `env -u CI uv run --group exploratory pytest -q -m m5_1`. `CI` is removed for that one command because `conftest.py` deselects every marker that is not in `done.txt` when it is set, and `m5_1` is not a step. The job stops after 10 minutes. The job `test` does not install torch and does not run these tests.

## 5. Tests by step

Each row is one test or one parametrised group. "Same" means equal as numbers, exactly. Millions are written as in SPEC and stored in dollars.

### M2.1 Scaffold, loader, fixtures (`m2_1`)

| ID | Input | Expected |
|---|---|---|
| SF-T0 | `import asfiled` (no marker, always runs) | works; version 0.1.0 |
| SF-T1 | `db migrate` on an empty database, twice | schemas ref, raw, core, report exist; the second run changes nothing |
| SF-T2 | `information_schema.columns` | no column named prevrpt, fy or fp in raw or core tables and views (DM-1) |
| SF-T3 | `SEC_USER_AGENT` unset; set to a value with "example" | `fetch` exits 2 before any request and names the variable (EN-1) |
| SF-T4 | test DSN whose database name lacks `_test` | pytest stops with a message (EN-2) |
| SF-T5 | `ref.item`, `ref.item_tag` against `reference/items.csv` | 12 items, 22 tags, same ranks |
| SF-T6 | `pyproject.toml` | no `authors` key, no `@` sign outside dependency lines; `requires-python` is `>=3.13,<3.14`; `[project.scripts]` has `asfiled` |
| SF-T7 | `reference/edgar_closed_days.csv` (`needs_sec_fixture`) | unique days, all Monday to Friday, each with a source; contains 2012-12-24, 2018-12-05, 2018-12-24, 2021-12-31, 2024-12-24, 2025-01-09, 2025-12-24, 2025-12-26; does not contain 2012-10-29, 2012-10-30, 2021-01-20; contains the 11 days of 2026 on the EDGAR calendar page, the 11 days of OPM's 2027 list and 2027-12-31 |
| HT-T1 | local fake server, 5 requests | gaps between request starts are at least 0.5 s |
| HT-T2 | fake server answers 429 with Retry-After 2, then 200 | one retry after at least 2 s, file correct |
| HT-T3 | fake server always answers 503 (backoff base shortened for the test) | 6 requests in all, exit 3, no partial file left |
| HT-T4 | fake server answers 403 | exactly one request, exit 3, message names the two causes |
| HT-T5 | fake server closes the connection half way | no file without `.part`; a second run succeeds |
| HT-T6 | response shorter than Content-Length | error, no rename |
| HT-T7 | a request to a host other than www.sec.gov and data.sec.gov (the fixture of these tests adds the fake server's address) | refused before it is sent (DL-2) |
| SF-T8 | no `.env`, `SEC_USER_AGENT` unset: `asfiled db migrate --test`, loading the toy fixtures, `pytest` of m2_3 to m2_6 | work; no network access (EN-3) |
| HT-T8 | two recorded daily-index listings (2021 Q4, 2025 Q4) and a future file | exactly 2021-10-11, 2021-11-11, 2021-11-25, 2021-12-24, 2021-12-31 and 2025-10-13, 2025-11-11, 2025-11-27, 2025-12-24, 2025-12-25, 2025-12-26 (read 2026-12-01); days after the last listed file come from the future file only |
| HT-T9 | free disk faked to 2 GB; a second zip while one waits, without `--keep`; a path under `/cgi-bin` | each refused with a message, no request sent (DL-6, DL-7, DL-8) |
| LD-T1 | fixture `fsds_2009q2` (`needs_sec_fixture`, as every test below that names it or one of its companies) | sub 22 read, 19 kept, rejects form 2, not_us 1; num 3,999 read, 405 kept, rejects filing_not_kept 646, tag_not_in_list 2,818, not_us_gaap 94, segments 36, the rest 0; sums as in LD-4; FirstEnergy's `accepted` is 2009-05-07 17:17:00, precision m (LD-8) |
| LD-T2 | same file twice | second load changes no row (LD-6) |
| LD-T3 | crash injected after 200 numbers | no rows from that batch (LD-9) |
| LD-T4 | same name, one byte changed | stops, prints both hashes (LD-7) |
| LD-T5 | a footnote that contains `"` and a name that contains `'` | row count unchanged (LD-1) |
| LD-T6 | three rows, same key, values 100, 101, 100, and one other number; then 26 keys with two values each | none of the three kept, `two_values` 3, the key printed without values, the other number loaded; batch aborted (LD-5) |
| LD-T7 | two rows, same key, same value | one kept, `duplicate_same` 1 |
| LD-T8 | rows with non-blank segments, coreg, uom `shares`, blank value, qtrs 5 | each counted under its own reason, in the order of LD-3 |
| LD-T9 | a value `12345678901234567890.1234` | stored exactly (DM-3) |
| LD-T10 | a file that holds an accession number already in `raw.filing` from source `companyfacts`, with one changed value | the filing is counted as `already_loaded`, the stored value stays, the difference is printed (AP-10) |
| LD-T11 | a load while `sql/core/` is empty | succeeds without a refresh (DM-5) |

### M2.2 Real file (`m2_2`, `needs_data`)

| ID | Input | Expected |
|---|---|---|
| LD-T20 | `data/raw/2009q2.zip` | hash as in SPEC 15, or the test says "reposted" and prints both; counts as LD-T1 |
| CK-T1 | counts per quarter: 100 then 89, and 100 then 91 a year later | 89 is flagged, 91 is not |

### M2.3 Known-at rule and `as_of` (`m2_3`)

| ID | Input | Expected |
|---|---|---|
| KA-T1 to KA-T11 | the eleven rows A to K of SPEC section 7 | the printed known_date |
| KA-T12 | null accepted; null filed | null |
| KA-T13 | next_open_day of 2026-07-02, 2026-07-03, 2026-11-06, 2027-01-15 | 2026-07-06, 2026-07-06, 2026-11-09, 2027-01-19 |
| AO-T1 | fixture fsds_2009q2 | `core.fact_version` has 399 rows; per item as in SPEC 15 |
| AO-T2 | Adobe (796343), T 2009-12-31, revenue, 2009-05-31 | qtrs 1: 704,673,000; qtrs 2: 1,491,063,000. Forest (38074), 2009-03-31, qtrs 4: 3,922,782,000 (IT-1) |
| AO-T3 | Adobe at 2009-06-25 and 2009-06-26, ddate 2009-05-31 | 0 rows; 15 rows |
| AO-T4 | Western Union (1365135) at 2009-05-03 and 2009-05-04 | 0 rows; revenue 2009-03-31 qtrs 1 = 1,201,200,000 |
| AO-T5 | Toy A, T 2020-05-07, operating cash flow (2019-03-31, 1) | value 10, known_date 2020-05-07, value_since 2019-05-06, first_known 2019-05-06, n_versions 2 |
| AO-T6 | Microsoft, revenue (2016-09-30, 1), the five dates of SPEC 8 | the table in SPEC 8 |
| AO-T7 | Microsoft, revenue (2017-06-30, 4), T 2018-08-02 and 2018-08-03 | 89,950; 96,571 |
| AO-T8 | FirstEnergy (1031296), T 2009-05-07 | revenue 2009-03-31 qtrs 1 = 3,334,000,000 |
| AO-T9 | two filings, same known_date, accepted 09:00 with 1 and 15:00 with 2 | 2 |
| AO-T10 | two filings, same accepted, adsh ...000001 with 1 and ...000002 with 2 | 2 |
| AO-T11 | versions 100, 98, 100 on three dates | value 100, value_since the third date, first_known the first, n_versions 3 (AO-5) |
| AO-T12 | versions 100 and 100.0000 | one run: value_since is the first date (AO-6) |
| AO-T13 | array [a, b], [a], [b], empty, null; date null | union property (AO-7); zero rows for the last three (AO-8) |
| AO-T14 | accepted 2026-11-04 09:00, filed 2026-11-02 | no row at 2026-11-03, a row at 2026-11-04 |

### M2.4 Oracle (`m2_4`)

| ID | Input | Expected |
|---|---|---|
| OR-T1 | `read_fsds` on fsds_2009q2 | 19 filings, 405 facts |
| OR-T2 | the KA vectors | same dates |
| OR-T3 | AO-T2 to AO-T14 | same answers from `Oracle.as_of` |
| OR-T4 | fixtures fsds_2009q2, toy_a, toy_cal, leak_toy, msft_fy2017, adbe_fy2025; every known_date and the days before and after it | SQL answer equals oracle answer, both directions, every field (over the fixtures that exist) |
| OR-T5 | duplicate fact key with another value; with the same value; fact of an unknown filing | none of them kept; kept once; `KeyError` (OR-6) |
| OR-T6 | the module's syntax tree | imports only standard-library modules (OR-2) |

### M2.5 Property tests (`m2_5`)

| ID | Property |
|---|---|
| P1 | no later fact: every row of `as_of(T)` has known_date on or before T |
| P2 | oracle: `as_of(T)` equals `Oracle.as_of(T)` in every field |
| P3 | truncation: delete every filing with known_date after T; `as_of(T)` does not change |
| P4 | keys only grow: keys at T1 are a subset of keys at T2 for T1 <= T2 |
| P5 | load order: loading the same filings in another order or in other batches gives the same `as_of(T)` |
| P6 | quiet days: if no filing has known_date in (T1, T2], then `as_of(T1)` equals `as_of(T2)` |
| P7 | bookkeeping: first_known <= value_since <= known_date <= T; n_versions >= 1 |

Generator requirements (what it must be able to produce):

- 1 to 3 companies, 1 to 10 filings, window of about six months that contains at least one closed weekday;
- acceptance times from 06:01, 16:05, 17:29, 17:30, 17:31, 21:00;
- filing dates equal to, after and before the acceptance day;
- forms 10-Q, 10-Q/A, 10-K, 10-K/A;
- two different tags of the same item in one filing;
- values from a set of four, so that equal values in a row are common;
- the same period reported again by a later filing, changed and unchanged;
- two filings on the same day.

Before trusting P1 to P7, count over 300 examples: how many had an evening acceptance, a restatement, an unchanged repeat, a same-day pair. Each must be above 30. Write the four counts into LOG.md.

### M2.6 Quarters and trailing twelve months (`m2_6`)

| ID | Input | Expected |
|---|---|---|
| QT-T1 | the eleven rows of SPEC 9 | fiscal year, quarter or refusal |
| QT-T2 | Toy A, eight dates | the table in SPEC 10.4, both items; at the last date Q4 2019 is null with `basis_unknown` (QT-8) |
| QT-T3 | toy_cal, companies 2 to 4, T 2020-12-31 | the first table in SPEC 10.5; null fields as in FC-5 |
| QT-T4 | Microsoft, seven rows | the table in SPEC 10.2 |
| QT-T5 | Adobe fiscal 2024 Q4 at 2025-01-12 and 2025-01-13; fiscal 2025 Q4 at 2026-01-14 and 2026-01-15 | none, 5,606; none, 6,194 |
| QT-T6 | a stock item | method `reported`, value as `as_of` |
| QT-T7 | a 10-K that also prints qtrs 1 = 999 at the year end | Q4 is still year minus nine months (QT-2) |
| QT-T8 | nine-month number first filed after the 10-K | null, `missing_ytd` (QT-4) |
| QT-T9 | Microsoft plus an invented 10-K/A on 2018-05-01 that repeats 89,950 | Q4 at 2018-05-15 is still 23,317 (QT-3 uses value_since, not known_date) |
| QT-T10 | all fixtures, every known_date | SQL equals `Oracle.quarters` |
| QT-T11 | every `fy_minus_ytd3` row with a value in all fixtures | value + nine months used = year (QT-7) |
| QT-T12 | toy_cal, company 5, four dates | the last table in SPEC 10.5 (QT-8, QT-9) |
| QT-T13 | Microsoft plus an invented 10-Q/A (period 2016-03-31, accepted 2018-08-01 16:05) that prints the nine months to 2016-03-31 as 69,000 | fiscal 2016 Q4 at 2018-08-03 is 91,154 - 69,000 = 22,154 (QT-8 lets a restated pair through) |
| TT-T1 | the ten rows of SPEC 11 | value, method, rollforward, basis_break, reason; blank cells are null |
| TT-T2 | a stock item | zero rows (TT-6) |
| TT-T3 | all fixtures, every known_date | SQL equals `Oracle.ttm` |
| P8 | random stores | Q4 identity, and every component of a quarter was known at T |
| P9 | random stores with a changed year end, an off-calendar period, or a year restated without its nine months | no non-null value where a code is due |

### M2.7 Cohorts and checks (`m2_7`)

| ID | Input | Expected |
|---|---|---|
| CO-T1 | the five CIKs of SPEC 18 | the five digests |
| CO-T2 | three toy companies, two eligible | the two, in digest order; the counts file names the failed rule |
| CO-T3 | a filing after S that makes a company ineligible | cohort at S unchanged |
| CO-T4 | SIC 2834, 3571, 7372, 1311, 2080, 3711, 4213, 5411, 7011, 8731 | health, technology, technology, mining_construction, manufacturing_nondurable, manufacturing_durable, transport_utilities, trade, services_other, health |
| CK-T2 | balance sheet 100 and 100; 100 and 99 | tie; miss of 1 listed |
| CK-T3 | `2026-10-28T12:57:35.000Z`; `2026-11-04T21:06:01.000Z`; `2026-02-04T13:35:12.000Z` | 08:57:35, 16:06:01, 08:35:12 New York on the same dates |
| CK-T4 | index time 21:16:46 against file time 21:17:00; 21:16:46 against 21:16:00 | agree; disagree |
| CK-T5 | two feeds: equal, missing on one side, different value, different period | classified equal, only_fsds, only_api, value, period |
| CK-T6 | a store with no filing on an open Wednesday | the day is listed |
| CK-T8 | lines of a daily index: 10-K, 10-K/A, 10-Q under two registrants, 8-K; one 10-Q is not stored | the 10-K and the 10-Q count, the 10-Q once; it is listed as missing (CK-10) |
| CK-T7 | `reports/` | the files counts.csv, identity.csv, tz.csv, feed2.csv, tags.csv, days.csv, quarters.csv and cohort_counts.csv exist and carry the git commit that made them |

### M2.8 Golden (`m2_8`, `golden`)

| ID | Input | Expected |
|---|---|---|
| GD-T1 | `tests/golden/golden_20.csv`, 20 rows, 3 values each | `core.quarters(as_of)` gives the transcribed revenue, net income and total assets, exactly; or no value where the row says so |
| GD-T2 | same rows | the oracle gives the same |
| GD-T3 | the file | 20 unique case IDs, every row has accession and section, no row uses a worked example of SPEC 8 to 11 |

Needs the full store. In CI it uses `tests/fixtures/golden_rows/`: the raw rows of the 19 companies of the 20 cases (one company has two), written by `asfiled export oracle`.

### M2.9 Leak table (`m2_9`)

| ID | Input | Expected |
|---|---|---|
| LK-T1 | leak_toy (company 6), 2020-05-31 to 2020-10-31 | four clocks exactly as in SPEC 13.5 |
| LK-T2 | any store | early_period + late_period + other_value = differ <= cells (LK-4) |
| LK-T3 | Adobe, ddate 2025-11-30 | qtrs 4, is_annual, first_known 2026-01-15; 46 days early for period_end; visible 2026-02-28 for plus_45_90 |
| LK-T4 | a store where every filing is known on its period end | period_end: differ 0 |
| LK-T5 | a store with no restatement | latest_value: differ 0, early_facts 0 |
| LK-T6 | a company with one filing | cells stop 92 days after it (LK-1) |

### M2.10 End to end (`m2_10`)

| ID | Input | Expected |
|---|---|---|
| E2E-T1 | empty database, migrate, load all fixtures, dump `as_of`, `quarters`, `ttm` at 2009-06-30, 2018-05-15, 2020-06-15, 2026-01-15 | SHA-256 of the dump equals `tests/e2e/expected.sha256` (written once, after the dump was compared line by line with the tables of SPEC 8 to 11) |
| E2E-T1b | the same without `fsds_2009q2` (toy fixtures only, no 2009 date) | SHA-256 equals `tests/e2e/expected_toy.sha256` |
| E2E-T2 | the same with fixtures loaded in reverse order | same hash |
| E2E-T3 | run as commands, not as a pytest test (it would call itself): fresh clone in a temporary folder, `uv sync --locked`, migrate, `CI=true uv run pytest -q` | green, time written to LOG.md |

### M3.2 One-line rules (`m3_2`)

| ID | Input | Expected |
|---|---|---|
| RU-T1 | SPEC 20 example, min_pairs 4 | phi 0.5, delta 1.0, forecasts 206, 210.681818..., 208.25 |
| RU-T2 | same, default min_pairs | 206, phi 0, delta 0 (RU-1) |
| RU-T3 | y = 100, 200, 300, 400, 110, 206, 304, 403, 112.5, 210, 306, 405; min_pairs 5 | last_year 112.5; growth 113.058313; foster phi 0.434066, delta 1.403846, forecast 114.771978 |
| RU-T4 | 100, 200, 300, 400, 105, 205, 305, 405, 110, min_pairs 4 (every difference is 5) | 205, phi 0, delta 0 (RU-1) |
| RU-T5 | growth 5-fold; growth to a tenth | limited to 2.0 and 0.5 |
| RU-T6 | y5 = 0; y5 < 0 | last_year forecast (RU-3) |
| RU-T7 | 100, 200, 300, 400, 101, 202, 304, 408, 117, min_pairs 4 (differences 1, 2, 4, 8, 16, slope 2) | phi 0.9, delta 4.125, forecast 220.525 (RU-2) |
| RU-T8 | 3 quarters; 4 quarters for growth | `ValueError` (RU-4) |
| RU-T9 | input list before and after | unchanged (RU-5) |
| RU-T10 | 9999, 1, 9999, 1 in front of the RU-T3 series, window 12, min_pairs 5 | the same as RU-T3 (older values are ignored) |

### M3.3 Scorecard and intervals (`m3_3`)

| ID | Input | Expected |
|---|---|---|
| SC-T1 | SPEC 25 example, min_diffs 5 | scale 5.1; scaled errors 0.784314, 0.133690, 0.343137; MASE 0.420380; relative errors 1.941748, 0.330980, 0.849515 |
| SC-T2 | RU-T3 series | scale 4.1875 |
| SC-T3 | 7 differences with the default; a flat series | `InsufficientHistory` (SC-1) |
| SC-T4 | NaN; scale 0; unequal lengths; empty | raises (SC-2, SC-3) |
| SC-T5 | q_model 1, 2, 3 against q_base 2, 2, 2 | win rate (1 + 0.5 + 0) / 3 = 0.5 |
| SC-T6 | actual 5, lo 5, hi 9; actual 9; actual 9.01 | inside, inside, outside |
| SC-T7 | group of 29 rows; group of 30 rows | count only; statistics (SC-4) |
| IV-T1 | residuals -0.9 to 0.9 step 0.1, min_n 1 | (-0.8, 0.8) |
| IV-T2 | residuals 1, 2, ..., n with min_n 1, for n = 9, 19, 99, 200, 299 | (1, 9), (2, 18), (10, 90), (20, 181), (30, 270) |
| IV-T3 | n = 8 with min_n 1; n = 199 with default; a NaN | `ValueError` (IV-2, IV-3) |
| IV-T4 | 400 simulations: 999 normal residuals, then 200 new ones | mean coverage between 0.78 and 0.82 |
| IV-T5 | y_hat 208.25, s 5.1, offsets (-0.8, 0.8) | [204.17, 212.33] |

For n = 8 the lower rank is floor(0.9) = 0, which is below 1. IV-T2 fails for n = 9, 19, 99 and 299 if the ranks are computed from a floating-point tail (IV-1).

### M3.4 Bootstrap (`m3_4`)

| ID | Input | Expected |
|---|---|---|
| BS-T1 | the three draws of SPEC 26 | 2.0, 0.625, 0.833333 |
| BS-T2 | `two_way(delta, 1000, seed 7)` | point 0.5, lo -1.0, hi 2.0, 9 discarded, 2 origins, 3 companies, 5 cells |
| BS-T3 | constant delta 0.25 | point, lo and hi all 0.25 |
| BS-T4 | same seed twice; another seed | same result; other draws |
| BS-T5 | simulation of SPEC 26, 100 runs, 300 draws, fixed seeds | companies only covers zero in fewer than 60 runs; both covers in 85 to 99 |
| BS-T8 | simulation with 12 origins, 40 companies, company effect 0.5, noise 0.5, no quarter shock, true difference 0; 100 runs, 300 draws, fixed seeds | both covers zero in 85 to 100 runs |
| BS-T6 | all NaN | `ValueError` (BS-5) |
| BS-T7 | one origin, three companies | `one_way_companies` runs; `two_way` gives the origin weight 1 every time |

### M3.5 Ridge (`m3_5`)

| ID | Input | Expected |
|---|---|---|
| RG-T1 | the four hand examples of SPEC 21 | w and b to 1e-6 |
| RG-T2 | 100 random problems (n 20 to 200, k 1 to 25, alpha 0.1 to 1000), standardize on and off | predictions match scikit-learn to 1e-8 relative |
| RG-T3 | a constant column, alpha 1 | coefficient 0, no warning |
| RG-T4 | alpha -1; NaN in X; one row | `ValueError` |
| RG-T5 | two identical columns, alpha 0, 50 seeds; three columns with two identical, 50 seeds | `LinAlgError` every time (RG-3) |
| RG-T6 | alpha 1e12 | predictions within 1e-6 of mean(y) |
| RG-T7 | add 1,000 to every y | coefficients unchanged, intercept up by 1,000 |

### M3.6 Panel, harness (`m3_6`)

| ID | Input | Expected |
|---|---|---|
| PN-T1 | the RU-T3 series, all known, actual next quarter 115 | f1 0.477612, f2 0.477612, f3 0.955224, f4 0.597015, f5 0.010264, f9 3.014310, z 0.597015 |
| PN-T2 | target quarter end 76 days before T; 56 days after T; 75 before; 55 after | stale; too_far; kept; kept |
| PN-T3 | missing inventory | f7 null, f24 = 1 |
| PN-T4 | a label restated later | label unchanged |
| WF-T1 | panel with 499 and 500 training rows | no forecast; forecast |
| WF-T2 | two runs | same file hash (WF-5) |
| WF-T3 | tie in tuning | stronger setting |
| WF-T4 | a forecast below zero | stored as 0 |
| PN-T5 | T 2026-12-10, target quarter end 2026-08-31; 2026-09-30; 2027-01-31; 2027-02-28 | stale; kept; kept; too_far (EL-3) |
| PN-T6 | T 2026-12-10 | cohort in force is 2026-09-30; training origins end at 2026-10-10; V is 2026-01-10, 2026-04-10, 2026-07-10, 2026-10-10; calibration origins run from 2025-01-10 to 2026-10-10 (EL-1, EL-5) |
| WF-T5 | the panel with and without rows of the extra origin 2026-12-10, labels known | every grid forecast, training set and calibration set byte-identical; 2027-01-10 included (WF-7) |
| WF-T6 | two runs with `--data-through` a month apart | same forecasts for the common origins, byte-identical; only outcomes added; each file carries its date (WF-8) |
| WF-T7 | `scripts/compare_backtests.py` on two back-test folders whose `backtest_run.json` record platforms that differ in `system`, `machine` or `numpy`; on two that record the same platform; on two where one records none | other platforms: a `forecast`, `lo80`, `hi80` or `width` of `ridge` off by 1e-10 relative is no problem, off by 1e-6 relative is one; a change in a line of any other model, or in another field of a `ridge` line, is one. Same platform, or none recorded: a `ridge` forecast off by 1e-12 relative is one. Exit code 1 if there is a problem (WF-8, SPEC 32 no. 33) |
| P10 | (a) random small panel stores with the 500-row limit lowered to 20, so that ridge and trees do forecast; a draw whose store has no label known later than the next origin cannot show a leak of labels, so it is discarded (`hypothesis.assume`) before P10 and P11 are checked, and Hypothesis draws another; (b) one fixed synthetic store, 40 companies, 20 origins, real settings. Multiply every value with known_date after T by 10, or delete those filings | forecasts at T are byte-identical |
| P11 | every training set the harness builds | max(label_known) <= T, and every feature of a row uses facts known at that row's origin |
| PL-T1 | planted leak 1: labels not filtered by label_known | P10 or P11 fails |
| PL-T2 | planted leak 2: features computed at T instead of at the row's origin | P10 or P11 fails |

PL-T1 and PL-T2 switch on a hidden flag in the harness, for tests only. The test asserts that the property fails.

### M3.7 API loader (`m3_7`)

| ID | Input | Expected |
|---|---|---|
| AP-T1 | the rounding tables of SPEC 16 | ddate and qtrs as printed |
| AP-T2 | submissions time in UTC, summer and winter | New York wall clock, precision s |
| AP-T3 | a fact with a `frame` and one without | treated the same (AP-6) |
| AP-T4 | company whose last three filings used Revenues; new filing has only another tag | on the manual list, no row |
| AP-T5 | comparative differs from the stored value | on the manual list |
| AP-T10 | a new 10-K whose prior-year number differs from the stored year | on the manual list (AP-8) |
| AP-T11 | a company of the 2025-09-30 cohort that is not in the 2026-09-30 cohort | not fetched; its missing labels have reason `not_fetched` (AP-11) |
| AP-T6 | accession already in `raw.filing` | skipped |
| AP-T7 | recorded responses (trimmed, committed) for two companies | expected rows, comparatives included |
| AP-T8 | `fiscalYearEnd` 0103 in the submissions file, `fye` 1231 in the last FSDS filing | stored `fye` is 1231 (AP-9) |
| AP-T9 | a fact whose `form` is 8-K | no row (AP-5) |

### M3.8 Back-test (`m3_8`)

| ID | Input | Expected |
|---|---|---|
| BK-T1 | `reports/backtest_forecasts.csv` | 36 scored origins; one row per origin, company, model; no duplicate keys |
| BK-T2 | same, and the panel file (`needs_data`: the panel is not committed) | `last_year` scaled error recomputed from the panel by a 10-line script equals the table |
| BK-T3 | `reports/backtest_overall.csv` | numbers equal the scorecard functions applied to the forecasts file |
| BK-T4 | commit order | the PREREG commit is an ancestor of the commit that added the first back-test report |

### M3.9 Lock and score (`m3_9`)

| ID | Input | Expected |
|---|---|---|
| LS-T1 | `lock --info-date 2018-01-10 --dry-run` on a toy panel fixture | all files of SPEC 27.4; `shasum -a 256 -c SHA256SUMS` passes |
| LS-T2 | dirty working tree | exit 2 |
| LS-T3 | an 8-K 2.02 one minute before and one minute after the stated publication time | excluded; not excluded |
| LS-T4 | an 8-K 7.01 only | listed as `note_701_801`, not excluded |
| LS-T5 | `score` on a toy release | table as written out step by step in the test |
| LS-T6 | prereg copy | byte-identical with `docs/rules/PREREG.md` |
| LS-T7 | `lock --info-date 2026-11-10` without `--dry-run`, a PREREG.md that names 2026-12-10 and 2027-01-10 | exit 2, message names the two dates (SPEC 27.1) |
| LS-T8 | info date 2026-12-10, target end 2026-12-31, publication 2026-12-12: an 8-K 2.02 of 2026-10-28; one of 2026-12-09, the 10-Q that made L known accepted 2026-11-04 | not excluded and not listed; not excluded, listed as `note_202_before_end` |
| LS-T9 | info date 2026-12-10, target end 2026-10-31, an 8-K 2.02 of 2026-12-03, no 10-Q yet | excluded, `already_reported_8k` |
| LS-T10 | `score` on toy releases of both locks | two files, two tables; the number of (cik, target) pairs in both is printed; no pooled number (EL-8) |

### Workbook linter (`m1_1`, later milestone)

| ID | Input | Expected |
|---|---|---|
| XL-T1 | a small workbook made in the test's temporary folder with one literal number inside a formula, one input without a link, one error cell, `lastModifiedBy` set | 1, 1, 1; the property is reported as set, the name is not printed |
| XL-T2 | the same file before and after | same hash (read-only) |
| XL-T3 | sample of 10 | the ten smallest digests of `as-filed-reperform-v1:{sheet}!{cell}`; for `IS!D10` the digest starts 7e6d63d79addbd04 |

## 6. Mutation drill (M2.5, M2.6 and M3.6)

Change one line of the code in a scratch copy, run the suite, write down which test failed, throw the copy away. A mutant that no test catches is a missing test.

| Mutant | Change, in words | Must be caught by |
|---|---|---|
| MU1 | ignore the cut-off: use the acceptance day | KA-T6, KA-T7, KA-T9, KA-T10, P2 (not KA-T2 or AO-T3: there `filed` hides the mistake) |
| MU2 | filter by period end instead of known_date | P1, P3, AO-T3 |
| MU3 | take the first known version instead of the last | AO-T6, P2 |
| MU4 | Q4 from the nine months known at T | QT-T4, QT-T9 |
| MU9 | no basis rule: drop QT-8 | QT-T2, QT-T4, QT-T12 |
| MU10 | QT-9 without the check that the previous year changed on that very day | QT-T5 (Adobe fiscal 2025 Q4 would be refused) |
| MU5 | value_since = known_date of the last version | AO-T5, AO-T12, P2, QT-T9 (not AO-T11) |
| MU6 | drop the segments filter in the loader | LD-T1, LD-T8 |
| MU7 | `<` instead of `<=` on known_date | AO-T6, AO-T3 (second half) |
| MU8 | bootstrap draws companies once for all draws | BS-T2, BS-T8 (not BS-T5: there the quarter shock dominates, and drawing origins alone covers about as well) |
| MU11 | the extra origin is allowed into R(T) | WF-T5, PN-T6 |

Do not commit mutants. Log the table with the first failing test for each.

## 7. Golden file

Twenty company-quarters, three values each: revenue (discrete quarter), net income (discrete quarter), total assets at the quarter end. 60 numbers.

The values are transcribed from the filing documents, the HTML pages of the 10-K or 10-Q under `https://www.sec.gov/Archives/edgar/data/`, downloaded with `asfiled golden fetch`. They are not taken from any XBRL feed: not from FSDS, companyfacts, companyconcept, the R pages or the inline XBRL attributes of the page, only from the number as it is printed in the statement, with the scale and the sign that the statement prints. The transcription is a separate pass that does not see the store's answers: it does not open the database, `reports/`, `data/raw/`, `data/api/` or the oracle, and the file is committed before GD-T1 runs for the first time.

Columns of `tests/golden/golden_20.csv`:

```
case_id,cik,company,quarter_end,as_of,fy,fq,revenue,net_income,total_assets,unit,
revenue_long,revenue_short,net_income_long,net_income_short,
accession_1,accession_2,section,transcribed_on,note
```

`unit` is 1, 1000 or 1000000. For a fiscal fourth quarter enter the year (`_long`) and the nine months (`_short`) from the two filings and their difference. `expect_none` in `revenue` means the store must give no value at that date; for a refused Q4 the note says which code.

| Cases | How chosen |
|---|---|
| g01-g12 | drawn: `asfiled golden sample --n 12` orders the companies of the 2026-09-30 cohort by the SHA-256 of `as-filed-golden-v1:{cik}` (the number without padding) and takes the first 12. The quarter is number h mod n of the n revenue quarters known at 2026-09-30, counted from 0 at the oldest, where h is the integer of hex digits 17 to 24 of the digest (for 878927 the digest starts 32548a23a8b2904e and h is 0xd8360310; with n = 61 that is number 9). `as_of` is 2026-09-30. It prints links, never values |
| g13-g15 | three fiscal fourth quarters of companies whose year does not end in December |
| g16, g17 | one restated comparative at the last date before and the first date after the restatement |
| g18 | a number changed by a 10-K/A or 10-Q/A |
| g19 | a filing accepted after 17:30: `expect_none` on the acceptance day |
| g20 | a company with a 52/53-week year |

Procedure: transcribe all 20, commit, run GD-T1 once. For every miss write: store wrong, transcription wrong, or specification wrong, with the line of the filing. A transcription error is corrected and counted, not hidden: the README prints "matched at the first run" and "matched after correction". A check of the same pages by a person is a to-do and is not claimed (PLAN.md section 11).

## 8. What the oracle does and does not protect against

| Mistake | Caught by |
|---|---|
| SQL window or join error | P2, OR-T4 |
| loader drops or keeps wrong rows | OR-T1, OR-T4 (the oracle reads the text files itself), LD-T1 |
| both implementations read a rule the same wrong way | golden file, real examples, review |
| the specification is wrong | golden file, CK-3, CK-4, CK-8 |
| SEC's extraction is wrong | golden file (it reads the document, not the extraction); CK-4 in part |

In full-store runs the oracle reads rows exported from `raw`, so it no longer checks the loader there. The fixture runs do.

## 9. Full-store tests (`full_store`, started by hand, read-only)

| ID | What | Size |
|---|---|---|
| FS-T1 | P1 and P7 on random dates, uniform from 2011-06-30 to 2026-09-30, seed 20261130. Every answer is computed again from `raw.filing` and `raw.num` by SPEC 6 to 8 with the closed days of `reference/edgar_closed_days.csv`, never from `core.filing_clock`; P1 uses those known dates, and the store's answer must equal the one computed again | 1,000 dates, 20 random companies each |
| FS-T2 | P2 on random dates, also `quarters` and `ttm` | 100 dates, 5 companies each |
| FS-T3 | P8 on every `fy_minus_ytd3` row at 12 dates | all companies that were ever in a cohort |
| FS-T4 | P11 on every training set the harness builds. The label of every training row and the features of its origin are computed again by the oracle from the raw rows, as in FS-T7, with the known dates of SPEC 7 and the closed days of `reference/edgar_closed_days.csv`, never from the panel's `label_known` or `features_known`; P11 uses those label dates, and each label and feature must equal the row's | 46 sets (8 burn-in, 36 scored, 2 live) |
| FS-T5 | `as_of` and `quarters` timing for 300 companies | 5 dates; print p50 and max |
| FS-T6 | as FS-T2, companies that were ever in a cohort | 150 dates, 5 companies each |
| FS-T7 | features, scale, last quarter and label of panel rows, computed again from the oracle that gets only the filings known at the origin | 300 random rows of the grid panel |

Output goes to `reports/full_store.csv` with seed, commit and database counts. FS-T4 and FS-T7 run in M3.6 and again after M3.7 (the sets of 2026-10-10, 2026-12-10 and 2027-01-10 need the newest quarter), the others in M2.10.

## 10. When a test is wrong

1. Show the disagreement: input, expected, actual, requirement ID.
2. Decide which side is wrong from the specification and a primary source, on paper, before either side is changed.
3. If the expected value is wrong: edit SPEC.md first, then TESTING.md, then the test, in one commit, with a LOG line that says how it was found.
4. Never change a test and the code it tests in the same commit without step 3.
