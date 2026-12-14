# SPEC: As-Filed

Version 1.2, 2026-12-01. Drafted 2026-11-30, checked against sources and recomputed 2026-12-01 ([../LOG.md](../LOG.md)). This file says what must be true. What exists so far is in [../README.md](../README.md) and [../LOG.md](../LOG.md).

Version 1.3, 2026-12-13. WF-8 and section 32 no. 33: between two back-tests that record other platforms, four values of `ridge` lines may differ by up to 1e-9 of the larger magnitude ([../LOG.md](../LOG.md) 2026-12-13). Nothing else changed.

Other files: [PLAN.md](PLAN.md) (milestones), [DATA.md](DATA.md) (sources and terms), [TESTING.md](TESTING.md) (tests), [MEASUREMENT.md](MEASUREMENT.md) (results and wording), [AGENT-WORKFLOW.md](AGENT-WORKFLOW.md) (engineering workflow), [../CLAUDE.md](../CLAUDE.md) (repository rules).

## 0. How to read this file

- IDs such as [KA-2] are requirements. Tests in TESTING.md cite them.
- This file says what must be true. It does not say how to write it.
- If code and this file disagree, find out which is wrong before changing either. A change of this file comes with the code change, in the same commit, with the reason.
- "Must" is a rule. "Default" is a decision. Change a default only by editing section 32 and adding a line to [../LOG.md](../LOG.md).
- T is a calendar date in New York. "Known at T" means known by the end of day T.
- Money is in US dollars as filed unless a line says millions.
- [X] is a value that must be measured. CHECK: marks a fact that was not confirmed.
- REAL examples use numbers read from SEC on 2026-11-30 and read again on 2026-12-01, with accession numbers. TOY examples are invented and small enough for paper.
- The toy and real examples in sections 7 to 13 and 16 to 28 were computed on 2026-11-30 and computed again on 2026-12-01 with separately written throwaway code. The rows that depend on QT-8 and QT-9 were added on 2026-12-01 and computed twice, in SQL and in Python. None of that code is in this repository. The early lock (27.7) was added later on 2026-12-01; its dates were checked with a script, and it has no other worked example.

## 1. The question

The store answers one question.

> What had company c reported for item i and period p, in its 10-K and 10-Q filings, by the end of date T?

The answer is a value, the filing it came from and the date it became known. Or the answer is "nothing yet".

Everything else is built on that answer:

| Product | What it is | Section |
|---|---|---|
| Leak table | How often, and by how many days, common shortcuts disagree with the true answer | 13 |
| Forecasts | Next-quarter revenue for about 300 companies, published before results and scored later | 16, 18 to 27 |
| Workbook (later) | One three-statement model and DCF in Excel with live formulas | 28 |
| Page (later) | One Tableau Public page | 29 |

Out of scope by decision: share prices, returns, dbt, cloud services, a Java service, a second database engine, banks and insurers, foreign filers, 8-K numbers.

## 2. Parts

| ID | Part | Path | Size guide (lines) |
|---|---|---|---|
| D1 | Reference and raw tables | `sql/schema/` |  |
| D2 | Versions, known-at rule, `as_of` | `sql/core/as_of.sql` | 70 |
| D3 | Discrete quarters, fiscal calendar | `sql/core/quarters.sql` | 100 |
| D4 | Trailing twelve months | `sql/core/ttm.sql` | 40 |
| D5 | Leak table | `sql/core/leak.sql` | 85 |
| D6 | Oracle | `src/asfiled/core/oracle.py` | 120 |
| D7 | Property tests | `tests/core/test_properties.py` | 85 |
| F1 | One-line rules and Foster model | `src/asfiled/core/rules.py` | 45 |
| F2 | Ridge | `src/asfiled/core/ridge.py` | 40 |
| F3 | Scorecard and intervals | `src/asfiled/core/scorecard.py` | 75 |
| F4 | Bootstrap | `src/asfiled/core/bootstrap.py` | 40 |
| WB | Workbook (later) | `excel/as-filed-model.xlsx`, `src/asfiled/workbook_build.py`, `reference/workbook_inputs.csv` | |
| SL | Slides (later) | `excel/as-filed-slides.pptx` | 5 slides |
| GF | Golden file | `tests/golden/golden_20.csv` | 20 rows |
| A1 | Downloader and HTTP client | `src/asfiled/http.py`, `src/asfiled/fsds.py` |  |
| A2 | Loader and manifest | `src/asfiled/load.py` |  |
| A3 | API loader for the newest quarter | `src/asfiled/api.py` |  |
| A4 | Checks | `src/asfiled/checks.py` |  |
| A5 | Cohort | `sql/report/cohort.sql` |  |
| A6 | Panel and features | `sql/report/panel.sql`, `src/asfiled/panel.py` |  |
| A7 | Walk-forward harness, boosted trees | `src/asfiled/walk.py` |  |
| A8 | Lock and score commands | `src/asfiled/lock.py`, `src/asfiled/score.py` |  |
| A9 | Reports, plots, exports | `src/asfiled/report.py` |  |
| A10 | Workbook linter (read-only) | `src/asfiled/workbook_lint.py` |  |
| A11 | Command line, config, CI, scaffolding | `src/asfiled/cli.py`, `.github/`, `pyproject.toml` |  |
| A12 | Fixture builder, oracle export, golden sampler and document download | `src/asfiled/fixture.py` |  |
| S1 | Tests taken from this file | `tests/spec/`, `tests/fixtures/` |  |

Size guide: D2 to D7 and F1 to F4 together about 700 lines. It is a guide, not a limit. Count non-blank lines that are not whole-line comments, at most 100 columns wide (the loop works once each folder has a file):

```
for f in sql/core/*.sql src/asfiled/core/*.py tests/core/test_properties.py; do
  printf '%5d %s\n' "$(grep -cvE '^[[:space:]]*(--|#|$)' "$f")" "$f"
done
```

## 3. Environment

Checked on the development Mac with read-only commands on 2026-11-30.

| Thing | Found | Decision |
|---|---|---|
| macOS 26.2, Apple Silicon, 16 GB | `sw_vers`, `uname -m`, `sysctl hw.memsize` | supported machine |
| Free disk | 29 GB at 22:33 on 2026-11-30, 19 GB at 00:20 on 2026-12-01 (`df -h /System/Volumes/Data`; other work was filling the disk) | plan for 20 GB; clear space first, see DATA.md |
| uv | 0.13.8 | manages Python and packages |
| Homebrew Python 3.14.6 | broken: `pyexpat` does not load, uv rejects it | do not use it |
| Python for this project | 3.13.18, managed by uv | pinned in `.python-version` as `3.13` |
| Packages that resolved with wheels on this Mac | numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, scikit-learn 1.9.1, psycopg 3.3.9 (binary), pytest 9.2.0, hypothesis 6.170.27, ruff 0.17.6, openpyxl 3.1.5 | pinned in `uv.lock`; PyPI also lists Linux x64 wheels for Python 3.13 |
| PostgreSQL | 15.15 runs on port 5432 and belongs to other software; 16.13 is installed and not running | use 16 in its own cluster on port 5433; never touch 5432 |
| `psql` on the PATH | 15.15 | call `/opt/homebrew/opt/postgresql@16/bin/psql` |
| Docker | CLI 29.4.0, daemon off | fallback only |
| Excel, Tableau | not installed | needed only for the later milestones (sections 28 and 29) |

Ranges for `uv add`: `numpy>=2.5,<2.6`, `pandas>=3.1,<3.2`, `scipy>=1.18,<1.19`, `scikit-learn>=1.9,<1.10`, `psycopg[binary]>=3.3,<3.4`; for `uv add --dev`: `pytest>=9.2,<10`, `hypothesis>=6.170,<7`, `ruff>=0.17,<0.18`, `openpyxl>=3.1,<3.2`. `requires-python` is `>=3.13,<3.14`, so that nothing resolves for the broken 3.14. The order of the scaffold commands matters; it is in [../CLAUDE.md](../CLAUDE.md) section 3.

