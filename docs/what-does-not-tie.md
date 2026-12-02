# What does not tie

Every class of mismatch that the checks found, with its count, its cause and one filing. Counts come from `reports/`; the command that made each file is in `reports/runs.csv`. "Store" is the database of the 64 quarterly files (2009q2 and 2011q1 to 2026q3) and, where said, the API filings of 2026-10-01 to 2026-12-01.

## 1. Golden file (TESTING 7)

`uv run pytest -q -m golden`, first run on 4b5a896: 60 of 60 answers equal in the SQL and in the oracle; 56 numbers and 4 `expect_none`. No class of mismatch exists. Four answers were marked as doubtful before the comparison, because the documents themselves allow two readings:

| Case | Item | Why doubtful | Filing |
|---|---|---|---|
| g06 Dell, quarter to 2024-10-31 | net income | revised in later filings to 1,175 million; the first 10-Q printed 1,132 | 0001571996-25-000127 |
| g06 | total assets | the revised balance sheet is not printed, so the value stays as first reported | 0001571996-24-000143 |
| g07 Leggett & Platt, quarter to 2012-03-31 | revenue | 943.3 million from the unaudited quarterly table of the 10-K for 2013; three earlier filings print 946.8 | 0000058492-14-000002 |
| g08 Ecolab, quarter to 2009-09-30 | total assets | printed only in the 10-Q of 2009-11-06, before the load window: no value expected | 0001104659-09-063126 |

In six cases (g02, g04, g06, g07, g08, g10) the store's net income is `NetIncomeLoss`, the amount attributable to the registrant, and the transcription took that line too. A company that tags only `ProfitLoss` would give the amount with noncontrolling interests; no golden case has that.

## 2. Second SEC feed (CK-4)

`asfiled check feed2`, 2,000 values of the first 100 companies of the 2026-09-30 cohort.

