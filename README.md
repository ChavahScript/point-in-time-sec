# As-Filed

SEC financial statements exactly as they were known on any date, and what goes wrong when you ignore that.

Status on 2026-12-01: specification, test list and plan only. No code, no data and no results exist yet. Every [X] below is a value that has not been measured.

## What it is

1. A PostgreSQL store of numbers from 10-K and 10-Q filings. It answers one question: what had this company reported by the end of date T?
2. A measurement of how often common shortcuts give a different answer: dating numbers by period end, adding 45 or 90 days, or using today's corrected values.
3. Revenue forecasts for the next quarter of about 300 US non-financial companies, published before the results and scored afterwards against one-line rules. Two locks: information dates 2026-12-10 and 2027-01-10.

Later: a three-statement Excel model and DCF of one company with live formulas, and one Tableau Public page. They are in the [plan](docs/PLAN.md), not in this version.

## Why it exists

A number in a filing has two dates: the period it describes and the day it became public. A table of today's numbers keyed by period end mixes them up. Any test built on such a table uses information nobody had.

Example. Microsoft's fourth quarter of fiscal 2017 can be derived as year minus nine months. On 2018-05-15 the latest known year was 89,950 million (10-K of 2017-08-02) and the latest known nine months were 70,966 million (restated in the 10-Q of 2018-04-26). The difference, 18,984, is a number Microsoft never reported. The number known on that day was 23,317. [docs/SPEC.md](docs/SPEC.md) section 10.2 has the filings.

## What it does not claim

- It does not say what the market knew. Press releases usually come before the 10-Q. The store says what had been reported in 10-K and 10-Q filings.
- It does not prove that nothing leaks. Tests on [X] random dates found [X] later facts. Tests find errors; they do not prove there are none.
- A second SEC feed is compared with the first. It comes from the same filings, so it is not independent.
- Not every fourth quarter exists. A year can be restated while its nine months never are, and a division can be sold in the fourth quarter. Then the filings hold no fourth quarter on one basis, and the store refuses the value: [X]% of derived fourth quarters. [docs/SPEC.md](docs/SPEC.md) sections 10.2 and 10.5 show both cases.
- Days, not minutes. A filing accepted after 17:30 New York time counts from the next business day. A filing that began before 17:30 and was accepted after it is dated one day late.
- No prices, no returns, no trading strategy.
- The first lock (2026-12-10) is an extra origin. It is not one of the back-test origins and is reported on its own line. The second one (2027-01-10) is like them. Both look at mostly the same quarter.
- One live quarter is one draw. The back-test over [X] quarters is the evidence about accuracy. The locked release only shows that the live forecasts came first.
- 80% intervals are measured for coverage. Nothing is guaranteed.
- Nothing here is investment advice, and no share price is used.

## How it works

```mermaid
flowchart LR
  Z["SEC quarterly zips<br/>sub.txt, num.txt"] --> L["loader<br/>12 items, USD, whole company"]
  A["SEC submissions and<br/>companyfacts APIs"] --> N["newest quarter, checks"]
  L --> R[("PostgreSQL<br/>raw.filing, raw.num")]
  N --> R
  R --> C["core SQL<br/>known_date, as_of, quarters, ttm"]
  O["Python oracle<br/>plain loops"] -. "same answers?" .-> C
  P["property tests<br/>random filings and dates"] -. "no later fact?" .-> C
  G["20 company-quarters transcribed<br/>from the filing documents, held out"] -. "right answers?" .-> C
  C --> K["leak table"]
  C --> W["panel: company by origin"]
  W --> F["five forecasts<br/>walk-forward 2018-2026"]
  F --> Q["two locked releases<br/>scored in March and April 2027"]
```

The known-at rule in one line: the filing's acceptance time in New York, made conservative. Before 17:30 on an open day counts as that day. Anything else counts from the next open day. If SEC's filing date is later, that date counts.

## Quick start

None of the `asfiled` and `pytest` commands works yet; they come with step 2.1 of the [plan](docs/PLAN.md). Cloning, the PostgreSQL commands and nothing else work today.

Requirements on macOS: `brew install postgresql@16 uv`. Free disk: 1 GB for the tests, 20 GB for the full history.

```
git clone <this repository> && cd as-filed
PGBIN=/opt/homebrew/opt/postgresql@16/bin; PGHOME="$HOME/.local/share/as-filed"; mkdir -p "$PGHOME"
"$PGBIN/initdb" -D "$PGHOME/pg16" -U asfiled --auth-local=trust --auth-host=scram-sha-256 --locale=C --encoding=UTF8
"$PGBIN/pg_ctl" -D "$PGHOME/pg16" -l "$PGHOME/pg16.log" -o "-p 5433 -c listen_addresses= -c unix_socket_directories=/tmp" start
"$PGBIN/createdb" -h /tmp -p 5433 -U asfiled asfiled
"$PGBIN/createdb" -h /tmp -p 5433 -U asfiled asfiled_test
```

Without any SEC access (step 2.1 on), on the committed toy fixtures:

```
uv sync --locked
uv run asfiled db migrate
uv run asfiled db migrate --test
CI=true uv run pytest -q
```

With SEC data (step 2.1 on): `cp .env.example .env`, put your own name and contact into `SEC_USER_AGENT`, then:

```
uv run --env-file .env asfiled fetch days
uv run --env-file .env asfiled fetch fsds 2009q2
uv run asfiled load fsds 2009q2
```

The first load should print 19 of 22 filings and 405 of 3,999 numbers kept. [docs/SPEC.md](docs/SPEC.md) section 15 lists every count. `CI=true` leaves out tests of steps that are not finished and tests that need files you do not have.

Ask a question (step 2.3 on, after that load):