PostgreSQL 16 is supported until 2028-11-09 ([versioning page](https://www.postgresql.org/support/versioning/)). CI uses the `postgres:16` image, which was last updated on 2026-11-26 on Docker Hub.

### 3.1 Local database

These commands were run on this Mac on 2026-11-30 with another data directory and worked.

```
PGBIN=/opt/homebrew/opt/postgresql@16/bin
PGHOME="$HOME/.local/share/as-filed"
mkdir -p "$PGHOME"
"$PGBIN/initdb" -D "$PGHOME/pg16" -U asfiled --auth-local=trust --auth-host=scram-sha-256 --locale=C --encoding=UTF8
"$PGBIN/pg_ctl" -D "$PGHOME/pg16" -l "$PGHOME/pg16.log" -o "-p 5433 -c listen_addresses= -c unix_socket_directories=/tmp" start
"$PGBIN/createdb" -h /tmp -p 5433 -U asfiled asfiled
"$PGBIN/createdb" -h /tmp -p 5433 -U asfiled asfiled_test
"$PGBIN/psql" -h /tmp -p 5433 -U asfiled -d asfiled -c 'select version()'
```

Stop it with `"$PGBIN/pg_ctl" -D "$PGHOME/pg16" stop`.

Two traps. The socket path may not be longer than 103 bytes on macOS, so keep the socket in `/tmp`. The data directory stays out of the project folder, so that a backup or a cloud sync never copies a live database.

Local trust authentication means any user of this Mac can connect. That is acceptable for public data on a personal machine. `listen_addresses=` is empty, so nothing listens on the network.

Fallback if Homebrew PostgreSQL fails (CHECK: not tried, the Docker daemon was off): start Docker Desktop, then

```
docker run --name as-filed-pg -e POSTGRES_USER=asfiled -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=asfiled -e POSTGRES_INITDB_ARGS="--locale=C --encoding=UTF8" -p 127.0.0.1:5433:5432 -d postgres:16
docker exec as-filed-pg createdb -U asfiled asfiled_test
```

The two DSNs then start with `host=127.0.0.1 port=5433 user=asfiled password=dev` and keep their `dbname`.

### 3.2 Configuration

All settings come from environment variables. `.env` is git-ignored. Network commands run as `uv run --env-file .env asfiled ...`, all others as `uv run asfiled ...`. Put every value in double quotes. At the first line whose value has spaces and no quotes, uv prints a warning and ignores that line and every line after it (tried with uv 0.13.8 on 2026-12-01).

| Variable | Meaning | Example (not a real contact) |
|---|---|---|
| `SEC_USER_AGENT` | full User-Agent header that SEC asks for: a name and a contact | `Your Name your.address@example.com` |
| `ASFILED_DSN` | main database | `host=/tmp port=5433 dbname=asfiled user=asfiled` |
| `ASFILED_TEST_DSN` | test database; tests may truncate it | `host=/tmp port=5433 dbname=asfiled_test user=asfiled` |
| `ASFILED_DATA_DIR` | downloads | `data` |

`.env.example`, committed, holds exactly these four lines with the example values in quotes, such as `ASFILED_DSN="host=/tmp port=5433 dbname=asfiled user=asfiled"`.

- [EN-1] A network command must fail before the first request if `SEC_USER_AGENT` is empty or contains `example`. The message names the variable and the file `.env`.
- [EN-2] Tests must refuse to run if `ASFILED_TEST_DSN` names a database whose name does not end in `_test`.
- [EN-3] Everything except the network commands (`fetch`, `api fetch`, `golden fetch`, `check tz`, `check feed2`, `check index`, `check quarters` for CK-8) works without `.env`: the three `ASFILED_` variables default to the values of the table above, and the committed toy fixtures need no SEC file. `.env` is created by the repository owner, who types `SEC_USER_AGENT` into it; no code and no test writes, logs or prints it.

## 4. Source records

Main source: SEC Financial Statement Data Sets (FSDS), quarterly zips from 2009 on. Page: <https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets>. Readme: <https://www.sec.gov/files/financial-statement-data-sets.pdf> (read in full on 2026-11-30, 312,788 bytes).

Each zip holds `sub.txt`, `num.txt`, `tag.txt`, `pre.txt` and `readme.htm`. The readme says UTF-8, tab-delimited, lines ended by `\n`, one header line. It says nothing about quoting; text fields contain quote characters, so quoting must be off. Only `sub.txt` and `num.txt` are loaded.

### 4.1 SUB: one row per filing

| Field | Readme says | Use | Trap |
|---|---|---|---|
| `adsh` | accession number, 20 characters, the key | filing key | |
| `cik` | registrant number | company key | a reorganised company gets a new number; histories are not joined |
| `name` | name as of the filing date | display | changes over time |
| `sic` | industry code as of the filing date, may be null | load filter, sector | changes over time, so always use the value of a filing known at T |
| `countryba` | country of the business address | load filter | may be null |
| `afs` | filer status at the time of submission: 1-LAF, 2-ACC, 3-SRA, 4-NON, 5-SML | reports | may be null |
| `fye` | fiscal year end `mmdd`, rounded to the nearest month end | fiscal calendar | may be null |
| `form` | submission type | load filter | 8-K and 6-K filings with statements are in the file too |
| `period` | balance sheet date, rounded to the nearest month end | fiscal calendar, current-period facts | rounded |
| `fy`, `fp` | fiscal year and period focus of the filing | not loaded | may be blank: both are blank for Freeport-McMoRan in the 2009q2 file |
| `filed` | filing date | known-at rule | can be adjusted later than, or earlier than, the acceptance date |
| `accepted` | acceptance date and time, no time zone stated | known-at rule | see 4.3 |
| `prevrpt` | "submission information was subsequently amended" | never loaded | filled in after the fact, so it leaks the future |
| `nciks` | number of registrants in the filing | cohort rule | a filing can cover eight companies |
| address, phone, EIN, `aciks`, `detail`, `instance`, `wksi` | | not loaded | |

### 4.2 NUM: one row per number on a primary statement

The unique key is `adsh, tag, version, ddate, qtrs, uom, segments, coreg`. All eight matter.

| Field | Readme says | Use | Trap |
|---|---|---|---|
| `tag` | name in a taxonomy | item map, section 6 | changes over time, for example in 2018 |
| `version` | taxonomy such as `us-gaap/2008`, or the accession number for a custom tag | keep only values that start with `us-gaap/` | a custom tag can have the same name as a standard tag |
| `ddate` | end date of the value, rounded to the nearest month end | period key | 2009-05-29 is stored as 2009-05-31 |
| `qtrs` | length in quarters, rounded to a whole number, 0 for a point in time | period key | 12 weeks and 17 weeks both become 1; 5 months becomes 2 |
| `uom` | unit | keep `USD` only | shares, pure and other currencies exist |
| `segments` | axis and member tags | keep blank only | added to the file in the December 2024 reprocessing; a non-blank row is a part of the company |
| `coreg` | co-registrant; null means the consolidated entity | keep blank only | a filing with several registrants; `coreg` was blank on every row of the 2009q2 file although one filing there has `nciks` = 8 |
| `value` | not scaled, four decimals, may be null | value | drop blanks, never turn a blank into zero |
| `footnote` | text | not loaded | may contain quote characters |

The data sets hold only numbers on the primary statements as rendered by SEC. They do not hold the notes. A fiscal fourth quarter printed in a note is therefore not in FSDS. It can be in the companyfacts API.

### 4.3 What the files look like (checked on 2026-11-30)

Two small files were opened: `2009q1.zip` (13,540 bytes, headings only) and `2009q2.zip` (144,894 bytes).

- The readme gives `accepted` as 19 characters. The files hold `2009-05-07 17:17:00.0`. The seconds are always zero in the 22 rows read. The value is rounded to the nearest minute. Three filings compared with their EDGAR index pages: 0000796343-09-000026 prints 21:16:46 and the file holds 21:17:00; 0000092380-09-000018 prints 17:51:39 and 17:52:00; 0001193125-09-096522 prints 18:50:18 and 18:50:00.
- The index page times and the file times agree, so the file time is New York time for those three. Three filings from one month are not proof. Section 17 has the 50-filing test.
- The submissions API gives `acceptanceDateTime` in UTC. Evidence: accession 0000878927-26-000031 is `2026-10-28T12:57:35.000Z` in the feed and 08:57:35 on its index page (New York is UTC-4 on that date); 0000878927-26-000033 is `2026-11-04T21:06:01.000Z` and 16:06:01 (UTC-5).
- 26 rows of `num.txt` in 2025q2 hold a tab inside a quoted `segments` name, so they have 11 fields instead of 10 (read on 2026-12-01). The surplus field comes after the cut segment, and that segment is not blank, so the rows are rejected as before.
- `2016q3.zip` holds almost no filing accepted from 2016-08-29 to 2016-09-27. The daily index lists 480 10-K and 10-Q filings of companies of the store on those 21 open days; the file holds 7 of them (CK-10, `reports/index_2016-08-15_2016-10-07.csv`). The missing numbers appear later, as comparatives; they are late, never early. The cohort of 2016-09-30 has 3 of the 455 companies concerned, the cohorts of 2015 and 2017 have 22 and 19.
- The 2009q2 file holds two 10-Q/A filings (Safeway, Southwest) without the original 10-Q. An original without XBRL is not in the data, so the first row can be later than the first time the number was public. Such rows are late, never early. The load window starts in 2011, after the first years of XBRL, to avoid most of them.

## 5. Data model

Schemas: `ref` (reference), `raw` (as loaded, append-only), `core` (the rules), `report` (cohort, panel).

```
create table ref.closed_day (
  day    date primary key,
  reason text not null,
  source text not null
);

create table ref.item (
  item  text primary key,
  kind  char(1) not null check (kind in ('F','S')),      -- flow or stock
  clock char(1) not null check (clock in ('Q','Y','I'))  -- section 13
);

create table ref.item_tag (
  item text     not null references ref.item,
  rank smallint not null,
  tag  text     not null unique,
  primary key (item, rank)
);

create table raw.batch (
  batch_id   int generated always as identity primary key,
  source     text        not null check (source in ('fsds','companyfacts','fixture')),
  name       text        not null,
  url        text        not null,
  sha256     char(64)    not null,
  bytes      bigint      not null,
  fetched_at timestamptz not null,
  loaded_at  timestamptz not null default now(),
  counts     jsonb       not null,
  unique (source, name, sha256)
);

create table raw.filing (
  filing_id  int generated always as identity primary key,
  adsh       char(20)  not null unique,
  cik        int       not null,
  name       text      not null,
  sic        smallint,
  countryba  char(2),
  afs        text,
  fye        char(4),
  form       text      not null,
  period     date      not null,
  filed      date      not null,
  accepted   timestamp not null,                         -- New York wall clock
  accepted_precision char(1) not null check (accepted_precision in ('m','s')),
  nciks      smallint  not null,
  batch_id   int       not null references raw.batch
);
create index on raw.filing (cik);

create table raw.num (
  filing_id int           not null references raw.filing,
  tag       text          not null,
  ddate     date          not null,
  qtrs      smallint      not null check (qtrs between 0 and 4),
  value     numeric(28,4) not null,
  primary key (filing_id, tag, ddate, qtrs)
);
```

- [DM-1] No table in `raw` or `core` has a column named `prevrpt`, `fy` or `fp`. A test reads `information_schema.columns`.
- [DM-2] `raw` is append-only. No code issues UPDATE or DELETE on `raw.filing` or `raw.num`, except the test database and the documented `--replace` path in section 15.
- `db migrate` keeps a ledger of the applied SQL files in `ref.applied_file`. A file of `sql/schema` must not change after it was applied. A change in `sql/core` or `sql/report` drops and rebuilds both schemas, so the cohorts are built again after it.
- [DM-3] Values are `numeric` in the database and `Decimal` in the oracle. Floating point starts at the panel (section 19).

Core relations (section 8):

| Relation | One row per | Columns |
|---|---|---|
| `core.filing_clock` (materialized view) | filing | filing_id, adsh, cik, form, period, fye, filed, accepted, known_date |
| `core.fact_version` (materialized view) | (cik, item, ddate, qtrs, filing) | cik, item, ddate, qtrs, value, filing_id, known_date, accepted, adsh |

- [DM-4] `core.fact_version` has a unique index on (cik, item, ddate, qtrs, known_date, accepted, adsh).
- [DM-5] Both views are refreshed after every load command, `filing_clock` first, if they exist (before step M2.3 they do not). A range load refreshes once, at the end.

Keep `known_date` per filing, not per number. In a trial with 4.3 million synthetic rows on this Mac, a refresh that computed it per number took 164 seconds. Computing it once per filing took 41 seconds in total (5 for the filings, 17 for the numbers, 19 for the index).

## 6. Items and tags

Twelve items, 22 tags. Rank 1 wins.

| Item | Kind | Clock | Tags in rank order |
|---|---|---|---|
| `revenue` | F | Q | Revenues; RevenueFromContractWithCustomerExcludingAssessedTax; RevenueFromContractWithCustomerIncludingAssessedTax; SalesRevenueNet |
| `cost_of_revenue` | F | Q | CostOfRevenue; CostOfGoodsAndServicesSold; CostOfGoodsSold |
| `operating_income` | F | Q | OperatingIncomeLoss |
| `net_income` | F | Q | NetIncomeLoss; ProfitLoss |
| `operating_cash_flow` | F | Y | NetCashProvidedByUsedInOperatingActivities; NetCashProvidedByUsedInOperatingActivitiesContinuingOperations |
| `capex` | F | Y | PaymentsToAcquirePropertyPlantAndEquipment; PaymentsToAcquireProductiveAssets |
| `total_assets` | S | I | Assets |
| `liabilities_and_equity` | S | I | LiabilitiesAndStockholdersEquity |
| `stockholders_equity` | S | I | StockholdersEquity; StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest |
| `cash` | S | I | CashAndCashEquivalentsAtCarryingValue |
| `receivables` | S | I | AccountsReceivableNetCurrent; ReceivablesNetCurrent |
| `inventory` | S | I | InventoryNet |

- [IT-1] The tag is chosen inside one filing: for (filing, item, ddate, qtrs) take the tag with the smallest rank that the filing reports. Different filings may resolve to different tags.
- [IT-2] A tag belongs to one item only (`unique` constraint).
- [IT-3] The file `reference/items.csv` holds this table. Changing it changes results, so a change needs a LOG line and a full refresh.

REAL example of why `Revenues` is first (2009q2 file):

| Filing | Tag | Period end | qtrs | Value |
|---|---|---|---|---|
| Adobe 0000796343-09-000026 | Revenues | 2009-05-31 | 1 | 704,673,000 |
| same | SalesRevenueGoodsNet | 2009-05-31 | 1 | 660,055,000 |
| same | SalesRevenueServicesNet | 2009-05-31 | 1 | 44,618,000 |

660,055,000 + 44,618,000 = 704,673,000. The goods tag alone would understate revenue, so it is not in the list. Forest Laboratories shows the same: Revenues 3,922,782,000 against SalesRevenueGoodsNet 3,636,055,000 for the year to 2009-03-31.

REAL example of a tag change: Microsoft reports revenue as SalesRevenueNet in the 10-Q accepted 2018-04-26 and as RevenueFromContractWithCustomerExcludingAssessedTax in the 10-K accepted 2018-08-03. Both must land in `revenue`.

Known weakness: a company that tags only SalesRevenueGoodsNet has no revenue here. Count such filings (check CK-5) and print the count. The same holds for tags outside the list, for example RegulatedAndUnregulatedOperatingRevenue, which Duke Energy uses in 2026 (companyconcept API, read on 2026-12-01). Many utilities are therefore missing from the cohorts; say so next to the sector tables.

## 7. Known-at rule (in `as_of.sql`)

Interface:

```
core.next_open_day(d date) returns date
core.known_date(accepted timestamp, filed date) returns date
```

Definitions.

- An open day is Monday to Friday and not in `ref.closed_day`.
- `next_open_day(d)` is the first open day after d.
- The cut-off is 17:30 New York time.

- [KA-1] If the acceptance time is before 17:30:00 and the acceptance day is open, the candidate is the acceptance day.
- [KA-2] Otherwise the candidate is `next_open_day(acceptance day)`.
- [KA-3] `known_date` is the later of the candidate and `filed`.
- [KA-4] 17:30:00 itself counts as after the cut-off. The file time is rounded to the minute, so 17:30:00 can stand for 17:30:29. Late is the safe side.
- [KA-5] The function reads only its arguments and `ref.closed_day`.
- [KA-6] A null argument gives a null result. The loader never stores such a row: a kept filing without `accepted`, `filed` or `period` aborts the batch and names the accession number (it did not happen in 64 files).

Why: Regulation S-T, 17 CFR 232.13(a)(2), dates a transmission that begins after 5:30 p.m. Eastern as of the next business day (<https://www.law.cornell.edu/cfr/text/17/232.13>). SEC's data page says some submissions that begin after 5:30 p.m. are disseminated the next business day (<https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data>). Paragraph (b) of the rule lets the filing date be adjusted, so `filed` can be earlier than the acceptance day; taking the later date handles that.

Cost of the rule: a filing that begins before 17:30 and is accepted after it is public the same evening. The rule dates it one open day late. That is stated in the README.

Worked examples (A to E are REAL rows of the 2009q2 file; F to K are TOY with real calendar days).

| | Filing | accepted | filed | known_date | Why |
|---|---|---|---|---|---|
| A | FirstEnergy 10-Q | Thu 2009-05-07 17:17 | 2009-05-07 | 2009-05-07 | before 17:30 |
| B | Adobe 10-Q | Thu 2009-06-25 21:17 | 2009-06-26 | 2009-06-26 | next open day |
| C | Western Union 10-Q | Fri 2009-05-01 18:50 | 2009-05-04 | 2009-05-04 | weekend |
| D | Southwest Airlines 10-Q/A | Tue 2009-04-28 17:52 | 2009-04-29 | 2009-04-29 | next open day |
| E | Papa John's 10-Q | Tue 2009-05-05 17:15 | 2009-05-05 | 2009-05-05 | before 17:30 |
| F | holiday and weekend | Thu 2026-07-02 18:00 | 2026-07-02 | 2026-07-06 | July 3 is closed, then a weekend |
| G | before the lock | Fri 2027-01-15 18:00 | 2027-01-15 | 2027-01-19 | weekend, then Martin Luther King Day on January 18 |
| H | one minute before | Wed 2026-11-04 17:29 | 2026-11-04 | 2026-11-04 | KA-1 |
| I | at the cut-off | Wed 2026-11-04 17:30 | 2026-11-04 | 2026-11-05 | KA-4 |
| J | Friday evening | Fri 2026-11-06 17:31 | 2026-11-06 | 2026-11-09 | weekend |
| K | filing date adjusted back | Wed 2026-11-04 09:00 | 2026-11-02 | 2026-11-04 | KA-3 |

Closed days come from `reference/edgar_closed_days.csv` (columns day, reason, source), 2011-01-01 to 2027-12-31, written by `asfiled fetch days`.

- Past days. EDGAR keeps one index file per business day. A Monday to Friday without a `form.YYYYMMDD.idx` was a closed day, with two corrections that were found when all 64 listings were read on 2026-12-01: some quarters of 2011 to 2014 hold `form.YYYYMMDD.idx.gz` instead, which counts too; and eleven weekdays without any index file were open, because EDGAR accepted filings on them. They are listed in `reference/edgar_open_days.csv` with one accession number each: 2013-06-14, 2014-12-31, 2016-03-31, 2016-06-30, 2023-07-06, 07 and 10 to 14. The resulting table has 186 closed days. The listings are small JSON files, one per quarter: `https://www.sec.gov/Archives/edgar/daily-index/{year}/QTR{n}/index.json`, 64 requests for 2011 to 2026. (The accessing-edgar-data page above describes these folders; robots.txt does not disallow them.) Days after the last listed file are not past days.
- Future days, to the end of 2027: kept in `reference/closed_days_future.csv` (same columns), transcribed from the EDGAR calendar page for the current year (<https://www.sec.gov/submit-filings/filer-support-resources/edgar-calendar>) and the OPM list (<https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/>). `fetch days` merges it in; where a listing exists, the listing wins.

Until `fetch days` has run, `reference/edgar_closed_days.csv` does not exist. Tests of sections 7 to 13 therefore use `tests/fixtures/closed_days.csv`, which is committed: the OPM federal holidays (observed days) of 2016 to 2021 and 2024 to 2027 without Inauguration Day, and the EDGAR closures named below. It is a fixture, not a statement about EDGAR, and no real load may use it.

A holiday list alone is not enough. Read from the listings on 2026-12-01: closed on 2012-12-24, 2018-12-05, 2018-12-24, 2024-12-24, 2025-01-09, 2025-12-24 and 2025-12-26, which are not federal holidays; open on 2012-10-29 and 2012-10-30; open on 2021-01-20, although OPM lists Inauguration Day. When January 1 is a Saturday, OPM prints the Friday before it under the later year: 2021-12-31 (EDGAR was closed) and 2027-12-31.

CK-6 compares the table with the store. A wrong row costs little: for a closure that is missing from the table KA-3 still has `filed`, and a day that is closed only in the table makes its filings one open day late.

## 8. Versions and `as_of`

Interface:

```
core.as_of(t date, ciks int[]) returns table (
  cik int, item text, ddate date, qtrs smallint,
  value numeric, adsh char(20),
  known_date date, value_since date, first_known date, n_versions int)
```

A version is one filing's number for a key (cik, item, ddate, qtrs). Versions of a key are ordered by (known_date, accepted, adsh), oldest first.

- [AO-1] Only versions with known_date on or before t count. Call them the known versions.
- [AO-2] A key with at least one known version gives exactly one row. Other keys give none.
- [AO-3] The row's `value`, `adsh` and `known_date` come from the last known version.
- [AO-4] `first_known` is the known_date of the first known version. `n_versions` is the number of known versions.
- [AO-5] `value_since` is the known_date of the first version in the last run of equal values. In words: start at the last known version and walk back while the value stays the same; `value_since` is the date of the earliest version reached.
- [AO-6] Equal means numerically equal. 100 and 100.0000 are equal.
- [AO-7] The result for `ciks` is the same as the full result restricted to those companies.
- [AO-8] A null date, a null array and an empty array each give zero rows. Do not mark the function STRICT and do not leave it VOLATILE, which is the default: PostgreSQL 16 inlines neither into the calling query (both tried with EXPLAIN on 16.13). The Python wrapper raises `ValueError` on a missing date. `core.quarters` and `core.ttm` follow the same rule for null and empty arguments.
- [AO-9] The result does not depend on load order, on row order, or on anything with known_date after t.

Invariants that tests hold it to: P1 to P7 in TESTING.md.

Ties. Two filings with the same known_date: the later `accepted` wins. Same `accepted`: the larger `adsh` in text order wins.

REAL example (Microsoft, CIK 789019, fiscal year ends June 30). Values in millions. Read from the companyconcept API on 2026-11-30; acceptance times from the index pages.

| Accession | Form | accepted | Reports |
|---|---|---|---|
| 0001193125-16-742796 | 10-Q | 2016-10-20 16:10:25 | quarter to 2016-09-30: 20,453 |
| 0001564590-17-000654 | 10-Q | 2017-01-26 16:13:28 | quarter to 2016-12-31: 24,090; half-year 44,543 |
| 0001564590-17-007547 | 10-Q | 2017-04-27 16:16:04 | quarter to 2017-03-31: 22,090; nine months 66,633; prior year 20,531 and 64,706 |
| 0001564590-17-014900 | 10-K | 2017-08-02 16:15:01 | year to 2017-06-30: 89,950; year to 2016-06-30: 85,320 |
| 0001564590-17-020171 | 10-Q | 2017-10-26 16:08:58 | quarter to 2017-09-30: 24,538; prior-year quarter, restated: 21,928 |
| 0001564590-18-001129 | 10-Q | 2018-01-31 16:10:10 | quarter to 2017-12-31: 28,918; half-year 53,456; prior year, restated: 25,826 and 47,754 |
| 0001564590-18-009307 | 10-Q | 2018-04-26 16:10:21 | quarter to 2018-03-31: 26,819; nine months 80,275; prior year, restated: 23,212 and 70,966 |
| 0001564590-18-019062 | 10-K | 2018-08-03 11:03:33 | year to 2018-06-30: 110,360; year to 2017-06-30, restated: 96,571; year to 2016-06-30, restated: 91,154 |

Fixture conventions, all fixtures made from this file: `countryba` US, `sic` 7372, `nciks` 1, `afs` 1-LAF, `uom` USD, `version` `us-gaap/` plus the year, values in dollars. The fixture rounds the acceptance times above to the nearest minute, as FSDS does (16:03:30 is a tie and is rounded up, as in 17); the filing date is the same day in all fourteen. Microsoft's numbers carry the tag SalesRevenueNet up to the 10-Q of 2018-04-26 and RevenueFromContractWithCustomerExcludingAssessedTax in the 10-K of 2018-08-03; Adobe's carry Revenues.

The other comparatives of these filings are left out of the fixture on purpose, to keep it small. The two numbers for 2016-03-31 are in, because section 10.2 needs them.

Cross-checks done on 2026-11-30: the income statement page of 0001564590-18-009307 (R2.htm) prints nine months 80,275 and 70,966; the one of 0001564590-17-014900 prints 89,950 and 85,320. All fourteen acceptance times and all numbers were read again on 2026-12-01 from the index pages and the companyconcept API.

Expected answers for (revenue, 2016-09-30, qtrs 1):

| T | value | known_date | value_since | first_known | n_versions |
|---|---|---|---|---|---|
| 2016-10-19 | none | | | | |
| 2016-10-20 | 20,453 | 2016-10-20 | 2016-10-20 | 2016-10-20 | 1 |
| 2017-10-25 | 20,453 | 2016-10-20 | 2016-10-20 | 2016-10-20 | 1 |
| 2017-10-26 | 21,928 | 2017-10-26 | 2017-10-26 | 2016-10-20 | 2 |
| 2018-08-03 | 21,928 | 2017-10-26 | 2017-10-26 | 2016-10-20 | 2 |

Expected answers for (revenue, 2017-06-30, qtrs 4): 89,950 at T = 2018-08-02 and 96,571 at T = 2018-08-03.

TOY example of `value_since` (Toy A, section 10.4): the 10-Q of 2020-05-07 repeats operating cash flow 10 for the quarter to 2019-03-31. At T = 2020-05-07 the row has value 10, known_date 2020-05-07, value_since 2019-05-06, first_known 2019-05-06, n_versions 2.

Performance. `as_of` for 300 companies at one date should take under 5 seconds on this Mac with the full store. Apply the company array in the first step of the query. In a trial on 4.3 million synthetic rows, a `quarters` query for 20 companies took 31 seconds when the company filter came last and 0.5 seconds when it came first.

## 9. Fiscal calendar and refusals (in `quarters.sql`)

Derive the calendar from dates, not from `fy` and `fp`.

- [FC-1] The fiscal year end month of a company at T is the month of `fye` in its most recent filing known at T that has one (order: known_date, accepted, adsh). A `fye` that does not start with 01 to 12 counts as none; none occurs in the 64 files.
- [FC-2] For a period end with month m and year end month e, let k be the number of months from e to m, 0 to 11. k = 3, 6, 9, 0 means fiscal quarter 1, 2, 3, 4. Any other k is off the calendar.
- [FC-3] The fiscal year label is the calendar year in which the fiscal year ends. (SEC's `fy` can differ for January and February year ends. Ours is by definition.)
- [FC-4] Refusal codes, in this order of priority:

| Code | Meaning |
|---|---|
| `no_fye` | no filing known at T has `fye` |
| `fye_changed` | among filings known at T whose `period` is later than 24 months before the company's latest known `period`: two different year end months, or any form 10-KT or 10-QT (or their amendments). "24 months before" steps by months to the month end, as in 10.1: for a latest period 2022-02-28 the limit is 2020-02-29 |
| `off_calendar` | k is not 0, 3, 6 or 9 |
| `missing_ytd` | a subtraction is needed and the shorter number was not known in time (QT-4) |
| `basis_unknown` | a subtraction is needed and the two numbers are not known to be on one basis (QT-8, QT-9) |

- [FC-5] A refused row has a null value and a code. The store never guesses. `mixed_basis` is false in a refused row. For the three calendar codes (`no_fye`, `fye_changed`, `off_calendar`) fy, fq, method and value_since are null too; for `missing_ytd` and `basis_unknown` they are filled in.

Expected mapping:

| fye | ddate | fiscal year | quarter |
|---|---|---|---|
| 1231 | 2019-03-31 | 2019 | 1 |
| 1231 | 2019-12-31 | 2019 | 4 |
| 1231 | 2019-08-31 | | refused, off_calendar |
| 0630 | 2016-09-30 | 2017 | 1 |
| 0630 | 2017-03-31 | 2017 | 3 |
| 1130 | 2025-08-31 | 2025 | 3 |
| 1130 | 2025-11-30 | 2025 | 4 |
| 0131 | 2019-04-30 | 2020 | 1 |
| 0131 | 2020-01-31 | 2020 | 4 |
| 0930 | 2026-12-31 | 2027 | 1 |
| 0228 | 2024-02-29 | 2024 | 4 |

A company with quarters of 12, 12, 12 and 16 weeks is refused by itself: 24 weeks from a late December start ends near June 13, which rounds to May 31, and k is 5. That is arithmetic, not a statement about a named filer.

## 10. Discrete quarters

Interface:

```
core.quarters(t date, ciks int[]) returns table (
  cik int, item text, fy int, fq int, ddate date,
  value numeric, method text, value_since date,
  mixed_basis boolean, reason text)
```

One row per (cik, item, ddate) for which at least one usable number is known at t. On an accepted calendar a number is usable if 10.1 names it for that fiscal quarter: the first choice, or the longer number of a subtraction. On a refused calendar any known number of that item at that date counts, so that the refusal is visible.

### 10.1 Which number

| Item kind | Fiscal quarter | First choice | Second choice |
|---|---|---|---|
| S | any | qtrs 0: `reported` | none |
| F | 1 | qtrs 1: `reported` | none |
| F | 2 | qtrs 1: `reported` | qtrs 2 at Q2 minus qtrs 1 at Q1: `ytd_diff` |
| F | 3 | qtrs 1: `reported` | qtrs 3 at Q3 minus qtrs 2 at Q2: `ytd_diff` |
| F | 4 | qtrs 4 at Q4 minus qtrs 3 at Q3: `fy_minus_ytd3` | none |

- [QT-1] The longer number is the one that `as_of(t)` returns.
- [QT-2] A three-month number printed for a fiscal fourth quarter (qtrs 1 at a year end) is ignored. Q4 is always year minus nine months.
- [QT-3] Same-vintage rule. The shorter number is the version that was last known on the longer number's `value_since` date. It is not the version last known at t.
- [QT-4] If no version of the shorter number was known on that date, the value is null and the code is `missing_ytd`.
- [QT-5] The row's `value_since` is the longer number's `value_since`.
- [QT-6] `mixed_basis` is true when the row is a subtraction and the shorter number known at t differs from the one used. It is a warning, not a refusal.
- [QT-7] For every `fy_minus_ytd3` row with a value, value plus the nine-month number used equals the year number exactly.
- [QT-8] Basis rule. Let a be the longer number's `value_since`. If on the day before a the longer number had an answer with another value, it was restated on a. Then the shorter number must have been restated too: its value known on a must differ from its value known on the earlier answer's `value_since` (not known then counts as different). If it does not differ, the value is null and the code is `basis_unknown`.
- [QT-9] The same for a new year. Let a year's number be first known on day a, and not restated since (`value_since` = `first_known` = a). If on that same day the previous fiscal year's number changed and the test of QT-8, applied to the previous year with day a, gives `basis_unknown`, the new year's Q4 is `basis_unknown` too: that 10-K is on another basis than the 10-Qs before it. If the previous year's number did not change on day a, or it or its nine months are not in the store, QT-9 does not apply. "Changed on day a" means that the answer at the end of a differs from the answer at the end of the day before; "not in the store" means not known on day a.

Period ends step by calendar months to the month end: three months before 2025-05-31 is 2025-02-28; three months after 2024-02-29 is 2024-05-31.

### 10.2 Why the same-vintage rule, and where it stops (REAL, Microsoft)

Take T = 2018-05-15. The year to 2017-06-30 is known as 89,950 (since 2017-08-02). The nine months to 2017-03-31 are known as 70,966 (restated on 2018-04-26; they were 66,633).

| Rule | Fourth quarter of fiscal 2017 |
|---|---|
| year known at T minus nine months known at T | 89,950 - 70,966 = 18,984, a number Microsoft never reported |
| same vintage | 89,950 - 66,633 = 23,317, the number in the 10-K of 2017-08-02 |

At T = 2018-08-03 the year becomes 96,571 and the nine months known that day are 70,966, so Q4 is 25,605. The 10-K accepted that day prints 25,605 for the quarter.

Expected rows (millions):

| T | fy, fq | value | method | value_since | mixed_basis |
|---|---|---|---|---|---|
| 2017-08-02 | 2016, 4 | 20,614 | fy_minus_ytd3 | 2017-08-02 | false |
| 2018-02-15 | 2017, 4 | 23,317 | fy_minus_ytd3 | 2017-08-02 | false |
| 2018-05-15 | 2017, 4 | 23,317 | fy_minus_ytd3 | 2017-08-02 | true |
| 2018-08-02 | 2017, 4 | 23,317 | fy_minus_ytd3 | 2017-08-02 | true |
| 2018-08-03 | 2017, 4 | 25,605 | fy_minus_ytd3 | 2018-08-03 | false |
| 2018-08-03 | 2018, 4 | 30,085 | fy_minus_ytd3 | 2018-08-03 | false |
| 2018-08-03 | 2016, 4 | null, basis_unknown | fy_minus_ytd3 | 2018-08-03 | false |

Why QT-8. The 10-K of 2018-08-03 restates the year to 2016-06-30 from 85,320 to 91,154. The nine months to 2016-03-31 (64,706) were last printed on 2017-04-27 and never restated. 91,154 - 64,706 = 26,448 is again a number Microsoft never reported: the 10-K of 2017-08-02 prints 20,614 for that quarter. No filing gives the quarter on the new basis, so the store refuses it. (In the fixture the year to 2016-06-30 is first known on 2017-08-02, because the 10-K of July 2016 is not in it. In the full store the answer at 2018-08-03 is the same.)

What the two rules cost and what they cannot see:

- A refusal stays until the year's number changes again. The store does not go back to 20,614, and a later change of the nine months alone does not end the refusal.
- A company with a refused Q4 in its last 12 quarters leaves the cohort (CO-3) and the panel (PN-1). The number of such companies is printed by year.
- The rules see that numbers changed, not why. A correction of the year alone is refused although it may be right, and so is a filer that only changes from thousands to millions (AO-6 compares exact numbers). Two restatements that fall together can pass. QT-9 looks at fourth quarters only. CK-7 and CK-8 count what is left.

### 10.3 A clean case (REAL, Adobe, CIK 796343, fiscal year ends near November 30, millions)

| Accession | Form | accepted | Reports |
|---|---|---|---|
| 0000796343-24-000208 | 10-Q | 2024-09-25 16:01:59 | nine months to 2024-08-30: 15,899; quarter 5,408 |
| 0000796343-25-000004 | 10-K | 2025-01-13 16:02:17 | year to 2024-11-29: 21,505; year to 2023-12-01: 19,409 |
| 0000796343-25-000059 | 10-Q | 2025-03-26 16:03:42 | quarter to 2025-02-28: 5,714; prior year 5,182 |
| 0000796343-25-000073 | 10-Q | 2025-06-25 16:02:29 | quarter to 2025-05-30: 5,873; half-year 11,587; prior year 5,309 and 10,491 |
| 0000796343-25-000107 | 10-Q | 2025-09-24 16:03:30 | quarter to 2025-08-29: 5,988; nine months 17,575; prior year 5,408 and 15,899 |
| 0000796343-26-000003 | 10-K | 2026-01-15 17:01:55 | year to 2025-11-28: 23,769; prior years 21,505 and 19,409 |

Actual period ends are Fridays. The store holds month ends (2024-08-31, 2024-11-30, 2025-02-28, 2025-05-31, 2025-08-31, 2025-11-30). In the fixture the year to 2023-12-01 has ddate 2023-11-30.

| T | Fiscal 2025 Q4 | Trailing twelve months |
|---|---|---|
| 2025-12-31 | none | 23,181 at 2025-08-31 |
| 2026-01-14 | none | 23,181 at 2025-08-31 |
| 2026-01-15 | 23,769 - 17,575 = 6,194 | 23,769 at 2025-11-30 |

Fiscal 2024 Q4 is 21,505 - 15,899 = 5,606 at every T from 2025-01-13.

### 10.4 Toy A (TOY, company 1, fye 1231)

Closed days used: 2019-11-11 and the other 2019 and 2020 federal holidays. Accession numbers are `0000000001-19-000001` to `0000000001-19-000006` in the order A1 to A6.

| Key | Form | period | accepted | filed | known_date | Numbers (tag item: period end, qtrs = value) |
|---|---|---|---|---|---|---|
| A1 | 10-Q | 2019-03-31 | 2019-05-06 16:05 | 2019-05-06 | 2019-05-06 | revenue 2019-03-31, 1 = 100; cash flow 2019-03-31, 1 = 10 |
| A2 | 10-Q | 2019-06-30 | 2019-08-05 17:31 | 2019-08-06 | 2019-08-06 | revenue 2019-06-30, 1 = 110 and 2 = 210; cash flow 2019-06-30, 2 = 25 |
| A3 | 10-Q | 2019-09-30 | Fri 2019-11-08 18:10 | 2019-11-12 | 2019-11-12 | revenue 2019-09-30, 1 = 120 and 3 = 330; cash flow 2019-09-30, 3 = 45 |
| A4 | 10-K | 2019-12-31 | 2020-02-20 16:30 | 2020-02-20 | 2020-02-20 | revenue 2019-12-31, 4 = 470; cash flow 2019-12-31, 4 = 70 |
| A5 | 10-Q | 2020-03-31 | 2020-05-07 16:05 | 2020-05-07 | 2020-05-07 | revenue 2020-03-31, 1 = 90 and 2019-03-31, 1 = 98 (restated); cash flow 2020-03-31, 1 = 8 and 2019-03-31, 1 = 10 |
| A6 | 10-K/A | 2019-12-31 | 2020-06-15 09:00 | 2020-06-15 | 2020-06-15 | revenue 2019-12-31, 4 = 460 |

Expected revenue and cash flow quarters:

| T | Revenue Q1 | Q2 | Q3 | Q4 2019 | Q1 2020 | Cash flow Q1 | Q2 | Q3 | Q4 2019 | Q1 2020 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2019-08-05 | 100 | | | | | 10 | | | | |
| 2019-08-06 | 100 | 110 | | | | 10 | 15 | | | |
| 2019-11-11 | 100 | 110 | | | | 10 | 15 | | | |
| 2019-11-12 | 100 | 110 | 120 | | | 10 | 15 | 20 | | |
| 2020-02-19 | 100 | 110 | 120 | | | 10 | 15 | 20 | | |
| 2020-02-20 | 100 | 110 | 120 | 140 | | 10 | 15 | 20 | 25 | |
| 2020-05-07 | 98 | 110 | 120 | 140 | 90 | 10 | 15 | 20 | 25 | 8 |
| 2020-06-15 | 98 | 110 | 120 | refused | 90 | 10 | 15 | 20 | 25 | 8 |

Refused: null with `basis_unknown` (QT-8). The 10-K/A changes the year from 470 to 460 and the nine months stay 330. 460 - 330 = 130 would put the whole correction into the fourth quarter, and nobody reported that.

### 10.5 Toy calendar companies (TOY)

The date after the form is the acceptance date. Every filing below is accepted at 16:05 and filed the same day; its `period` is the first period end in its list. Accession numbers count up from `000000000N-19-000001` for company N.

| Company | Facts | Expected at T = 2020-12-31 |
|---|---|---|
| 2, fye 0131 | 10-Q 2019-06-06: revenue 2019-04-30, 1 = 50; 10-K 2020-03-20: revenue 2020-01-31, 4 = 230 | fiscal 2020 Q1 = 50; fiscal 2020 Q4 null, `missing_ytd` |
| 3, fye 1231 | 10-Q 2019-05-06: revenue 2019-03-31, 1 = 12; 10-Q 2019-08-05: revenue 2019-06-30, 1 = 12; 10-Q 2019-10-07: revenue 2019-08-31, 1 = 12 | Q1 = 12, Q2 = 12, 2019-08-31 null with `off_calendar` |
| 4 | 10-Q 2020-08-05, fye 1231: revenue 2020-06-30, 1 = 40; 10-KT 2020-11-30, fye 0930: revenue 2020-09-30, 3 = 120 | both rows null with `fye_changed` |

Company 5, fye 1231, sells a division in the fourth quarter of 2020. Its 10-K drops the division from 2020 and from 2019. Its 10-Qs before that did not.

| Filing | Accepted | Revenue |
|---|---|---|
| 10-Q | 2019-11-05 | 2019-09-30: 1 = 100, 3 = 300 |
| 10-K | 2020-02-20 | 2019-12-31: 4 = 400 |
| 10-Q | 2020-11-05 | 2020-09-30: 1 = 110, 3 = 330; 2019-09-30: 1 = 100, 3 = 300 |
| 10-K | 2021-02-19 | 2020-12-31: 4 = 240; 2019-12-31: 4 = 220 |
| 10-Q | 2021-11-05 | 2021-09-30: 1 = 60, 3 = 180; 2020-09-30: 1 = 60, 3 = 175 |

| T | 2019 Q3 | 2019 Q4 | 2020 Q3 | 2020 Q4 | 2021 Q3 |
|---|---|---|---|---|---|
| 2020-02-20 | 100 | 100 | | | |
| 2021-02-18 | 100 | 100 | 110 | | |
| 2021-02-19 | 100 | `basis_unknown` (QT-8) | 110 | `basis_unknown` (QT-9) | |
| 2021-11-05 | 100 | `basis_unknown` | 60 | `basis_unknown` | 60 |

Without QT-8 and QT-9 the two fourth quarters would be 220 - 300 = -80 and 240 - 330 = -90: negative revenue.

## 11. Trailing twelve months

Interface:

```
core.ttm(t date, ciks int[], the_item text) returns table (
  cik int, ddate date, value numeric, method text,
  rollforward numeric, basis_break boolean, reason text)
```

One row per company. `ddate` is the latest quarter end that `core.quarters(t)` lists for the item without a calendar code (reason null, `missing_ytd` or `basis_unknown`). An older quarter is never shown in place of a refused newer one.

- [TT-1] If that quarter is a fiscal Q4, the value is the year number from `as_of(t)` and the method is `fy`, also when the discrete Q4 is refused.
- [TT-2] Otherwise the value is the sum of the four discrete quarters that end at that date and 3, 6 and 9 months before it, and the method is `sum4`.
- [TT-3] If any of the four is missing or refused, the value is null and the reason is `missing_quarter`. Method, rollforward and basis_break are null in such a row.
- [TT-4] `rollforward` is last fiscal year plus year-to-date minus prior year-to-date, all from `as_of(t)`. It is a check, never the answer. Null for method `fy` or when a part is missing.
- [TT-5] `basis_break` is true when `rollforward` is not null and differs from the value. It means a comparative was restated and the parts are not on one basis.
- [TT-6] Defined for flow items only; a stock item gives zero rows.

Expected (millions for the real companies):

| Company | T | value | method | rollforward | basis_break |
|---|---|---|---|---|---|
| Toy A | 2019-11-12 | null, missing_quarter | | | |
| Toy A | 2020-02-20 | 470 | fy | null | false |
| Toy A | 2020-05-07 | 460 | sum4 | 462 | true |
| Toy A | 2020-06-15 | null, missing_quarter (Q4 refused) | | | |
| Toy company 2 | 2020-12-31 | 230 | fy | null | false |
| Microsoft | 2018-02-15 | 98,863 | sum4 | 95,652 | true |
| Microsoft | 2018-05-15 | 103,592 | sum4 | 99,259 | true |
| Microsoft | 2018-08-03 | 110,360 | fy | null | false |
| Adobe | 2025-12-31 | 23,181 | sum4 | 23,181 | false |
| Adobe | 2026-01-15 | 23,769 | fy | null | false |

Worked out for Microsoft at 2018-05-15: 23,317 + 24,538 + 28,918 + 26,819 = 103,592. Roll-forward: 89,950 + 80,275 - 70,966 = 99,259. The gap, 4,333, is exactly 23,317 - 18,984.

## 12. Oracle

A slow, separate implementation of the same rules in plain Python. It exists to disagree with the SQL.

Interface:

```
@dataclass(frozen=True)
class Filing:
    adsh: str; cik: int; form: str; period: date
    fye: str | None; filed: date; accepted: datetime

@dataclass(frozen=True)
class Fact:
    adsh: str; tag: str; ddate: date; qtrs: int; value: Decimal

Key = tuple[int, str, date, int]                       # cik, item, ddate, qtrs
Answer = tuple[Decimal, str, date, date, date, int]    # value, adsh, known_date, value_since, first_known, n_versions

def read_fsds(folder: Path, item_tags: Mapping[str, tuple[str, int]]) -> tuple[list[Filing], list[Fact]]

class Oracle:
    def __init__(self, filings, facts, item_tags, closed_days) -> None
    def known_date(self, adsh: str) -> date
    def as_of(self, t: date, ciks: Collection[int]) -> dict[Key, Answer]
    def quarters(self, t: date, ciks: Collection[int]) -> list[Quarter]
    def ttm(self, t: date, cik: int, item: str) -> Ttm | None
```

`Quarter` and `Ttm` carry the same fields as the SQL rows.

- [OR-1] It reads `sub.txt` and `num.txt` by itself and applies the filter of section 15 by itself. It does not read the database.
- [OR-2] It imports only the standard library. No pandas, no NumPy, no SQL, nothing from the other modules of this package.
- [OR-3] It uses `Decimal` and compares exactly. No tolerance.
- [OR-4] It is written from this file and the published interface, separately from the SQL and without reading `sql/core/`.
- [OR-5] Speed does not matter. 20 companies at 10 dates within 60 seconds is enough.
- [OR-6] A second row with the same (adsh, tag, ddate, qtrs) and another value: none of the rows of that key is kept (LD-5); with the same value it is kept once. A fact of an unknown adsh raises `KeyError`.

Limit of the idea: both versions come from one specification. Agreement does not prove the specification. The golden file, transcribed from the filing documents (TESTING.md section 7), is the check on the specification.

## 13. Leak table

How wrong are the shortcuts that people use instead of acceptance times?

### 13.1 Current-period facts

A current-period fact is the first version of (cik, item, ddate) in a filing whose `period` equals `ddate`, with this duration: clock I: qtrs 0. Clock Q: qtrs 4 if the form starts with 10-K, else qtrs 1. Clock Y: the largest qtrs from 1 to 4 that the filing has for that item and date. There is one fact per (cik, item, ddate), from the first such filing; filings without that duration are skipped. `is_annual` is "the form starts with 10-K", for every clock. `first_value` and `first_known` belong to the key over all its versions, so an earlier comparative counts.

Interface:

```
core.leak_facts(ciks int[]) returns table (
  cik int, item text, ddate date, qtrs smallint, is_annual boolean,
  first_value numeric, first_known date, last_value numeric, last_since date)
core.leak_table(ciks int[], d0 date, d1 date) returns table (
  clock text, cells bigint, differ bigint,
  early_period bigint, late_period bigint, other_value bigint,
  facts bigint, early_facts bigint, median_days_early numeric, p90_days_early numeric)
```

`first_*` come from the first version of the key. `last_*` come from the last version in the whole store (`last_since` is its value_since).

### 13.2 Clocks

| Clock | A period becomes visible on | Value shown at date T |
|---|---|---|
| `truth` | first_known | the version known at T |
| `period_end` | ddate | the version known at T, or first_value if none is known yet |
| `plus_45_90` | ddate + 45 days, or + 90 days if is_annual | same as period_end |
| `latest_value` | first_known | last_value |
| `both` | ddate | last_value |

`both` is what a table of today's numbers keyed by period end gives. It is printed as an extra row.

### 13.3 Cells and answers

Grid: T is the last calendar day of each month from d0 to d1. Companies: all companies that were ever in a cohort (section 18). Items: all twelve.

At (company, item, T), a clock's answer is (ddate, value) of the current-period fact with the latest ddate among those visible at T, or nothing.

- [LK-1] A cell counts only if T is on or after the company's first known_date in the store and no later than its last known_date plus 92 days, and at least one of the two answers (truth, clock) is not nothing.
- [LK-2] A cell differs if the two answers are not identical, nulls included.
- [LK-3] A differing cell is one of: `early_period` (clock ddate later than truth ddate, or truth is nothing), `late_period` (clock ddate earlier, or clock is nothing), `other_value` (same ddate, different value).
- [LK-4] differ = early_period + late_period + other_value.
- With null or empty `ciks` the table has four rows of zeros. "In the store" in LK-1 means that the company has a filing, with or without a listed item.

### 13.4 Days

Per current-period fact, not per cell. All current-period facts of the companies count, not only those between d0 and d1.

- `period_end`, `plus_45_90`, `both`: days early = first_known minus the visible date. A fact is early if that is above zero.
- `latest_value`: days early = last_since minus first_known, for facts where last_value differs from first_value. A fact is early if the values differ.
- `median_days_early` and `p90_days_early` are taken over early facts only, with linear interpolation between ranks (PostgreSQL's continuous percentile). With no early fact they are null. `early_facts / facts` is printed next to them.

### 13.5 TOY example

Company 6, fye 1231, revenue only. Each filing is accepted at 16:05 on its known_date and filed the same day; accession numbers `0000000006-19-000001` to `-000003`. (Not company 1: the end-to-end test loads all fixtures into one database.)

| Filing | period | known_date | Numbers |
|---|---|---|---|
| 10-Q | 2020-03-31 | 2020-05-08 | qtrs 1 = 100 |
| 10-Q | 2020-06-30 | 2020-08-07 | qtrs 1 = 110, qtrs 2 = 210 |
| 10-Q/A | 2020-06-30 | 2020-09-15 | qtrs 1 = 105, qtrs 2 = 205 |

Grid 2020-05-31 to 2020-10-31, six cells, all counted.

| T | truth | period_end | plus_45_90 | latest_value | both |
|---|---|---|---|---|---|
| 05-31 | Q1 100 | Q1 100 | Q1 100 | Q1 100 | Q1 100 |
| 06-30 | Q1 100 | Q2 110 | Q1 100 | Q1 100 | Q2 105 |
| 07-31 | Q1 100 | Q2 110 | Q1 100 | Q1 100 | Q2 105 |
| 08-31 | Q2 110 | Q2 110 | Q2 110 | Q2 105 | Q2 105 |
| 09-30 | Q2 105 | Q2 105 | Q2 105 | Q2 105 | Q2 105 |
| 10-31 | Q2 105 | Q2 105 | Q2 105 | Q2 105 | Q2 105 |

| Clock | differ | early_period | late_period | other_value | early_facts of 2 | median days early |
|---|---|---|---|---|---|---|
| period_end | 2 of 6 | 2 | 0 | 0 | 2 | 38 |
| plus_45_90 | 0 of 6 | 0 | 0 | 0 | 0 (both are 7 days late) | none |
| latest_value | 1 of 6 | 0 | 0 | 1 | 1 | 39 |
| both | 3 of 6 | 2 | 0 | 1 | 2 | 38 |

REAL check: Adobe's year to 2025-11-28 has ddate 2025-11-30 and known_date 2026-01-15. `period_end` shows it 46 days early. `plus_45_90` shows it on 2026-02-28, 44 days late.

## 14. Downloader

Input: a quarter such as `2026q3`. Output: one zip in `ASFILED_DATA_DIR/raw/`, one row in `manifest/fsds.csv`.

- URL: `https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip`.
- [DL-1] Standard library only (`urllib.request`). One request at a time. At least 0.5 seconds between request starts. SEC's limit is 10 requests a second across all machines.
- [DL-2] Headers: `User-Agent: $SEC_USER_AGENT`, `Accept-Encoding: gzip, deflate` for JSON. This User-Agent holds a contact and goes to www.sec.gov and data.sec.gov only.
- [DL-3] Retry up to 5 times on 429, 5xx and network errors, with exponential backoff (base 2 s, cap 60 s) and full jitter. Honour `Retry-After`. Never retry 400, 401, 403, 404.
- [DL-4] On 403 stop at once and explain: the User-Agent is missing or the address is blocked for about 10 minutes. (A request with a generic client name got 403 on 2026-11-30.)
- [DL-5] Stream to `*.part`, compute SHA-256 while streaming, compare the length, then rename.
- [DL-6] Refuse to start with less than 3 GB free on the disk.
- [DL-7] Never download two zips without loading and deleting the first, unless `--keep` is given.
- [DL-8] Never request a path that robots.txt disallows. On www.sec.gov `/cgi-bin` is disallowed, `/Archives/edgar/data` is allowed, `/Archives/edgar/daily-index` and `/files` are not mentioned; data.sec.gov had no robots.txt (404) on 2026-12-01.

## 15. Loader

Input: one zip. Output: rows in `raw.batch`, `raw.filing`, `raw.num`, refreshed views, a manifest row.

Steps: read `sub.txt` from the zip without extracting it; keep filings; stream `num.txt`; keep numbers; COPY into the tables inside one transaction; refresh the views (DM-5); write counts.

- [LD-1] Parse with tab as the delimiter and quoting off. A row of `num.txt` may have surplus fields (4.3); a row with fewer fields than the header, or any other number of fields in `sub.txt`, aborts the batch. Never use a CSV default dialect. `num.txt` footnotes contain quote characters.
- [LD-2] Keep a filing if all hold. The first failing rule is its reject reason, in this order.

| Order | Reason | Rule |
|---|---|---|
| 1 | `form` | form is 10-K, 10-Q, 10-K/A, 10-Q/A, 10-KT, 10-QT, 10-KT/A or 10-QT/A |
| 2 | `not_us` | `countryba` is `US` |
| 3 | `no_sic` | `sic` is not null |
| 4 | `financial` | `sic` is not between 6000 and 6799 |
| 5 | `already_loaded` | its accession number is not in `raw.filing` yet (loader only; it can be there from the API, AP-10) |

- [LD-3] Keep a number if all hold. Same order rule.

| Order | Reason | Rule |
|---|---|---|
| 1 | `filing_not_kept` | its filing was kept |
| 2 | `tag_not_in_list` | tag is one of the 22 |
| 3 | `not_us_gaap` | version starts with `us-gaap/` |
| 4 | `not_usd` | uom is `USD` |
| 5 | `segments` | segments is blank |
| 6 | `coreg` | coreg is blank |
| 7 | `blank_value` | value is not blank |
| 8 | `long_duration` | qtrs is 0 to 4 |
| 9 | `two_values` | no other row of the file gives the same (filing, tag, ddate, qtrs) another value (LD-5; a rule about several rows, counted last) |

- [LD-4] Reject counts by reason plus kept equals rows read, for both files.
- [LD-5] Two numbers of one file that pass rules 1 to 8 with the same (filing, tag, ddate, qtrs) and different values: none of the rows of that key is kept, each is counted as `two_values`, and the key is printed without its values. The rest of the file is loaded. More than 25 such keys in one file: abort the batch. Same value: keep one and count it as `duplicate_same`. Why: 2012q1 breaks the key of SEC's own readme (4.2) once, in 149,427 numbers (cash at the end of 2008 in one 10-K for 2011); choosing one of the two would be a guess.
- [LD-6] Loading the same (source, name, sha256) again changes nothing and exits 0.
- [LD-7] A file with a known name and a new sha256 means SEC reposted it: stop and print both hashes. `--replace` loads it only after the counts were compared and the comparison is in LOG.md (the command looks for the new hash there). The old rows are deleted in the same transaction and LOG.md gets a line.
- [LD-8] `accepted` loses its `.0` suffix and is stored without a time zone. `accepted_precision` is `m`.
- [LD-9] One transaction per zip. A crash leaves no rows.

Acceptance on the real file `2009q2.zip` (SHA-256 `09d38a3fdea044be2728488ecb000fef8b5220fda805c601d2337afd1da333a8`, 144,894 bytes, as served on 2026-11-30):

| Count | Expected |
|---|---|
| sub rows read, kept | 22, 19 |
| rejected filings | form 2 (an 8-K and a 6-K), not_us 1 |
| num rows read, kept | 3,999, 405 |
| rejected numbers | filing_not_kept 646, tag_not_in_list 2,818, not_us_gaap 94, segments 36, all others 0 |
| `core.fact_version` rows | 399 |
| by item | capex 35, cash 68, cost_of_revenue 19, inventory 14, liabilities_and_equity 32, net_income 39, operating_cash_flow 35, operating_income 32, receivables 22, revenue 37, stockholders_equity 34, total_assets 32 |
| filings kept with no revenue item | 2 (Xerox, Freeport-McMoRan) |
| (filing, date) pairs with both total_assets and liabilities_and_equity | 32, all equal |

The 19 filings of 2009 may stay in the main store. They are outside every analysis window (full-store tests, leak grid, cohorts and panel start later).

## 16. API loader for the newest quarter

Why: filings accepted after the last business day of a quarter are in the next quarterly file. The September-quarter 10-Qs (filed from October 2026) are in `2026q4.zip`, which has no printed posting date. The forecasts need them for both locks (section 27).

Sources, one request per company each: `https://data.sec.gov/submissions/CIK##########.json` (times, forms, 8-K items) and `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json` (values). About 600 requests for 300 companies.

- [AP-1] Use only accession numbers that are not in `raw.filing` already.
- [AP-2] `accepted` = `acceptanceDateTime` (UTC) converted to America/New_York, stored without zone, precision `s`. Then the same `core.known_date`.
- [AP-3] `ddate` = fact `end` rounded to the nearest month end. A tie goes to the earlier month end and is logged. SEC does the same: of 37 facts with such an end date in the cached companyfacts of the 300 cohort companies, 35 (two companies, period ends of 15 April and 15 June) are in the quarterly files, all at the earlier month end (measured on 2026-12-01; the first text said later, and check CK-4 found the difference: Wolverine, 0000110471-14-000008, end 2013-06-15, `ddate` 2013-05-31). A tie in February was not seen.
- [AP-4] `qtrs` = round((end - start + 1 day) / 91.3125); 0 for a fact without `start`.
- [AP-5] Keep us-gaap, USD, the 22 tags, and only facts whose accession number is a filing with a form of LD-2 (the `form` of a fact can be another one, for example 8-K). Load every period the filing prints, not only the newest: QT-8 and QT-9 need the comparatives. Companyfacts holds only facts that apply to the whole entity, so there is no segments filter.
- [AP-6] Ignore `fy`, `fp` and `frame`. They describe the filing or today's choice, not the fact. `frame` marks one filing per period, chosen later, so it leaks. The frames API must never be used.
- [AP-7] Companyfacts includes numbers from notes. For `revenue`, use the tag that won in the company's last three FSDS filings. If the new filing does not have that tag, or the last three filings with revenue do not share one winning tag (`revenue_tag_unclear`), put the filing on the manual list `reports/api_manual.csv` and do not guess. Two different values that round to one key: for revenue the filing goes on the manual list, for other items the key is dropped and counted.
- [AP-8] Comparative check: the prior-year number in the new 10-Q must equal the stored value of last year's quarter, and the prior-year number in a new 10-K must equal the stored value of last year's year (both with the same `qtrs`), or the filing goes on the manual list. (A true restatement is accepted with a note in `reports/api_manual.csv` that names the filing.) The prior-year number is the revenue of `qtrs` 1 for a 10-Q and `qtrs` 4 for a 10-K; a missing number on either side goes on the list too; year-to-date comparatives are compared where both sides have them. Decisions in the list: `accept`, `tag:NAME`, `skip`, each with a note.
- [AP-9] `form`, `filed` (filingDate), `accepted` and `period` (reportDate, rounded like ddate) come from the submissions file. `sic`, `fye`, `countryba`, `afs` and `nciks` are copied from the company's latest filing already in `raw.filing`. The submissions file holds today's values and does not round: on 2026-12-01 its `fiscalYearEnd` was 0103 for Johnson & Johnson, 0102 for Snap-on and 1127 for Adobe, where FSDS rounds to 1231 and 1130. Taking 0103 as it is would turn a December company into a January company and refuse it as `fye_changed`.
- [AP-10] The first source of a filing stays. When a quarterly file is loaded later (2026q4, 2027q1) and holds a filing that came from the API, that filing is counted as `already_loaded`, its numbers are compared with the stored ones, and differences are printed, never replaced. Otherwise the inputs of a published forecast would change under it.

- [AP-11] Only the companies of the cohort 2026-09-30 are fetched. A company of an older cohort that is not in this one gets no new filings, so a training label that first became known after 2026-09-30 stays missing for it. Such rows are counted as `no_outcome` with reason `not_fetched`. Both locks are treated alike.
- The window of new filings is `filingDate` from 2026-10-01 on, so that a filing accepted on the evening of 2026-09-30 is not lost.
- [AP-12] A filing on the manual list is decided before the lock or left out of it. One that is decided later is loaded then, is named in the next lock's `manifest.json`, and never changes a published forecast.

Rounding vectors:

| end | ddate | | start, end | days | qtrs |
|---|---|---|---|---|---|
| 2009-05-29 | 2009-05-31 | | 2024-11-30, 2025-08-29 | 273 | 3 |
| 2009-03-27 | 2009-03-31 | | 2023-12-02, 2024-11-29 | 364 | 4 |
| 2025-11-28 | 2025-11-30 | | 2025-05-31, 2025-08-29 | 91 | 1 |
| 2021-10-02 | 2021-09-30 | | 2016-07-02, 2016-09-30 | 91 | 1 |
| 2023-01-01 | 2022-12-31 | | 84 days | 84 | 1 |
| 2024-02-15 | 2024-02-29 | | 168 days | 168 | 2 |
| 2024-02-14 | 2024-01-31 | | 252 days | 252 | 3 |
| 2023-02-14 | 2023-01-31 (tie) | | 153 days (5 months) | 153 | 2 |
| 2026-06-13 | 2026-05-31 | | 371 days (53 weeks) | 371 | 4 |

If `2026q4.zip` is posted before the January lock, load it into the test database and compare it with the API rows. Print the differences. Do not switch sources for that lock.

## 17. Checks

| ID | Check | Pass rule |
|---|---|---|
| CK-1 | 10-K and 10-Q filings kept per quarter file | no quarter more than 10% below the same quarter a year earlier; otherwise list it and compare with the submissions feed. (Zip sizes fell from 113 to 119 MB in 2024 to 58 to 81 MB in 2025q4 to 2026q3.) |
| CK-2 | total_assets equals liabilities_and_equity per (filing, ddate) | print the share and a class of every miss by size; list every miss above 1 dollar |
| CK-3 | time zone | 50 filings drawn with a fixed seed, 25 in summer time and 25 in winter time, from 2012 on: FSDS `accepted` equals the submissions time in New York, rounded to the nearest minute, 50 of 50. Until it passes, no claim finer than a day |
| CK-4 | second SEC feed | default 2,000 values: the first 100 companies of the 2026-09-30 cohort in digest order, 20 values each drawn by a fixed seed, spread over items; equal means same accession, same tag, same rounded period, exact value. Every other value gets one class: `value` (another value for that period), `period` (the same value in another period of the filing), `only_fsds` (the feed has no such fact). `only_api` (a fact that the quarterly file lacks) cannot occur in this draw, because companyfacts holds the notes too |
| CK-5 | filings with no revenue item; filings whose only revenue tag is SalesRevenueGoodsNet | print counts by year. The goods-only count is made at load, because that tag is not stored (`raw.batch.counts`); the five files that were loaded before the count existed have none (2009q2, 2025q2, 2025q3, 2026q2, 2026q3) |
| CK-6 | open days without a filing in the store; filings accepted on closed days; weekdays where the daily index and the OPM list differ | each explained or fixed |
| CK-7 | Q1 + Q2 + Q3 equals nine months, per company and year, as known at the 10-K date; derived revenue quarters at or below zero; refused rows by code and year | print the shares; list misses |
| CK-8 | Q4 against companyfacts | for 2012 to 2020, 10-K notes often carry a three-month Q4 fact; compare with `fy_minus_ytd3`; print the share that agree |
| CK-10 | daily index of a range of days against the store: 10-K and 10-Q filings (no amendments) of companies that have a filing within 200 days of the range, or of one cohort | print filings listed, stored and missing per day; list every missing filing. Used when CK-1 or CK-6 shows a hole, and for the newest quarter before a lock |

Commands: CK-1 `check counts`, CK-2 `check identity`, CK-3 `check tz`, CK-4 `check feed2`, CK-5 `check tags`, CK-6 `check days`, CK-7 and CK-8 `check quarters`, CK-10 `check index`. Each writes `reports/NAME.csv` with the commit of the code in the last column. CK-3, CK-4, CK-8 and CK-10 call SEC, within the limits of section 14; the others read the database only.

- [CK-9] A check never changes data. It prints a table and writes it to `reports/`.

Wording: CK-4 is "a second SEC feed". Both feeds come from the same XBRL filings. It is not independent.

## 18. Cohort

Built in M2.7, after the full history is loaded, and before any back-test is run. Evaluated with `core.*` functions at the cohort date S, so it uses only facts known at S.

Cohort dates: 30 September of 2014 to 2026 (13 cohorts). The cohort in force at origin T is the one with the latest S on or before T.

Eligible at S:

| ID | Rule |
|---|---|
| CO-1 | a 10-K became known in the 15 months up to S |
| CO-2 | non-financial US filer (guaranteed by the load filter) |
| CO-3 | no refusal code for `revenue` in the last 12 fiscal quarters |
| CO-4 | 12 consecutive discrete revenue quarters are known at S, and the last one ends no more than 150 days before S |
| CO-5 | revenue over the last four of those quarters is at least 100,000,000 dollars, and all 12 quarters are above zero |
| CO-6 | `nciks` is 1 in the latest 10-K known at S |

Interface (`sql/report/cohort.sql`): `report.cohort_candidates(s)` with the first rule each company fails, `report.cohort(s, max_companies default 300)`, `report.cohort_counts(s)`, and `report.cohort_build(s, max_companies)`, which fills `report.cohort_member` and `report.cohort_count`. "Ever in a cohort" is every `cik` in `report.cohort_member`.

How the rules are read: CO-1 and CO-6 look at form 10-K itself, not at amendments or transition reports. The 15 months of CO-1 are open at their start (known_date after the month end 15 months before S). The last 12 fiscal quarters of CO-3 are the 36 months up to the latest revenue row listed, refused rows included; a company without any revenue row fails CO-4. Terciles are `ntile(3)` by revenue, ties by `cik`.

Selection: order the eligible companies by the hexadecimal SHA-256 of the text `{cik padded to 10 digits}:as-filed-cohort-v1`, ascending. Take the first 300, or all if fewer.

The order is fixed forever, so a company stays in as long as it is eligible, and nobody can pick companies after seeing results. Companies that later disappear stay in the cohorts they were in.

Hash vectors (first 16 hex digits):

| cik | digest |
|---|---|
| 878927 | b375dbd4b5c4807b |
| 796343 | a2d24d6ee62debfe |
| 789019 | 2338f46dab15eb6a |
| 1668397 | 823012712dea1cf6 |
| 9092 | b9804427a5105917 |

Sector, by the SIC code of the latest filing known at S. First match wins.

| Order | Sector | SIC |
|---|---|---|
| 1 | health | 2833-2836, 3841-3851, 8000-8099, 8731 |
| 2 | technology | 3570-3579, 3660-3699, 7370-7379 |
| 3 | mining_construction | 1000-1799 |
| 4 | manufacturing_nondurable | 2000-3199 |
| 5 | manufacturing_durable | 3200-3999 |
| 6 | transport_utilities | 4000-4999 |
| 7 | trade | 5000-5999 |
| 8 | services_other | everything else that was loaded |

Size group: terciles of the last-four-quarter revenue inside the cohort (`small`, `mid`, `large`).

Output: `reports/cohort_{S}.csv` with cik, name, sic, sector, size_group, revenue, digest; and `reports/cohort_counts.csv` with the number eligible and the number that fail each rule first.

## 19. Panel

One row per (origin T, company) that can be forecast.

Origins: the 10th of January, April, July and October (the grid origins), and one extra origin, 2026-12-10 (section 27.7).

| Use | Origins | Count |
|---|---|---|
| panel rows | 2014-10-10 to 2026-10-10 | 49 |
| burn-in forecasts (only for intervals) | 2016-01-10 to 2017-10-10 | 8 |
| scored back-test | 2018-01-10 to 2026-10-10 | 36 |
| live, like for like | 2027-01-10 | 1 |
| live, early lock, extra origin, not a back-test origin | 2026-12-10 | 1 |

A company in force at T has a row if:

- [PN-1] L is the latest quarter end with a known, non-null discrete revenue at T, and the 12 quarters ending at L are all known.
- [PN-2] The target is the fiscal quarter that ends three months after L. By the definition of L its discrete revenue is not known at T.
- [PN-3] The target quarter end is between T minus 75 days and T plus 55 days. Otherwise the row is dropped as `stale` or `too_far` and counted.
- [PN-4] The scale (section 25) exists and is positive.

Notation at (T, c): y is the longest unbroken run of non-null discrete revenue quarters that ends at L, three months apart, back to the first gap or refused quarter (at least 12, PN-1). y1 is the revenue of the quarter ending at L, y2 the one before, and so on. y4 is the same fiscal quarter one year before the target. d_k = y_k - y_(k+4). s is the scale.

| Feature | Formula | If missing |
|---|---|---|
| f1 to f4 | d_1/s, d_2/s, d_3/s, d_4/s | never missing |
| f5 | (y1+y2+y3+y4 - y5-y6-y7-y8) / (y5+y6+y7+y8) | never missing |
| f6 | (receivables at L - receivables one year before L) / y1 | null |
| f7 | (inventory at L - inventory one year before L) / y1 | null |
| f8 | (operating income of the quarter ending at L) / y1 minus (operating income of the quarter one year before) / y5 | null |
| f9 | log10(y1+y2+y3+y4) | never missing |
| f10 | days from L to `first_known` of the revenue number at L that 10.1 uses (the longer number of a subtraction), from `core.as_of(T)` | never missing |
| f11 to f18 | sector, one column each | never missing |
| f19 to f22 | fiscal quarter of the target, one column each | never missing |
| f23 to f25 | 1 if f6, f7, f8 is missing (ridge only) | |

f1 to f8 are clipped to [-5, 5]. Trees get nulls as NaN. Ridge gets 0 and f23 to f25.

Every number in the row comes from `core.as_of`, `core.quarters` or `core.ttm` called with t = T.

Label: y0 is the target quarter's discrete revenue when it first became known. D is the first date on which `core.quarters(D, ...)` gives a non-null value for the target; the label is that value and `label_known` = D. Labels are never updated by later restatements. A label at or below zero is not used (reason `nonpositive`): no company in a cohort has such revenue, so it is a subtraction across bases that QT-8 and QT-9 did not see. A company with no label by the end of the data gets `no_outcome` with a reason (no later filing, late, refused, nonpositive, not_fetched). The end of the data is the date D of `backtest --data-through D`; a label with `label_known` after D does not exist for that run.

Training target: z = (y0 - y4) / s, with y4 and s as known at T. In training only, z is clipped to [-5, 5].

- [PN-5] Adding, changing or deleting any fact with known_date after T changes no column of any row with origin T except the label columns (test P10).
- [PN-6] `label_known` is later than T for every row.
- [PN-7] Rows are sorted by (T, cik). The panel file is written with a SHA-256.
- [PN-8] Rows of the extra origin are in their own file (`panel_2026-12-10`), never in the grid panel. For that origin the cohort in force, PN-1 to PN-6, the features and the label are defined exactly as for a grid origin.

## 20. One-line rules and the Foster model (`rules.py`)

Input `y`: consecutive discrete quarters as known at T, oldest first. `y[-1]` is the last known quarter. The target is the next quarter, so the same quarter last year is `y[-4]`.

```
def last_year(y: Sequence[float]) -> float
def last_year_growth(y: Sequence[float], lo: float = 0.5, hi: float = 2.0) -> float
def foster_ar1(y: Sequence[float], window: int = 20, min_pairs: int = 10,
               phi_cap: float = 0.9) -> tuple[float, float, float]     # forecast, phi, delta
```

| Model | Forecast |
|---|---|
| `last_year` | y4 |
| `growth` (function `last_year_growth`) | y4 times the latest growth y1/y5; growth is limited to [lo, hi] |
| `foster` (function `foster_ar1`) | y4 + phi (y1 - y5) + delta |

The five models are named `last_year`, `growth`, `foster`, `ridge` and `trees` in every file and table.

`foster` is Foster (1977), The Accounting Review 52(1), 1-21, DOI 10.2308/tar-4493420: an AR(1) on seasonal differences. Only the last `window` values of y are used; older ones are ignored. Let d_t = y_t - y_(t-4) inside them (20 values give 16 differences and 15 pairs). phi and delta are the ordinary least squares slope and intercept of d_t on d_(t-1) over all consecutive pairs.

- [RU-1] Fewer than `min_pairs` pairs, or zero variance in d_(t-1): return the `last_year` forecast with phi = 0 and delta = 0.
- [RU-2] phi is limited to [-phi_cap, phi_cap]; delta is then recomputed as mean(d_t) - phi * mean(d_(t-1)).
- [RU-3] `growth` with y5 <= 0: return the `last_year` forecast.
- [RU-4] Too few quarters (fewer than 5 for `growth`, fewer than 4 for `last_year`): `ValueError`.
- [RU-5] No input is changed. Forecasts below zero become zero in the harness, not here.

Every fallback and every limit that binds is counted by the harness and printed.

TOY example. y = 100, 200, 300, 400, 110, 206, 304, 403, 112.5. The target is the second quarter of year 3.

| Step | Value |
|---|---|
| d | 10, 6, 4, 3, 2.5 |
| pairs (d_(t-1), d_t) | (10, 6), (6, 4), (4, 3), (3, 2.5) |
| phi, delta (min_pairs = 4) | 0.5, 1.0 |
| `last_year` | 206 |
| `growth` | 206 * 112.5 / 110 = 210.681818... |
| `foster` | 206 + 0.5 * 2.5 + 1 = 208.25 |
| `foster` with the default min_pairs | 206 (fallback) |

## 21. Ridge (`ridge.py`)

```
@dataclass(frozen=True)
class RidgeFit:
    mean: np.ndarray; std: np.ndarray; coef: np.ndarray; intercept: float

def fit_ridge(X: np.ndarray, y: np.ndarray, alpha: float, standardize: bool = True) -> RidgeFit
def predict_ridge(fit: RidgeFit, X: np.ndarray) -> np.ndarray
```

Objective, as in scikit-learn: minimise ||y - b - Xw||^2 + alpha ||w||^2. The intercept b is not penalised. With centred columns and centred y, the solution of (X'X + alpha I) w = X'y, and b = mean(y) - mean(x) . w.

- [RG-1] `standardize=True`: centre each column, divide by its population standard deviation (ddof 0). A column with zero deviation is divided by 1. Coefficients are stored for the standardised columns, with `mean` and `std`, so that prediction repeats the same step.
- [RG-2] `alpha < 0`, NaN or infinity in X or y, or fewer than 2 rows: `ValueError`.
- [RG-3] At alpha = 0, columns that are linearly dependent raise `numpy.linalg.LinAlgError`. Dependent means that `numpy.linalg.matrix_rank` of the centred (and, if asked, scaled) columns is below their number. Do not wait for the solver to notice: on this Mac `numpy.linalg.solve` returned numbers without an error for two identical columns in 50 of 200 random trials, and for three columns with two identical in 179 of 200. No pseudo-inverse.
- [RG-4] Match scikit-learn `Ridge(alpha, solver="cholesky")`, with a `StandardScaler` in front when `standardize=True`, to 1e-8 relative on predictions, for 100 random problems.

Hand examples (standardize = False):

| X | y | alpha | w | b |
|---|---|---|---|---|
| 0, 1, 2, 3 | 1, 3, 5, 7 | 5 | 1 | 2.5 |
| same | same | 20 | 0.4 | 3.4 |
| rows (1,2), (2,0), (3,4), (4,2) | 1, 2, 3, 4 | 1 | 0.82, 0.04 | 0.37 |
| same | same | 2 | 0.696970, 0.060606 | 0.636364 |

Second example, worked out: the centred X'X is [[5, 2], [2, 8]] and X'y is [5, 2]. With alpha = 1 solve [[6, 2], [2, 9]] w = [5, 2]: w = (41/50, 2/50).

## 22. Boosted trees

scikit-learn `HistGradientBoostingRegressor`, `loss="absolute_error"`, `max_iter=200`, `min_samples_leaf=50`, `l2_regularization=1.0`, `early_stopping=False`, `random_state=0`.

Grid of six: `max_leaf_nodes` in {7, 15, 31} and `learning_rate` in {0.05, 0.10}. Nothing else is tuned.

- [BT-1] Run with `OMP_NUM_THREADS=1` for the back-test and the lock, so that a rerun gives the same bytes. Record the platform.

## 23. Walk-forward harness

For each origin T in order:

1. Training rows R(T): panel rows with origin before T and `label_known` on or before T.
2. If R(T) has fewer than 500 rows (a parameter, lowered only in tests), `ridge` and `trees` make no forecast at T.
3. Tuning: let V be the last 4 origins in R(T) and v the first of them. Fit every grid point on rows of R(T) with origin before v and `label_known` on or before v; score mean |z_hat - z| on the rows of V, with z not clipped. Take the best. Ties go to the stronger setting (larger alpha; fewer leaves; smaller learning rate). If the fitting part has fewer than 300 rows, use the defaults alpha = 10, 7 leaves, rate 0.05.
4. Refit on all of R(T).
5. Forecast every panel row with origin T. For `ridge` and `trees`: y_hat = y4 + s * z_hat. All models: floor at 0.
6. Store: origin, cik, model, forecast, chosen setting, number of training rows, fallbacks.

Ridge grid: alpha in {0.1, 1, 10, 100, 1000}.

- [WF-1] No training row has `label_known` after T (P11).
- [WF-2] Scaling, clipping limits and tuning use training rows only.
- [WF-3] Features of a training row are those of its own origin, not recomputed at T.
- [WF-4] Multiplying every fact with known_date after T by 10 leaves the forecasts at T identical to the last byte (P10).
- [WF-5] Two runs give the same file hash.
- [WF-6] Models see the same rows. The common sample is the set of rows where all five models have a forecast and a label exists.
- [WF-7] Training rows, tuning origins and calibration origins are always grid origins. A row or forecast of the extra origin never enters R(T), V or the calibration set of any origin, and never enters a back-test table. Adding or removing the extra origin changes no byte of any grid forecast.
- [WF-8] A back-test with a later D gives the same forecasts for every (origin, cik, model) as one with an earlier D, for the origins of the earlier one; only outcomes are added. Each run writes D into its files. The first run on real data keeps its files; a later run writes into its own folder `reports/backtest_{D}/`. Same means equal as written in the files, in every field but the outcomes, with one exception (section 32, no. 33): if the `platform` that the two runs record in their `backtest_run.json` differs in `system`, `machine` or `numpy`, the `forecast`, `lo80`, `hi80` and `width` of a `ridge` line may each differ by up to 1e-9 of the larger magnitude. Every other model and every other field stays exact, and everything stays exact when both runs record the same platform or either records none.

The primary model is `ridge` and the baseline is `last_year`. Both were chosen on 2026-11-30, before any data was loaded. All five are always printed.

## 24. Intervals (in `scorecard.py`)

80% intervals by split conformal prediction on scaled residuals, one tail at a time.

For model m at origin T: take the forecasts of m at the 8 grid origins before T (fewer if fewer exist), those whose `label_known` is on or before T. Residual r = (y0 - y_hat) / s, with s from that origin. Pool all companies. Let n be their number and r_(1) <= ... <= r_(n) the sorted values.

- lower rank = floor(0.10 * (n + 1)), upper rank = ceil(0.90 * (n + 1)), ranks counted from 1.
- offsets: L = r_(lower rank), U = r_(upper rank).
- interval for a new forecast with scale s: [max(0, y_hat + s L), y_hat + s U].

```
def conformal_offsets(residuals: np.ndarray, level: float = 0.80, min_n: int = 200) -> tuple[float, float]
```

- [IV-1] For level v the tail is (1 - v)/2. Ranks are exact. In floating point (1 - 0.8)/2 is 0.09999999999999998, and a rank computed from it is one too small whenever n + 1 is a multiple of 10 (n = 9, 19, 99, 299 in the table).
- [IV-2] n < min_n, or a rank below 1 or above n: `ValueError`. The harness then prints no interval.
- [IV-3] NaN in residuals: `ValueError`.

| n | lower rank | upper rank |
|---|---|---|
| 9 | 1 | 9 |
| 19 | 2 | 18 |
| 99 | 10 | 90 |
| 200 | 20 | 181 |
| 299 | 30 | 270 |

Example: residuals -0.9, -0.8, ..., 0.9 (19 values), min_n = 1: L = -0.8, U = 0.8. With y_hat = 208.25 and s = 5.1 the interval is [204.17, 212.33].

The coverage promise of conformal prediction needs exchangeable errors (Angelopoulos and Bates, <https://arxiv.org/abs/2107.07511>). Quarterly errors share shocks, so the promise does not hold here. Coverage is measured, never claimed. Mean scaled width, (U - L), is printed next to it, because a wide interval can always cover.

## 25. Scorecard (`scorecard.py`)

```
def seasonal_scale(y: Sequence[float], m: int = 4, max_diffs: int = 16, min_diffs: int = 8) -> float
def scaled_errors(actual, forecast, scale) -> np.ndarray          # |actual - forecast| / scale
def mase(q) -> float                                              # mean of scaled errors
def relative_error(actual, forecast, last_year) -> np.ndarray     # 100 |actual - forecast| / last_year
def win_rate(q_model, q_base) -> float
def conformal_offsets(...)                                        # section 24
def coverage(actual, lo, hi) -> float
def group_table(rows, by) -> list[dict]
```

- Scale: mean of |y_t - y_(t-4)| over the last `max_diffs` seasonal differences known at T. This is the seasonal form of Hyndman and Koehler's scaled error (<https://otexts.com/fpp3/accuracy.html>, <https://robjhyndman.com/papers/mase.pdf>), with the in-sample part computed from what was known at T.
- MASE: mean of |error| / scale over company-quarters. Below 1 means better than the in-sample one-line rule.
- Relative error: |error| as a percentage of the same quarter last year. Easier to read without statistics.
- Win rate: share of rows where the model's scaled error is smaller than the baseline's; a tie counts one half.
- Coverage: share of actual values with lo <= actual <= hi.

- [SC-1] Fewer than `min_diffs` differences, or a scale at or below 0.001 times mean |y|: `InsufficientHistory` (subclass of `ValueError`).
- [SC-2] `scaled_errors` raises on NaN, on a scale <= 0 and on unequal lengths.
- [SC-3] An empty input raises; it never returns NaN.
- [SC-4] `group_table` prints the number of rows and the number of companies per group. A group with fewer than 30 rows prints the count and no statistic.
- [SC-5] Coverage treats both ends as inside.

Example (continues section 20): scale = (10 + 6 + 4 + 3 + 2.5) / 5 = 5.1 with min_diffs = 5. Actual 210.

| Model | Forecast | Scaled error | Relative error % |
|---|---|---|---|
| `last_year` | 206 | 4 / 5.1 = 0.784314 | 1.941748 |
| `growth` | 210.681818 | 0.133690 | 0.330980 |
| `foster` | 208.25 | 0.343137 | 0.849515 |

MASE over the three as if they were three rows: 0.420380. Win rate of `foster` against `last_year` on this row: 1.0.

Printed tables: overall; by sector; by size group; by calendar year; each with all five models. See MEASUREMENT.md.

## 26. Bootstrap (`bootstrap.py`)

Errors of one quarter move together, and errors of one company move together. Both are resampled. This is the pigeonhole bootstrap (Owen 2007, <https://arxiv.org/abs/0712.1111>).

```
@dataclass(frozen=True)
class BootResult:
    point: float; lo: float; hi: float
    n_origins: int; n_companies: int; n_cells: int; n_discarded: int

def weighted_mean(delta: np.ndarray, origins: np.ndarray, companies: np.ndarray) -> float
def two_way(delta: np.ndarray, n_boot: int = 2000, seed: int = 20270110) -> BootResult
def one_way_companies(delta: np.ndarray, n_boot: int = 2000, seed: int = 20270110) -> BootResult
```

`delta` has one row per origin and one column per company; NaN where there is no forecast. The value is the baseline's scaled error minus the model's, so above zero means the model is better.

One draw: pick as many origins as there are rows, with replacement, then as many companies as there are columns, with replacement. A cell's weight is how often its origin was drawn times how often its company was drawn. The statistic is the weighted mean over cells that are not NaN.

- [BS-1] `point` is the plain mean over cells that are not NaN.
- [BS-2] `lo`, `hi` are the 2.5 and 97.5 percentiles of the draws (linear interpolation, NumPy's default).
- [BS-3] Random numbers: `numpy.random.Generator(numpy.random.PCG64(seed))`; in each draw first `integers(0, O, size=O)` for origins, then `integers(0, C, size=C)` for companies.
- [BS-4] A draw with total weight zero is discarded, not replaced, and counted.
- [BS-5] All cells NaN: `ValueError`.
- [BS-6] `one_way_companies` resamples companies only. It is for the single live quarter and its output is labelled "company sampling only; a shared shock of that quarter is not covered".

Hand examples with delta = [[-1.0, 2.0, NaN], [0.5, -0.5, 1.5]]:

| Origins drawn | Companies drawn | Weighted mean |
|---|---|---|
| 0, 0 | 1, 1, 2 | 8 / 4 = 2.0 |
| 0, 1 | 0, 2, 2 | 2.5 / 4 = 0.625 |
| 1, 1 | 2, 2, 1 | 5 / 6 = 0.833333 (this is the first draw with seed 7) |

`two_way(delta, n_boot=1000, seed=7)` gives point 0.5, lo -1.0, hi 2.0, 9 draws discarded.

Why not resample companies only: in a simulation with 36 origins, 300 companies, a quarter shock of 0.3, a company effect of 0.1, noise of 1.0 and a true difference of zero, nominal 95% intervals covered zero in 29% of 400 runs when only companies were resampled and in 93% when both were (throwaway run, 2026-11-30, 300 draws each). A second program with other seeds gave 35% and 94% on 2026-12-01; the normal approximation for companies only is 33%. The same simulation is test BS-T5.

Sensitivity, printed once: resample origins in blocks of four consecutive origins (in `report.py`, same statistic).

## 27. Lock and score

### 27.1 Rules first

There are two locks: the early lock `lock-2026-12` (information date 2026-12-10, section 27.7) and the like-for-like lock `lock-2027-01` (information date 2027-01-10). One rules file covers the back-test and both: `docs/rules/PREREG.md` is committed before the first back-test run on real data. It copies, from this file, the cohort rule, origins, models, grids, primary model, metrics, interval, bootstrap, exclusions, the two information dates and file formats, and the commit hash of the code. After that commit a change needs a new dated section in the same file, never an edit. `lock` accepts only an information date that the file names (a `--dry-run` accepts any).

### 27.2 Information date and publication of `lock-2027-01`

- Information date: 2027-01-10 (a Sunday). Every input is `as_of(2027-01-10)`. The last EDGAR day before it is Friday 2027-01-08.
- Publication target: Saturday 2027-01-16. Limit: Sunday 2027-01-17. Hard stop: Monday 2027-01-18, 23:59 New York. January 18 is Martin Luther King Day, so EDGAR is closed; filings resume on January 19.
- The run can happen on any day from January 11, with the same result, because the information date is fixed. (Later API filings may be in the store; they are not visible at the information date.)
- Missed: the early lock stays as it is; lock the next quarter. Information date 2027-04-10, publication by 2027-04-17, tag `lock-2027-04`.

### 27.3 Exclusions at publication

The rules are the same for both locks. A cohort company is excluded if any of these holds.

| Reason | Rule |
|---|---|
| `already_reported_filing` | a 10-Q or 10-K that covers the target quarter was accepted before publication |
| `already_reported_8k` | an 8-K whose `items` contain 2.02 was accepted after the target quarter end and before publication |
| `no_panel_row` | refused calendar, missing lags, stale, too far, no scale |

Item 2.02 of Form 8-K covers any public announcement of results for a completed quarter (<https://www.sec.gov/files/form8-k.pdf>). The exclusion check runs again within two hours before publication, and its output with acceptance times is one of the assets. Monthly or mid-quarter updates under items 7.01 or 8.01 do not exclude a company; they are listed in `exclusions.csv` with reason `note_701_801`, because the models use only financial statements. The window for a note is: accepted after L (the last known quarter end) and before publication. An 8-K with item 2.02 accepted in that window but on or before the target quarter end reports an earlier quarter, or is a preliminary number for an unfinished one. It does not exclude; if it was accepted after the filing that made L known, it is listed as `note_202_before_end`.

### 27.4 Assets of a release (`lock-2026-12`, `lock-2027-01`)

| File | Contents |
|---|---|
| `forecasts.csv` | info_date, cik, name, sector, size_group, last_known_quarter_end, target_quarter_end, target_fy, target_fq, model, point_usd, lo80_usd, hi80_usd, scale_usd, last_year_usd, n_train, setting |
| `cohort_2026-09-30.csv` | the cohort with digests |
| `exclusions.csv` | cik, name, reason, accession, accepted_new_york |
| `prereg.md` | copy of `docs/rules/PREREG.md` |
| `backtest.csv` | the back-test tables at lock time, with data through the information date |
| `manifest.json` | information date, data through, git commit, uv.lock hash, database counts, batch hashes, panel hash, platform, command lines |
| `SHA256SUMS` | hash of every other file |

### 27.5 Making the release hard to change

The commands are for `lock-2027-01`. For the early lock replace the tag by `lock-2026-12`, the date by 2026-12-10 and the folder by `release/lock-2026-12`. Publishing needs the repository owner's account.

1. Repository Settings, section Releases: select "Enable release immutability". It applies only to releases published after that (<https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/establish-provenance-and-integrity/prevent-release-changes>). CHECK: that the setting is shown for this repository.
2. Commit and push everything. `git status` is clean.
3. `git tag lock-2027-01 && git push origin lock-2027-01`.
4. `gh release create lock-2027-01 --draft --verify-tag --title "Forecasts locked, information date 2027-01-10" --notes-file release/lock-2027-01/NOTES.md release/lock-2027-01/*.csv release/lock-2027-01/prereg.md release/lock-2027-01/manifest.json release/lock-2027-01/SHA256SUMS`
5. Read the draft in the browser. Then `gh release edit lock-2027-01 --draft=false`.
6. `gh release view lock-2027-01 --json tagName,publishedAt,isImmutable,targetCommitish,assets` and save the output in `reports/lock-2027-01.json`.
7. `gh release verify lock-2027-01`.

What GitHub then locks: the tag and the assets. Title and notes stay editable, so nothing that matters goes in the notes. The evidence of time is `publishedAt`, set by GitHub's server. `created_at` is the date of the commit, which anyone can set. A bare git tag proves nothing about time.

An error found after publication is never fixed in place. Publish `lock-2027-01-erratum` (or `lock-2026-12-erratum`) with the reason and score both.

### 27.6 Scoring

The dates and rules are the same for both locks. Each lock is scored in its own file.

- First score: Saturday 2027-03-20. Ten-K deadlines for a December year end fall on 2027-03-01 (large accelerated, 60 days), 2027-03-16 (accelerated, 75 days) and 2027-03-31 (others, 90 days) (<https://www.sec.gov/files/form10-k.pdf>).
- Final score: Saturday 2027-04-17, which adds January and February quarter ends.
- Actual value: the target quarter's discrete revenue when it first became known, from the API loader (or `2027q1.zip` when posted).
- Output: `reports/score-2026-12.csv`, `reports/score-2027-01.csv` and the tables in MEASUREMENT.md, including the companies with no outcome and why.

### 27.7 Early lock, information date 2026-12-10

An extra origin, T = 2026-12-10 (a Thursday). It predicts the next unreported quarter of each company of the cohort, and it is published before the results. It is not one of the 49 panel origins or the 36 scored origins, so it is reported on its own line. Everything in sections 16, 18 to 26 and 27.1 to 27.6 applies. These points fix what those sections leave open for this date.

- [EL-1] Cohort: 2026-09-30, the latest cohort date on or before T. It is built from facts known at 2026-09-30, which the quarter files up to 2026q3 hold in full.
- [EL-2] Data: the quarter files up to 2026q3 and the API filings of section 16, accepted from 2026-10-01. The fetch starts on 2026-12-11 or later, so that filings accepted before 17:30 on 2026-12-10 are in the feed. Every input is `as_of(2026-12-10)`.
- [EL-3] Target: by PN-2, the fiscal quarter that ends three months after the last quarter known at T. By PN-3 its end lies between 2026-09-26 and 2027-02-03: month ends from 2026-09-30 to 2027-01-31 are kept, 2026-08-31 and earlier are `stale`, 2027-02-28 and later are `too_far`. For a company whose quarter to 2026-09-30 is known, the target is the quarter to 2026-12-31, which has not ended yet.
- [EL-4] Unreported: the exclusions of 27.3, with publication time as the limit. For a target that ends after publication neither `already_reported` rule can apply. A company that has published its results by 8-K but not yet filed the 10-Q or 10-K is excluded.
- [EL-5] Training rows: grid origins up to 2026-10-10 with `label_known` on or before T. Tuning origins V: 2026-01-10, 2026-04-10, 2026-07-10, 2026-10-10. Calibration origins: the eight from 2025-01-10 to 2026-10-10. Training, tuning and calibration never use the extra origin (WF-7).
- [EL-6] Features: the formulas of section 19 with t = T, the sector and size group of the cohort, and the scale from differences known at T. Nothing in them depends on the month of T.
- [EL-7] Publication target: Saturday 2026-12-12. Hard stop: Sunday 2026-12-13, 23:59 New York. EDGAR accepts nothing from Friday 22:00 to Monday 06:00, so an exclusion check made on that weekend is complete. If the stop is missed there is no early lock and no other date replaces it; the next lock is 2027-01-10. It is also missed, whatever the date, if P10, P11 or WF-1 to WF-8 is not green.
- [EL-8] Reporting: its own table and its own line, never pooled with the back-test and never pooled with `lock-2027-01`. Both locks forecast the same quarter of most companies (every company with L = 2026-09-30 at both dates), so they are not two independent draws. The number of (cik, target) pairs in both is printed. The bootstrap is `one_way_companies`, labelled as in BS-6.
- [EL-9] Why it is not like for like with the 36 origins: it lies two months after a grid origin and one month before the next, so targets are earlier in their life (mostly three weeks before the quarter end instead of ten days after it), the mix of fiscal year ends among the forecast companies is another one, and the labels of the newest training origin have had 61 days to arrive instead of 90 to 92. Accuracy and coverage of the back-test are therefore not a promise for it.
- [EL-10] Labels and scores: section 19 and 27.6, with the first score on 2027-03-20 and the final score on 2027-04-17.

## 28. Workbook

Later milestone (PLAN.md M1). Nothing of it exists, and nothing else in this repository depends on it.

File `excel/as-filed-model.xlsx`. It is built by a script, `uv run asfiled workbook build`, from `reference/workbook_inputs.csv` (one row per number, with its filing link) and a driver table. The script writes live formulas, not results: every figure outside the Inputs and Drivers tabs is a formula, so a reader can trace it and change an input. No add-ins, no copied template. Building it twice from the same inputs gives the same cell contents.

openpyxl writes formulas and does not calculate them. A check counts as "shows 0" only after a spreadsheet program has recalculated the file; the program and its version are written next to the result. Nothing is claimed about which program opened the file or who checked it until that has happened and LOG.md has the date.

### 28.1 Company

Selection rule, applied in this order:

1. One reportable segment in the latest 10-K and 10-Q.
2. Fiscal year ends on December 31 exactly (not a 52/53-week year).
3. Fourth-quarter results were first published after January 20 in each of the last three years (8-K item 2.02 in the submissions feed).
4. US filer, five years of 10-Ks on EDGAR, no merger above 10% of assets in those years.
5. How it makes money can be said in two sentences.

Three candidates to check. This is not a recommendation.

| Company | CIK | What was read (2026-11-30, 2026-12-01) | Still to check |
|---|---|---|---|
| Old Dominion Freight Line | 878927 | SIC 4213 Trucking (No Local); fiscal year end 1231; NumberOfReportableSegments = 1 (10-Q for 2026-09-30); 8-K item 2.02 accepted 2026-02-04 08:35:12; 10-K accepted 2026-02-24 16:28:07 | CHECK: rule 3 for 2024 and 2025; rule 4 |
| Medpace Holdings | 1668397 | SIC 8731 Commercial Physical and Biological Research; fiscal year end 1231; NumberOfReportableSegments = 1; 8-K item 2.02 accepted 2026-02-09 16:15:22; 10-K accepted 2026-02-10 16:03:32 | CHECK: rule 3 for 2024 and 2025; rule 4 |
| Chipotle Mexican Grill | 1058090 | SIC 5812 Retail-Eating Places; fiscal year end 1231; NumberOfReportableSegments = 1 (10-Q for 2026-09-30); 8-K item 2.02 accepted 2026-02-03 16:10:45; 10-K accepted 2026-02-04 16:51:26; non-current operating lease liabilities 4,773 million at 2025-12-31 | CHECK: rule 3 for 2024 and 2025; rule 4; how the leases enter the value |

Checked and out: Badger Meter (9092) fails rule 4. Its 10-K for 2025 (0001193125-26-054739) shows 184.0 million paid for businesses in 2025 against total assets of 816.4 million at 2024-12-31, which is 22.5%.

### 28.2 Tabs

| Tab | Contents |
|---|---|
| Cover | company, units (thousands as filed), colour legend (input, formula, link), sign rule, status of all checks in one cell |
| Inputs | every input number: line, year, value, filing link, page or section, 10-K used, "changed since first filed" yes/no |
| IS, BS, CF | fiscal 2021 to 2025 actual (links to Inputs), 2026E to 2031E (formulas) |
| Drivers | one row per assumption: value by year, reason in one sentence, source link |
| Schedules | fixed assets, working capital, debt and interest, tax, equity |
| DCF | free cash flow, discount rate, terminal value, bridge to value per share, and the sensitivity table |
| Compare | one-line rule against the model for the fourth quarter of 2026 |
| Checks | every check below, each showing 0 |
| Re-performance | ten cells recomputed separately (28.6) |

Input rule: five years need three 10-Ks (fiscal 2025, 2023 and 2021), because a 10-K prints three years of income and cash flow and two balance sheets. The fiscal 2021 10-K also gives the opening balance sheet of 2020 for the roll-forwards. For a year that appears in more than one, use the most recent 10-K's figure. If an older 10-K differs, the older figure goes into the "changed" column. That column shows in one company what the store shows for all of them.

### 28.3 Relations that must hold

Let t be a year, E a forecast year.

- Revenue: 2026E = nine months 2026 actual (from the third-quarter 10-Q) + Q4 2026E. Q4 2025 = year 2025 - nine months 2025 (the prior-year column of the same 10-Q). Q4 2026E = Q4 2025 * (1 + g). Later years: previous year * (1 + growth driver).
- Operating costs: driver as a share of revenue, or per unit if the 10-K gives units. D&A: driver share of opening net fixed assets.
- Interest: rate on opening debt (opening, so that there is no circular reference). Tax: driver rate on pre-tax income.
- Receivables, inventory, payables: days on revenue or cost, 365-day year.
- Net fixed assets: opening + capital spending - D&A (- disposals if material).
- Retained earnings: opening + net income - dividends - buybacks charged to it.
- Cash: opening + operating + investing + financing cash flow.
- Free cash flow to the firm: operating income * (1 - tax rate) + D&A - capital spending - increase in operating working capital. Share-based pay is a cost and is not added back.
- Valuation date 2026-12-31. Explicit years 2027E to 2031E, end-of-year discounting. Terminal value = free cash flow 2031E * (1 + g) / (WACC - g).
- WACC = E/V * (rf + beta * ERP) + D/V * rd * (1 - tax). rf is the 10-year Treasury par yield on the day used (<https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve>; the page showed 4.93% for 2026-11-30). Beta and D/E are industry figures (his table of betas by industry); ERP is his implied premium for the US market, not an industry figure. Both are from Damodaran's data pages (<https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datacurrent.html>; last full update 2026-01-09), with the file date in the source cell.
- Equity value = enterprise value - debt - lease liabilities if they are treated as debt + cash and investments. Value per share uses diluted shares from the latest 10-Q. No share price is used anywhere, so the workbook states a range of value, not a recommendation.

### 28.4 Checks (each must show 0)

| ID | Check |
|---|---|
| X1 | assets - liabilities - equity, every year, actual and forecast |
| X2 | closing cash on CF - cash on BS, every year |
| X3 | net income on IS - net income on CF, every year |
| X4 | retained earnings roll-forward - BS, every year |
| X5 | fixed asset roll-forward - BS, forecast years; actual years show the unexplained difference in a separate line |
| X6 | each subtotal printed in the 10-K and entered on Inputs - the workbook's own sum, actual years (1 unit of rounding allowed and shown) |
| X7 | sum of the numbers on Inputs - sum of the same cells on IS, BS and CF |
| X8 | number of formula cells that contain a literal number other than 0, 1, 365 or 100 (from the linter) |
| X9 | number of inputs without a filing link (same) |
| X10 | centre cell of the sensitivity table - DCF output |
| X11 | free cash flow from the DCF tab - the same figure rebuilt from CF: operating cash flow - capital spending + after-tax interest - share-based pay, with every other reconciling line listed |
| X12 | weights of the capital structure sum to 1 |
| X13 | working capital change on CF - change on BS, operating lines, forecast years |
| X14 | TOY test: with the toy inputs below the DCF tab gives the toy answer (kept as a note with the date it was tried) |

Forecast checks must be 0 to 0.000001. Checks on actual years may show rounding of 1 unit, printed as such.

TOY test for the DCF tab. Free cash flow 100, 105, 110, 115, 120; WACC 10%; g 2%. Present values 90.9091, 86.7769, 82.6446, 78.5465, 74.5106 (sum 413.3877). Terminal value 1,530; present value 950.0096. Enterprise value 1,363.3973.

| WACC \ g | 1% | 2% | 3% |
|---|---|---|---|
| 9% | 1,409.17 | 1,560.97 | 1,763.38 |
| 10% | 1,249.56 | 1,363.40 | 1,509.76 |
| 11% | 1,121.97 | 1,209.80 | 1,319.59 |

Sensitivity: a two-variable data table (Data tab, What-If Analysis, Data Table). Keep the two input cells and the table on the DCF tab. CHECK: that openpyxl writes a data table that Excel accepts, and that Excel rejects input cells on another sheet. If it does not work, each cell of the grid is an ordinary formula for its own WACC and g, and the Cover tab says so.

### 28.5 Compare tab

Two forecasts for revenue of the quarter to 2026-12-31: the one-line rule (the same quarter of 2025) and the workbook. Both are committed with the date, before the company reports. After it reports, the tab shows both errors. If the workbook is finished after the company has reported, the tab says so in its first line and nothing on it is called a forecast. The same company may be in the cohort; its ridge forecast is then shown as a third line.

### 28.6 Re-performance

`uv run asfiled workbook lint excel/as-filed-model.xlsx --sample 10` prints ten formula cells: the ones with the smallest SHA-256 of `as-filed-reperform-v1:{sheet}!{cell}`. Each is recomputed from the 10-K pages and the Drivers tab, separately from the workbook and without reading its formulas, and the value goes into the tab with the date and the method. Differences and their causes stay on the tab after the fix. A recomputation by a person is a to-do (PLAN.md section 11) and is not claimed. If someone saves the file on their own machine, Excel stores their name in the file properties (`lastModifiedBy`); the linter prints whether the two name properties are set, never the names.

The file is meant for Microsoft Excel. A recalculation in another program is reported under that program's name.

### 28.7 Linter (read-only)

Uses openpyxl. Reports literal numbers inside formulas, inputs without links, cells with error values, the sample above, whether `creator` and `lastModifiedBy` are set, and counts. It opens the file read-only and never saves it.

### 28.8 Slides

Later, after the workbook. Five slides in PowerPoint: the company and the question; five years in three charts; drivers and the one-line rule; the value range and the two inputs that move it most; the checks, the ten recomputed cells, and what the model does not know.

## 29. Tableau page

Later. It needs a person's Tableau Public account, so it is not part of the first milestones. The exported files are. One dashboard on Tableau Public, built from exported CSV files with aggregates and public company names only.

| View | Source file | Shows |
|---|---|---|
| 1 | `tableau/filing_lag.csv` | median days from quarter end to known_date, by filer status and year |
| 2 | `tableau/restated.csv` | share of first-reported revenue quarters later changed and the median change, by sector |
| 3 | `tableau/errors.csv` | MASE of the five models by sector, with the one-line rule as the reference line |

- [TB-1] Every number on the page equals a number in `reports/` (when the page exists, three of them are compared and the comparison is recorded in LOG.md).
- [TB-2] The page names the source (SEC EDGAR), the information date, and the repository.
- [TB-3] Colours are readable for colour-blind readers and labels do not depend on colour.

Saving to Tableau Public makes the workbook and its data public (<https://help.tableau.com/current/pro/desktop/en-us/publish_workbooks_tableaupublic.htm>). That page says Public Edition and Desktop Professional can save there and Free Edition cannot. CHECK: the edition to download, macOS support and size limits; the product pages refused an automated read.

## 30. Command line and files

Commands: `uv run asfiled <command>`. The network commands of EN-3 need `uv run --env-file .env asfiled <command>`.

| Command | From | Does |
|---|---|---|
| `db init`, `db migrate`, `db status` | M2.1 | create schemas, apply `sql/schema` then `sql/core` then `sql/report`, print counts |
| `fetch fsds 2026q3`, `load fsds 2026q3` | M2.1 | sections 14 and 15 |
| `fetch days` | M2.1 | section 7: 64 listings, merges `reference/closed_days_future.csv`, writes `reference/edgar_closed_days.csv`; run it again before M2.7 and before the lock |
| `fixture build --zip data/raw/2009q2.zip` | M2.1 | writes the committed fixture with address, phone, EIN and footnote columns blanked (DATA.md section 9) |
| `export oracle --ciks LIST --out data/oracle` | M2.5 | writes the raw rows of some companies as `sub.txt` and `num.txt` for the oracle |
| `golden fetch` | M2.8 | downloads the filing documents named by `golden sample` into `data/golden/` (git-ignored), through the client of section 14 |
| `golden sample --n 12` | M2.8 | prints 12 company-quarters and their filing links, without values (TESTING.md section 7) |
| `fetch fsds --range 2011q1:2026q3 --load --delete` | M2.2 | one zip at a time, skips files already loaded; `--keep` allows another zip to wait in `data/raw` |
| `load fsds Q --delete`, `load fixture DIR --test`, `check quarters --no-network` | M2.1, M2.7 | delete the zip after its load; load a folder with the two text files; CK-7 without CK-8 |
| `check counts` | M2.2 | CK-1 |
| `cohort build` | M2.7 | section 18 |
| `check identity`, `check tz`, `check feed2`, `check tags`, `check days`, `check quarters` | M2.7 | CK-2 to CK-8, section 17 |
| `check index --first D --last D`, with `--cohort D` for the companies of one cohort | M2.7, M3.7 | CK-10 |
| `leak --d0 2012-01-31 --d1 2026-09-30` | M2.9 | section 13, writes `reports/leak.csv` |
| `panel build` | M3.6 | section 19; with `--rehearse D` also the panel of a past date off the grid, only for `lock --dry-run` |
| `api fetch --cohort 2026-09-30 --through 2026-12-10`, `api load` | M3.7 | section 16 (`--through` names the information date; AP-1 to AP-12) |
| `backtest --data-through 2026-12-10` | M3.8 | section 23, writes `reports/backtest_*.csv` (WF-8) |
| `lock --info-date 2026-12-10 --out release/lock-2026-12` | M3.9 | sections 27 and 27.7 |
| `lock --info-date 2027-01-10 --out release/lock-2027-01` | M3.10 | section 27 |
| `score --release lock-2026-12`, `score --release lock-2027-01` | M4.5 | section 27.6 |
| `report lag`, `report restated`, `report all`, `export tableau` | M2.9, M3.8, M4.1 | tables, CSV |
| `workbook build`, `workbook lint FILE` | M1 | sections 28 and 28.7 |

Exit codes: 0 success, 1 a check failed, 2 bad usage or configuration, 3 network refused.

Manifest `manifest/fsds.csv` (committed): quarter, url, sha256, bytes, fetched_at_utc, loaded_at_utc, sub_read, sub_kept, num_read, num_kept, one column per reject reason, n_10k, n_10q, tool_commit.

`reports/runs.csv`: file, command, commit, finished_utc, rows, sha256 of every table that a command wrote to `reports/` or `tableau/`. The commit counts as dirty only if a tracked file outside `reports/`, `manifest/`, `tableau/` and `release/` differs.

All CSV files: UTF-8, comma, header, `\n` line ends, ISO dates, no thousands separators, sorted by key, so that two runs can be compared byte by byte.

## 31. Limits

| Limit | Value | Basis |
|---|---|---|
| Load window | 2011q1 to 2026q3, 63 zips, 5.66 GB transferred, largest 127.8 MB | `manifest/fsds.csv`, 5,664,071,116 bytes |
| Rows | 8,372,416 kept numbers of 187,269,387 read, 272,323 filings (64 files, 2009q2 included) | `asfiled db status`, `manifest/fsds.csv`, 2026-12-01 |
| Bytes per kept number | about 320 (130 raw, 190 version view with index) | measured on 4.32 million synthetic rows, PostgreSQL 16.13, this Mac; a second trial on 2026-12-01 gave 323 (145 and 178). Before M2.3 the view does not exist: add 190 to what `db status` measures |
| Database size | 2,941,180,951 bytes (2.94 GB; `pg_size_pretty` prints 2805 MB, binary units) | `asfiled db status`, `reports/store.csv`, 2026-12-01, all 64 files, the API filings and both views |
| `as_of`, 300 companies, one date | under 5 s | target; measured in FS-T5, `reports/full_store.csv` |
| `quarters`, 300 companies, 12 items, one date | under 30 s | target; measured in FS-T5 |
| `leak_table`, all cohort companies, 177 month ends | under 30 minutes | target; measured 26.6 s for 740 companies, 50 at a time (`asfiled leak`, 2026-12-01) |
| Back-test | under 60 minutes | target; measured 249 s and 186 s (`reports/backtest_run.json`, 2026-12-01, load average 27 to 34) |
| Memory | under 4 GB | stream files; never load `num.txt` into pandas |

Not handled: intraday questions, 8-K numbers, IFRS filers, changes of reporting currency, joining companies across a reorganisation, acquisitions (they appear as jumps), disposals beyond what QT-8 and QT-9 see, 53rd weeks (a 14-week quarter is 7.7% longer).

A rule change to watch: on 2026-05-05 SEC proposed letting companies file semiannual reports instead of 10-Qs (<https://www.sec.gov/newsroom/press-releases/2026-42-sec-proposes-amendments-permit-optional-semiannual-reporting-public-companies>). CHECK: status before each lock. It is a reason not to count on later quarters.

## 32. Open questions and default decisions

| # | Question | Default until changed here |
|---|---|---|
| 1 | Time zone of `accepted` | New York; CK-3 agreed for 50 of 50 filings on 2026-12-01 (`reports/tz.csv`); claims stay at day level, because the rule is by day |
| 2 | Numbers in 8-K filings (recast statements) | excluded; wording "reported in 10-K and 10-Q filings" |
| 3 | Order of revenue tags | as in section 6; revisit if more than 2% of cohort quarters jump by over 50% exactly where the tag changes |
| 4 | Which nine months for Q4 | same vintage (QT-3); refused when the two numbers are not known to be on one basis (QT-8, QT-9) |
| 5 | Printed three-month Q4 | ignored (QT-2); used only in check CK-8 |
| 6 | TTM | sum of four; roll-forward is a check |
| 7 | Month-end ties | earlier month end, as in the quarterly files; logged |
| 8 | Load window | 2011q1; first cut 2012q1; second cut 2015q1 (then the scored back-test starts 2020-01-10) |
| 9 | Financial companies | dropped at load |
| 10 | Label | first-reported discrete quarter |
| 11 | Cohort size | 300; all if fewer are eligible; 150 as a cut |
| 12 | Primary model and baseline | ridge and last year, fixed before any data was loaded |
| 13 | phi limit | 0.9 |
| 14 | Training window | all past origins from 2014-10-10 |
| 15 | Bootstrap | origins and companies; blocks of four origins as a printed sensitivity |
| 16 | `as_of` with a time of day | no; dates only |
| 17 | Unchanged re-reports | stored as versions |
| 18 | Net income tag | NetIncomeLoss, then ProfitLoss; count how often the second is used |
| 19 | Valuation date, share-based pay | 2026-12-31; not added back |
| 20 | Companies in multi-registrant filings | in the store, not in a cohort |
| 21 | Code licence | MIT (file LICENSE, 2026-12-01) |
| 22 | Second feed sample | 2,000 values; cut to 500 |
| 23 | Interval method | split conformal, 8 origins, pooled; no per-sector offsets |
| 24 | Sector of a company that changes SIC | the code known at the cohort date |
| 25 | A company that skips a quarter | panel row dropped as `stale` |
| 26 | A restated year whose nine months were never restated | refused; the store does not go back to the older difference |
| 27 | Closed days | daily index for the past, OPM and the EDGAR calendar for the future |
| 28 | TTM when the newest Q4 is refused | the year number; after a later quarter, null until four quarters are known |
| 29 | Extra origin 2026-12-10 | early lock, own line, never in training, tuning, calibration or a back-test table (27.7, WF-7) |
| 30 | One rules file or one per lock | one, `docs/rules/PREREG.md` |
| 31 | Filings decided on the manual list after a lock | loaded then; a published forecast is not recomputed (AP-12) |
| 32 | Workbook and page | later milestones; the workbook is written by a script with live formulas |
| 33 | WF-8 when the two runs record other platforms | `forecast`, `lo80`, `hi80` and `width` of `ridge` lines may differ by up to 1e-9 of the larger magnitude; every other model and field exact; one platform, or one not recorded, exact (decided on 2026-12-13, after that day's failure of WF-8; below) |

No. 33, the reason. Decided by the owner on 2026-12-13, after the back-test with data through 2026-12-10 failed WF-8 and before any data of 2027 exists; it does not undo that failure, and the early lock stays missed (EL-7). The first run on real data (data through 2026-12-01) recorded macOS 26.2, the run with data through 2026-12-10 macOS 27.2.1, both arm64 with Python 3.13.18, numpy 2.5.5, scipy 1.18.1 and scikit-learn 1.9.1 (`platform` in `reports/backtest_run.json` and `reports/backtest_2026-12-10/backtest_run.json`). `uv run python scripts/compare_backtests.py reports reports/backtest_2026-12-10` at c48e6e3, before this rule: 1,791 problems in the burn-in and 5,031 in the forecasts, each a `forecast`, `lo80`, `hi80` or `width` of a `ridge` line (in 998 of 2,214 and 2,426 of 10,165 ridge lines), at most 1.66e-14 and 5.08e-14 relative; `last_year`, `growth`, `foster` and `trees` equal in every line, every setting equal. The panel built again from the store with outcomes through 2026-12-01 has the first run's SHA-256 (db691a19...). Its back-test on macOS 27.2.1 gives the same files with the code of c48e6e3 and with the code and `uv.lock` of 5d0fa64, which matched `reports/` in the WF-8 rehearsal of 2026-12-01; those files show the same 1,791 and 5,031 differences against `reports/` and 0 problems against `reports/backtest_2026-12-10`. Same code, lock and inputs thus give other last digits of ridge on the newer system. Ridge solves a linear system (section 21), and numpy's BLAS and LAPACK here are Apple's Accelerate (`numpy.show_config()`), which comes with macOS. The trees are fitted on the same training rows and stay exact, and so do the one-line rules. 1e-9 is the bound that EX-T7 allows for bootstrap bounds for the same kind of cause (EXPLORATORY 5), about 20,000 times today's largest difference; a ridge value off by 1e-6 relative still fails (WF-T7).

## 33. Glossary

| Word | Meaning here |
|---|---|
| accession number, `adsh` | SEC's number for one filing |
| as-filed | as printed in the filing, not later corrected |
| basis | the accounting rules a number was prepared under |
| cell | one (company, item, date) question in the leak table |
| cohort | the companies fixed at a cohort date |
| discrete quarter | three months only, not year-to-date |
| grid origin | an origin on the 10th of January, April, July or October |
| information date | the date after which nothing may be used |
| known_date | first day at whose end the filing counts as public |
| origin | the date a forecast is made from |
| run of equal values | versions in a row with the same number |
| scale | average seasonal change of a company's revenue, used to compare companies |
| stock, flow | balance-sheet amount, amount over a period |
| version | one filing's number for one key |
| vintage | which version of a number was current at some date |
