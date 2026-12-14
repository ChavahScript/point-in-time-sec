# DATA: sources, terms, sizes, storage

Version 1.2, 2026-12-01. Everything marked "read" was opened on 2026-11-30 or 2026-12-01. Everything not confirmed is in section 10.

## 1. Sources

| ID | Source | Address | Used for | Size | Terms |
|---|---|---|---|---|---|
| S1 | SEC Financial Statement Data Sets | <https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets> | all history | 63 zips for 2011q1-2026q3: 5,402 MB on the page, 5,664,071,116 bytes as served (`manifest/fsds.csv`); largest 121.92 MB on the page, 127,842,298 bytes (2025q3) | public information, section 2 |
| S2 | Readme of S1 | <https://www.sec.gov/files/financial-statement-data-sets.pdf> | field definitions | 312,788 bytes | same |
| S3 | Submissions API | `https://data.sec.gov/submissions/CIK##########.json` | acceptance times, forms, 8-K items, names | about 144 to 165 KB of text per large filer (six read) | same |
| S4 | Companyfacts API | `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json` | newest quarter, second feed | 0.30 to 5.7 MB per company, median 3.0 MB (300 companies, 2026-12-01, `manifest/api.csv`) | same |
| S5 | Companyconcept API | `https://data.sec.gov/api/xbrl/companyconcept/CIK##########/us-gaap/TAG.json` | spot checks | a few KB | same |
| S6 | EDGAR filing index pages | `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/{accession}-index.htm` | acceptance time to the second, items | a few KB | same |
| S7 | 10-K and 10-Q documents | `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/` | workbook, golden file | 1 to 10 MB each, fetched by `golden fetch` through the project's client | same |
| S8 | EDGAR calendar | <https://www.sec.gov/submit-filings/filer-support-resources/edgar-calendar> | closed days of the current year (11 days for 2026, read) | page | same |
| S9 | OPM federal holidays | <https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/> | future closed days to 2027, cross-check of the past; one page lists 2011 to 2030 (read) | page | US government page |
| S10 | SIC code list | <https://www.sec.gov/search-filings/standard-industrial-classification-sic-code-list> | sector names | page | same as S1 |
| S11 | Treasury par yield curve | <https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve> | workbook: risk-free rate | one number | US government page |
| S12 | Damodaran data pages | <https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datacurrent.html> | workbook: beta and D/E by industry, ERP for the US market | a few numbers | the site's notes: use is welcome, acknowledgement is optional, raw files of data vendors are not redistributed (<https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datahistory.html>). Cite, link, do not copy files |
| S13 | EDGAR daily index listings | `https://www.sec.gov/Archives/edgar/daily-index/{year}/QTR{n}/index.json` | closed days 2011-2026: a weekday without `form.YYYYMMDD.idx` was closed | 64 small JSON files | same as S1 |

Not used: frames API (it keeps one, later chosen, filing per period), share prices, vendor data, news, anything that needs an account.

## 2. Terms and limits (SEC)

| Rule | Source | What the code does |
|---|---|---|
| Information on sec.gov is public and may be copied or distributed without permission; cite SEC; no seal or logo | <https://www.sec.gov/about/privacy-information> | cites SEC in README and on the Tableau page |
| At most 10 requests a second over all machines; above it the address is limited until the rate stays low for 10 minutes | same page | 1 connection, at least 0.5 s between request starts |
| Declare a User-Agent with a name and a contact; example headers: User-Agent, `Accept-Encoding: gzip, deflate`, Host | <https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data> | `SEC_USER_AGENT` from `.env`; refuses to run without it |
| No crawling tools or botnets; download only what you need | same page | fixed list of files; no link following |
| robots.txt of www.sec.gov: `/cgi-bin` and others disallowed, `/Archives/edgar/data` allowed, `/Archives/edgar/daily-index` and `/files` not mentioned; data.sec.gov answered 404 for robots.txt (both read again on 2026-12-01) | <https://www.sec.gov/robots.txt> | never requests a disallowed path |
| Index folders hold an `index.json` for automated use; daily indexes are built on business days from about 22:00 | accessing-edgar-data page above | `fetch days` |
| EDGAR takes filings 6:00 to 22:00 New York time, Monday to Friday, except federal holidays | <https://www.sec.gov/submit-filings/filer-support-resources/how-do-i-guides/understand-edgar-its-three-websites> | closed-day table |
| Some submissions that begin after 17:30 are disseminated the next business day | accessing-edgar-data page above | known-at rule |
| A transmission that begins after 17:30 is dated the next business day; filing dates can be adjusted on request | 17 CFR 232.13, <https://www.law.cornell.edu/cfr/text/17/232.13> | known-at rule |
| APIs need no key; submissions update within about a second, XBRL APIs within about a minute, later at peak times; bulk zips nightly at about 3:00 | <https://www.sec.gov/search-filings/edgar-application-programming-interfaces> | API loader |
| `filings.recent` holds at least one year or 1,000 filings, whichever is more; older ones are in extra files named in the same JSON | same page | CK-3 reads the extra files for old filings |
| XBRL APIs hold facts with a non-custom taxonomy that apply to the entire filing entity | same page | no segments filter in the API loader |
| 10-Q due 40 days (large accelerated and accelerated) or 45 days (others) after the quarter; 10-K due 60, 75 or 90 days after the year | <https://www.sec.gov/files/form10-q.pdf>, <https://www.sec.gov/files/form10-k.pdf> | stale rule, scoring dates |
| 8-K item 2.02: a public announcement of results of a completed quarter is furnished with its text | <https://www.sec.gov/files/form8-k.pdf> | exclusion rule |