```
"$PGBIN/psql" -h /tmp -p 5433 -U asfiled -d asfiled -c \
  "select item, ddate, qtrs, value, adsh, known_date from core.as_of('2009-06-25', array[796343]) order by 1, 2, 3"
```

Adobe's 10-Q for May 2009 was accepted at 21:17 on 2009-06-25. On that date the answer is empty. One day later it has 32 rows, 15 of them for 2009-05-31.

## Results

Nothing is measured yet. Every value will come from the command in its row or above its table. Definitions: [docs/MEASUREMENT.md](docs/MEASUREMENT.md).

| Result | Value | Command |
|---|---|---|
| Companies, filings, numbers loaded | [X], [X], [X] million | `asfiled db status` |
| Random dates tested, later facts found | [X], [X] | `pytest -m full_store` |
| SQL answers compared with the oracle, mismatches | [X], [X] | `pytest -m full_store` |
| Golden values transcribed from filing documents, matched at the first run, after correction | 60, [X], [X] | `pytest -m golden` |
| Values compared with a second SEC feed, exact matches | [X], [X]% | `asfiled check feed2` |
| Balance sheets that tie | [X]% | `asfiled check identity` |
| Derived fourth quarters refused, by code | [X]% | `asfiled check quarters` |
| Filings checked for time zone, agreed | 50, [X] | `asfiled check tz` |
| Planted mistakes tried, caught | 11, [X] | `reports/mutants.csv` |

`asfiled leak --d0 2012-01-31 --d1 2026-09-30`:

| Shortcut | Answers that differ | Facts dated early | Median days early |
|---|---|---|---|
| period end | [X]% | [X]% | [X] |
| period end + 45 or 90 days | [X]% | [X]% | [X] |
| latest value | [X]% | [X]% | [X] |
| period end and latest value | [X]% | [X]% | [X] |

`asfiled backtest --data-through 2026-12-10`:

| Back-test 2018-2026, [X] company-quarters | MASE | Relative error (median) | Wins against last year | 80% interval coverage |
|---|---|---|---|---|
| same quarter last year | [X] | [X]% | | [X]% |
| same quarter times latest growth | [X] | [X]% | [X]% | [X]% |
| Foster AR(1) on seasonal differences | [X] | [X]% | [X]% | [X]% |
| ridge (primary, chosen in advance) | [X] | [X]% | [X]% | [X]% |
| gradient-boosted trees | [X] | [X]% | [X]% | [X]% |

Difference ridge against last year, 95% interval from a bootstrap over quarters and companies: [X] to [X].

`asfiled score --release lock-2026-12` and `--release lock-2027-01`:

| Live quarter | Early lock, information date 2026-12-10 (extra origin, not a back-test origin) | Lock like the back-test origins, information date 2027-01-10 |
|---|---|---|
| Release, published (GitHub time), immutable | `lock-2026-12`, [X], [X] | `lock-2027-01`, [X], [X] |
| Companies forecast, excluded, scored | [X], [X], [X] | [X], [X], [X] |
| MASE ridge, MASE last year | [X], [X] | [X], [X] |
| 80% interval coverage | [X]% | [X]% |
| Company and quarter pairs in both | [X] | [X] |

## Repository map

Only the documents exist today.

| Path | Contents |
|---|---|
| `sql/core/` | as-of rules, fiscal quarters, trailing twelve months, leak table |
| `sql/schema/`, `sql/report/` | tables; cohort and panel |
| `src/asfiled/core/` | oracle, one-line rules, ridge, scorecard, bootstrap |
| `src/asfiled/` (rest) | downloader, loader, API loader, checks, harness, lock and score, reports, command line |
| `tests/spec/`, `tests/core/`, `tests/e2e/`, `tests/full/` | specification, property, end-to-end and full-store tests |
| `tests/fixtures/`, `tests/golden/` | toy fixtures; values transcribed from filing documents |
| `reference/`, `manifest/` | items, closed days, list of loaded files with checksums |
| `reports/`, `release/`, `tableau/` | tables produced by commands |
| `docs/` | see below |

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | rules, interfaces, worked examples |
| [docs/TESTING.md](docs/TESTING.md) | every test with its expected value, mutation drill, golden file |
| [docs/MEASUREMENT.md](docs/MEASUREMENT.md) | what is measured, how, and how results are worded |
| [docs/DATA.md](docs/DATA.md) | sources, terms, sizes, open checks |
| [docs/PLAN.md](docs/PLAN.md) | milestones, stop lines, what is not done |
| [docs/AGENT-WORKFLOW.md](docs/AGENT-WORKFLOW.md) | Engineering workflow |
| [LOG.md](LOG.md), [CLAUDE.md](CLAUDE.md) | engineering log; repository rules |

## Data and licence

- Source: US Securities and Exchange Commission, EDGAR. SEC states that information on its site is public and may be copied and distributed without permission, and asks to be cited (<https://www.sec.gov/about/privacy-information>). No SEC seal or logo is used.
- SEC asks automated users to send a name and contact in the User-Agent and to stay at or below 10 requests a second. The code is specified to send at most 2 a second and to refuse to run without a contact, which you put in `.env`.
- The network commands are the only ones that need that contact. Everything else runs on committed fixtures.
- Raw SEC files stay out of the repository. `manifest/fsds.csv` will list each file with its SHA-256.
- The test fixture will be a small extract of one 2009 file, with company addresses and phone numbers removed.
- Discount-rate inputs of the later workbook come from the US Treasury and from Aswath Damodaran's public data pages, cited in the cells. Their files are not copied here.
- Code licence: MIT, see [LICENSE](LICENSE).

Details: [docs/DATA.md](docs/DATA.md).