| Run | Equal | Other classes | Cause |
|---|---|---|---|
| first (`reports/feed2_first_run.csv`) | 1,999 | 1 `period` | Wolverine World Wide, 0000110471-14-000008: capital spending of the 24 weeks to 2013-06-15. The day is 15 days from both month ends; the quarterly file uses 2013-05-31, SPEC AP-3 said the later month end. The rule was wrong (35 of 35 such facts in SEC's files go to the earlier month end) and was changed |
| after the change (`reports/feed2.csv`) | 2,000 | none | |

Both feeds come from the same XBRL filings, so agreement says that the loader reads the quarterly files as SEC's API does, not that the numbers are right.

## 3. Balance sheets (CK-2)

`asfiled check identity`, store with API filings: 543,784 (filing, date) pairs with both totals.

| Class | Pairs | Example |
|---|---|---|
| equal | 542,971 | |
| off by at most one dollar | 270 | rounding of the filer |
| one side is zero | 29 | 0001002014-14-000295, American Xanthan: assets 0, liabilities and equity 5,000 |
| opposite sign | 29 | 0001010549-14-000332, All Energy: 226,785 and -226,785 |
| a power of ten apart | 12 | 0000890163-20-000013, Lightning Gaming: 37,587,000 and 3,758,700 |
| below 0.1% | 168 | 0000078814-16-000040, Pitney Bowes: 6,141,462,000 and 6,141,461,000 |
| 0.1% to 5% | 131 | 0000318306-13-000022, Access Pharmaceuticals: 1,092,000 and 1,047,000 |
| above 5% | 174 | 0000040194-12-000020, Gateway Energy: -5,206,467 and 12,201,630 |

The store keeps what was filed. 349 companies have at least one miss above one dollar; most misses are in 2011 to 2015 (`reports/identity.csv`).

## 4. Quarters (CK-7, CK-8)

`asfiled check quarters`, quarters as known on the day of each 10-K, four income items (revenue, cost of revenue, operating income, net income), store with API filings.

Q1 + Q2 + Q3 against the nine months (CK-7): 148,040 of 177,347 fiscal years tie exactly (83.5%). The 29,307 others, by size (`reports/quarters_misses.csv`):

| Class | Years | Cause | Example |
|---|---|---|---|
| up to 1,000 dollars | 14,790 | each quarter and the nine months are rounded to thousands on their own | 0000950170-24-027907: 149,558,000 against 149,559,000 |
| below 0.1% | 4,084 | the same with millions | 0001047469-14-001176: 16,193,000,000 against 16,193,059,000 |
| 0.1% to 5% | 5,310 | not checked one by one. Possible causes: a quarter that a later filing recast while the nine months stayed as filed, a quarter and a nine-month number taken from different lines | 0001193125-12-476878: cost of revenue 5,180.9 million against 5,128.9 million |
| above 5% | 5,123 | not checked one by one. Possible causes as above, and signs or scales written wrong by the filer | 0001437749-25-009464: operating income 4,636,983 against 5,619,000 |

Derived revenue quarters at or below zero: 3,016 of all derived quarters, as known on the day of a 10-K. They are not refused when QT-8 and QT-9 do not see a change of basis; a forecast row that would need one as a label gets `nonpositive` (SPEC 19).

Fourth quarters, as known on the day of their 10-K: 201,590 rows of the four items. `missing_ytd` 9,600 (4.76%): no nine-month number was known in time, often because the 10-Q of the third quarter is not in the quarterly files. `basis_unknown` 5,721 (2.84%): the year changed on a day on which the nine months did not (QT-8, QT-9).

Derived fourth quarter against a three-month fourth quarter that companyfacts holds from a 10-K note (CK-8, 2012 to 2020, revenue and net income of the first 100 companies of the 2026-09-30 cohort): 777 of 845 equal (`reports/quarters_q4.csv`).

| Class | Count | Cause | Example |
|---|---|---|---|
| up to 1,000 dollars | 40 | rounding in thousands | 0000897101-13-001233: 102,011,000 against 102,010,000 |
| below 0.1% | 5 | rounding in millions | 0000064803-16-000074: 41,146 million against 41,145 million |
| 0.1% to 5% | 13 | the note prints another line: Dillard's net sales in the note, total revenue with other income in the statement (seven years in a row) | 0000028917-14-000049: 2,078.7 million against 2,034.0 million |
| above 5% | 10 | a scale error in the note, a restatement of a quarter | 0001193125-12-514931: net income 13,276,446 against 13,276 (thousands written as dollars) |


## 5. Filings that the quarterly files do not hold (CK-1, CK-6, CK-10)

| Class | Count | Cause | Example |
|---|---|---|---|
| hole of 2016q3 | 473 of 480 10-K and 10-Q filings of store companies, accepted 2016-08-29 to 2016-09-27 | `2016q3.zip` itself: its `sub.txt` has 6,139 rows against 7,455 a year before | 0000096536-16-000053, a 10-K of 2016-08-29 |
| other missing filings | 58 of 1,013 (5.7%) on the 18 open days around the hole | not in the quarterly files: no XBRL, or a filing that SEC did not process; not looked into one by one | `reports/index_2016-08-15_2016-10-07_missing.csv` |
| newest quarter | 0 of 272 filings of the 2026-09-30 cohort, 2026-10-01 to 2026-11-30 | | `reports/index_2026-10-01_2026-11-30_cohort_2026-09-30.csv` |
| quarter 2024q1 flagged by CK-1 | 88.3% of 2023q1 | the calendar: the 90-day limit fell on Monday 2024-04-01, when 205 10-Ks were filed, so they are in 2024q2 | |
| open days without a filing in the store | 25 | 16 in the hole; 6 in 2011, when few small filers sent XBRL; 2020-11-27, 2021-06-18 and 2022-07-05 were not looked up | `reports/days.csv` |

The numbers of a missing filing usually appear later as comparatives, so the store is late for them, never early. The cohort of 2016-09-30 holds 3 of the 455 companies concerned, the cohorts of 2015 and 2017 hold 22 and 19. Those companies miss one cohort; the scored back-test starts in 2018, when the comparatives are in.

## 6. Numbers dated by the filer in the wrong period

24 current-period facts were known on or before the period end that they name (`asfiled leak`, column `late_period`: 99 cells of `period_end`). Examples: Worthington, 0001564590-21-018309, a 10-Q for 2021-02-28 that tags equity with the date 2021-11-30; Citi Trends, 0001558370-20-011035, a 10-Q for 2020-07-31 with revenue for a quarter to 2020-10-31. Vicor's 10-K for 2025 (0001193125-26-085102) tags 407,701,000 as revenue of the quarter to 2025-09-30, which its 10-Q printed as 110,423,000; the store answers with the later number from 2026-03-02 on. The store keeps what was filed.

## 7. Numbers that are not in the store

| Class | Count | Cause |
|---|---|---|
| filings without a revenue item | 11.9 to 14.5% a year from 2019 on, 27.3 to 29.6% in 2011 to 2017 (`reports/tags.csv`) | tags outside the list of SPEC 6: `SalesRevenueGoodsNet` alone (up to 473 filings a quarter until 2019q2, 0 in the counted quarters after it, `reports/tags_goods_only.csv`), utilities, shell companies |
| a number with two values in one file | 1 key in 2012q1 | CONSOL Energy, 0001070412-12-000008: cash at the end of 2008, two values with the same key (LD-5); neither is kept |
| quarterly file rows rejected | 178,896,971 of 187,269,387 read | by rule (LD-3): other filings 86,147,512, other tags 78,145,621, segments 14,469,071, the rest below 0.1 million each (`manifest/fsds.csv`) |

## 8. Filings decided one by one from the documents (AP-7, AP-8)

14 API filings of 2026-10-26 to 2026-11-18 were on the manual list: 7 because the last three filings did not agree on one revenue tag, 7 because a prior-year number differed from the stored one. Each was decided from the face of the filing's statements; the notes in `reports/api_manual.csv` say what the filing prints. Six of the seven differences are recasts (discontinued operations, a change of the fiscal year end of subsidiaries, rounding to whole millions). The seventh, Katapult (0001785424-26-000009), prints the numbers of CCFI, the accounting acquirer in a merger of 2026-08-11, so the series of this registrant jumps; SPEC 31 does not join companies across such a change.