A request with a generic client name and no contact got HTTP 403 from sec.gov on 2026-11-30. That is the expected behaviour, not a bug.

## 3. What the readme says, and what the file shows

See SPEC section 4. Summary of traps confirmed on real rows:

| Trap | Evidence |
|---|---|
| `accepted` is rounded to the nearest minute and is New York time | three filings against their index pages: 21:16:46 and 21:17:00, 17:51:39 and 17:52:00, 18:50:18 and 18:50:00 |
| API times are UTC | 0000878927-26-000031: feed 12:57:35Z, index page 08:57:35 |
| evening filings get the next business day as filing date | Adobe 2009-06-25 21:17 filed 06-26; Western Union Fri 2009-05-01 18:50 filed Mon 05-04 |
| `period` and `ddate` are rounded | Adobe 2009-05-29 (index page) is stored as 2009-05-31; CSX's instance file `csx-20090327.xml` has period 2009-03-31 |
| `fy`, `fp` can be blank | Freeport-McMoRan in 2009q2 |
| 8-K and 6-K rows are in `sub.txt` | NYSE Euronext 8-K, Teva 6-K in 2009q2 |
| one filing can hold several registrants | FirstEnergy, `nciks` = 8 |
| goods-only revenue tags understate revenue | Adobe, Forest Laboratories, ICU Medical in 2009q2 |
| quotes inside text fields | 6 quote characters in `num.txt` of 2009q2; quoting must be off |
| companyfacts `fy` and `fp` belong to the filing | Adobe quarter to 2025-08-29 carries fy 2025 in one filing and fy 2026 in the next |
| a filer's own typo survives | Microsoft's 10-K of 2018-08-03 starts one quarter on 2016-07-02 |
| the year is restated and the nine months never are | Microsoft: year to 2016-06-30 from 85,320 to 91,154 million on 2018-08-03; nine months to 2016-03-31 stay 64,706 (last printed 2017-04-27) |
| the submissions file does not round `fiscalYearEnd` and holds today's value | 0103 for Johnson & Johnson, 0102 for Snap-on, 1127 for Adobe (2026-12-01) |
| a holiday list misses EDGAR closures and lists a day that was open | closed: 2018-12-05, 2024-12-24, 2025-01-09, 2025-12-24, 2025-12-26; open: 2021-01-20 |
| utilities tag other revenue lines | Duke Energy: RegulatedAndUnregulatedOperatingRevenue, 10-K for 2025 |

## 4. Fetching politely

One small file first, to see what is in it (run in the project folder; needs `SEC_USER_AGENT`):

```
mkdir -p data/raw
uv run --env-file .env asfiled fetch fsds 2009q2
shasum -a 256 data/raw/2009q2.zip
unzip -l data/raw/2009q2.zip
unzip -p data/raw/2009q2.zip sub.txt | head -3
```

Expected hash: `09d38a3fdea044be2728488ecb000fef8b5220fda805c601d2337afd1da333a8` (144,894 bytes, as served on 2026-11-30). If it differs, SEC has reposted the file; write both hashes into LOG.md and recheck the counts in SPEC 15.

Then the loop, one file at a time:

```
uv run --env-file .env asfiled fetch fsds --range 2025q2:2025q3 --load --delete
uv run --env-file .env asfiled fetch fsds --range 2026q2:2026q3 --load --delete
uv run asfiled check counts
df -h /System/Volumes/Data
uv run --env-file .env asfiled fetch fsds --range 2011q1:2026q3 --load --delete
```

Files that are already loaded are skipped. (Command blocks in this repository carry no trailing comments, because zsh on macOS passes them to the command.)

Rules: never run two downloads at once; never from CI; stop on 403; on 429 wait as told; prefer evenings and weekends in New York; download each file once and keep only its hash.

Zip sizes in MB from the SEC page (2026-11-30), for planning and for CK-1:

| Year | Q1 | Q2 | Q3 | Q4 |
|---|---|---|---|---|
| 2011 | 18.71 | 14.31 | 55.26 | 61.33 |
| 2012 | 81.51 | 76.37 | 85.46 | 91.37 |
| 2013 | 94.58 | 92.43 | 93.80 | 88.06 |
| 2014 | 98.08 | 81.09 | 83.36 | 83.58 |
| 2015 | 94.36 | 75.25 | 78.92 | 79.16 |
| 2016 | 91.05 | 70.43 | 67.82 | 75.72 |
| 2017 | 88.15 | 68.12 | 70.91 | 72.53 |
| 2018 | 88.86 | 87.71 | 83.16 | 59.98 |
| 2019 | 91.45 | 85.98 | 85.67 | 94.18 |
| 2020 | 92.11 | 78.21 | 83.53 | 85.65 |
| 2021 | 93.37 | 86.65 | 92.75 | 97.89 |
| 2022 | 98.87 | 92.59 | 93.07 | 105.95 |
| 2023 | 108.69 | 111.50 | 112.32 | 114.70 |
| 2024 | 118.58 | 113.60 | 112.80 | 117.24 |
| 2025 | 121.85 | 75.32 | 121.92 | 62.78 |
| 2026 | 81.31 | 57.62 | 62.13 | not posted |

Sizes fell in 2025q2 and from 2025q4. That is why CK-1 counts filings per quarter before anything else.

Posting: the page says data sets are updated quarterly and that filings after the last business day of a quarter go into the next file. It prints no posting dates. It was last reviewed on 2026-09-30 and lists 2026q3.

## 5. Newest quarter

Filings accepted from 2026-10-01 on come from S3 and S4 for the cohort of 2026-09-30 only: 300 companies, two requests each, at least 0.5 s apart; 600 responses took 6 to 7 minutes on 2026-12-01. This was done on 2026-12-13 for the early lock, which was then missed because the back-test with data through 2026-12-10 failed WF-8 (EL-7; LOG 2026-12-13), and is done again after 2027-01-10 for the lock of 2027-01-10. The first source of a filing stays (AP-10). Save each response compressed in `data/api/`, with SHA-256 and time in `manifest/api.csv` (cik, kind, sha256, bytes, fetched_at_utc). The responses are not committed.

## 6. Checksums to record

| What | Where | When |
|---|---|---|
| every zip: url, SHA-256, bytes, times, counts | `manifest/fsds.csv` | at load |
| every API response | `manifest/api.csv` | at fetch |
| `uv.lock` | `release/*/manifest.json` | at lock |
| panel file, forecasts, cohort, prereg | `release/*/SHA256SUMS` | at lock |
| workbook (later) | `reports/workbook.csv` with SHA-256, date, check totals | at each lint |
| golden documents | `manifest/golden.csv`: url, SHA-256, bytes, fetched_at_utc | at `golden fetch` |
| reference tables | `reports/reference.csv` | when they change |

## 7. Storage budget

Free: 29 GB on 2026-11-30 at 22:33, 19 GB on 2026-12-01 at 00:20. Plan for 20 GB. Minimum to start: 10 GB.

| Item | GB | Basis |
|---|---|---|
| one zip at a time | 0.12 | largest file |
| API responses, compressed | 0.2 | guess; measure on ten |
| database, raw and version view with indexes | 2 to 3 | about 320 bytes per kept number (synthetic trial) times 6 to 9 million |
| WAL and temporary files during refresh | 2 | guess |
| Python environment and cache | 0.6 | measured: environment 219 MB, cache 228 MB, Python 66 MB |
| golden documents | 0.2 | 40 pages of 1 to 10 MB, guess |
| reserve | 5 | |
| total | about 10 to 11 | Excel and Tableau, if ever installed, come on top (CHECK) |

Stop rule: if the projection after the first four quarters is above 6 GB for the database, apply cuts 3, 6 and 7 of PLAN section 9. If `df` shows under 5 GB at any time, stop loading.

Projection command, after four quarters: `asfiled db status` prints rows, bytes per row and the projected total for 63 quarters. At M2.2 only the raw table exists; add 190 bytes per number for the version view (SPEC 31).

## 8. Never commit, never publish

- `.env`, the User-Agent value, any address or phone number of a person.
- Zips, `data/`, database files, dumps, API responses.
- `private/`.
- Company address, phone and EIN columns. The fixture blanks cityba, zipba, bas1, bas2, baph, cityma, zipma, mas1, mas2, ein and the footnote text.
- Damodaran's files and any table copied from a paid source.
- Names of people in the workbook. Excel keeps names in the file properties (`creator`, `lastModifiedBy`); the linter prints whether they are set.
- SEC's seal or logo.
- Anything from a private or paid source, or from another project.

## 9. The committed fixture

`tests/fixtures/fsds_2009q2/sub.txt` and `num.txt`: all 22 and 3,999 data rows of the real file, same columns and order, with the columns of section 8 blanked. About 0.4 MB. Built by `asfiled fixture build` (`src/asfiled/fixture.py`) from the zip with the hash above; the command prints the hash it used. It lets CI check the exact counts without the network.

It can be built only when `SEC_USER_AGENT` is set; until then the tests that need it are skipped (TESTING section 2).

The toy fixtures (`toy_a`, `toy_cal`, `leak_toy`, `msft_fy2017`, `adbe_fy2025`) are in the same two-file format and come from SPEC sections 8 to 13. They and `closed_days.csv` (SPEC 7) need no download.

## 10. Not confirmed (CHECK list)

| # | CHECK: | Settle by | When |
|---|---|---|---|
| 1 | settled 2026-12-01: `accepted` is New York time in 50 of 50 drawn filings from 2012 on, 25 in summer and 25 in winter (CK-3, `reports/tz.csv`) | | |
| 2 | settled 2026-12-01: a period end that is equally far from two month ends goes to the earlier one (35 of 35 facts, SPEC AP-3) | | |
| 3 | posting date of 2026q4.zip | look from Jan 4 on | M3.7 |
| 4 | settled 2026-12-01: from 2025q2 on the zips have 51 to 108% of the bytes of a year before, but the rows of `num.txt` are 99.5 to 105.8% and the kept numbers 90.0 to 96.8% of a year before (`manifest/fsds.csv`); 10-K and 10-Q filings are 90.5 to 97.5% (CK-1). The size of the zip says nothing about the kept data. CK-1 flags 2016q3 (a hole, SPEC 4.3) and 2024q1 (88.3%: in 2024 the 90-day limit fell on Monday, April 1, and 205 10-Ks were filed that day, so they are in 2024q2) | | |
| 5 | settled 2026-12-01: 64 listings were read, with two corrections (SPEC 7); 186 closed days to the end of 2027; CK-6 finds no filing accepted on a closed day. Days without a filing in the store and the reason: what-does-not-tie. The future days were computed from the federal holiday rules and not yet read from the EDGAR calendar and OPM pages | read both pages before the January lock | M3.10 |
| 6 | settled 2026-12-01: companyfacts 0.30 to 5.7 MB, median 3.0 MB, 848 MB for 300 companies; submissions median 0.16 MB; 60 MB compressed on disk for all 600 responses | | |
| 7 | whether openpyxl can write a data table that Excel accepts; same-sheet rule for its input cells; which program recalculates the workbook | try it | M1 |
| 8 | which Tableau edition is free, can save to Tableau Public and runs on this Mac; its limits | the download page in a browser (it refused an automated read) | later |
| 9 | "Enable release immutability" is shown for the repository | Settings, Releases | M3.10, before 2027-01-16 (M3.9, the early lock, was missed on 2026-12-13) |
| 10 | past fourth-quarter release dates of the three workbook candidates (only 2026 was read) | submissions feed | M1 |
| 11 | settled 2026-12-01: Badger Meter's 10-K was accepted 2026-02-17 16:23:04; it fails rule 4 (184.0 million paid for businesses in 2025, total assets 816.4 million) and was replaced by Chipotle in SPEC 28.1. Still open: rule 4 for the three candidates. First look in the companyconcept API at PaymentsToAcquireBusinessesNetOfCashAcquired: Old Dominion has nothing after 2010, Medpace and Chipotle never used the tag | 10-K notes | M1 |
| 12 | status of the SEC proposal of 2026-05-05 on semiannual reports | SEC page | before each lock |
| 13 | Damodaran's January 2027 update (announced for early January); the workbook uses the January 2026 files | page | M1 |
| 14 | the text of Foster (1977) was not read; the model is taken from its common description | a library, DOI 10.2308/tar-4493420 | M3.2 |
| 15 | settled in part 2026-12-01: no row of the 64 files reached the `coreg` reject rule (0 of 187,269,387), so rows of co-registrants carry a segment or are not in the file | | |
| 16 | `publishedAt` is set by GitHub when a draft is published (the API page read describes `created_at` only) | publish a test release in a private repository and look | M3.10 |
| 18 | in part settled 2026-12-01: the daily indexes of 2026-10-01 to 2026-11-30 list 272 10-K and 10-Q filings of the cohort, all 272 are stored (CK-10). For 2026-12-10, run on 2026-12-13: it stopped at 2026-12-07 because SEC answered 403, so 2026-12-07 to 2026-12-10 are not checked against the daily index (LOG 2026-12-13); the early lock was missed. Still to do for 2027-01-10 | `check index` from 2027-01-11 | M3.10 |
| 19 | settled 2026-12-01: 64 listings were read; two are committed in `tests/fixtures/daily_index` | | |
| 17 | the Docker fallback of SPEC 3.1 (the daemon was off) | run it if Homebrew fails | M2.1 |
