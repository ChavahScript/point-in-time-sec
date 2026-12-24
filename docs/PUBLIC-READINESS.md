# Public readiness check

Checked 2026-12-06 on `main` (12 commits ahead of `origin/main`, tree clean before this file). The owner decides when the repository goes public; nothing here changes its visibility. Every check is "pass" or "fix". "Fix (done)" was made in the commit that added this file; "fix (owner)" waits for the owner. Commands can be run again as written. On 2026-12-07 rows 1b and 1d and the sizes of sections 3 and 6 were corrected, section 5 got a line on the ids of the two clone runs, and item 3 of section 8 was done (LOG).

## Summary

| # | Check | Result |
|---|---|---|
| 1 | Personal data in history and files | pass; 1c decided on 2026-12-22: the name stays |
| 2 | Secrets | pass |
| 3 | Data licensing and attribution | pass |
| 4 | Every number in README is in `reports/` (M4 stop line) | pass for the tables and ranges; four free-text sources named below; the Microsoft line names its fixture since 2026-12-22 |
| 5 | Broken links | pass; two stale commit ids and one wrong directory name fixed |
| 6 | Files that should not be public | pass; the two files of the last row stay public (2026-12-22) |
| 7 | Licence and CI badge | licence pass; badge added on 2026-12-22 |
| 8 | Wording that is out of date | fix (owner), two lines; the third was done on 2026-12-07 |

## 1. Personal data

| Item | Command and result | Result |
|---|---|---|
| 1a. Author and committer names in history | `git log --format='%an <%ae>\|%cn <%ce>' \| sort \| uniq -c`: one identity on all 192 commits, a name and a GitHub `users.noreply.github.com` address. No personal address. | pass |
| 1b. Trailers in messages | `git log --format=%B \| grep -ci 'co-authored'`: 0 on `main` and on `origin/main`. On 2026-12-07 no subject holds "claude" or "anthropic" (`git log --format=%s \| grep -ciE 'claude\|anthropic'`: 0) and no message holds "anthropic" (`git log --format=%B \| grep -ci anthropic`: 0). "claude" occurs only as the file name `CLAUDE.md`, in the message bodies of c9928cf and e41590b, which are on `origin/main`, and of 4796e2d and ebb82db, which are not pushed yet (`git log -i --grep=claude --format=%h`). | pass |
| 1c. The real name in commits | The name on every commit is the owner's real name and is part of the pushed history. That is the owner's choice; a public repository shows it. If it should not show, only a rewrite of history (a decision of the owner, not made here) can change it. Decided on 2026-12-22: the name stays, and the repository went public with it. | pass |
| 1d. E-mail addresses in tracked files | `git grep -nIE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}' -- . ':!docs/PUBLIC-READINESS.md'` (this file quotes the addresses), 12 lines on 2026-12-07: only `Your Name your.address@example.com` (`.env.example:1`, `docs/SPEC.md:135`, `tests/spec/test_m2_1.py:86,227`, `tests/ingest/test_http.py:226`), `contact@test.invalid` and `t@test.invalid` in `tests/ingest/test_http.py:97,164,203,205` and `tests/spec/test_m2_1.py:294`, `user@www.sec.gov` (`tests/ingest/test_http.py:172`, a URL test) and a package author in `site/plotly.min.js:3862`. All placeholders or third-party credits. | pass |
| 1e. Phone numbers | `git grep -nIE '\(?[0-9]{3}\)?[-. ][0-9]{3}[-. ][0-9]{4}'` outside `reports/`, `tests/fixtures/`, `site/`: none. The SEC fixture `tests/fixtures/fsds_2009q2/sub.txt` has the address and phone columns empty on all 22 rows; `tests/fixtures/golden_rows/sub.txt` has only 12 columns (no address, phone or EIN); the recorded API files in `tests/fixtures/api_recorded/` (4 files, under 9 KB) have no address or phone. | pass |
| 1f. `pyproject.toml` authors | `pyproject.toml` has no `authors` table (lines 1 to 7: name, version, description, readme, license, python). `LICENSE:3` says "the Point-in-Time SEC Financials authors". | pass |
| 1g. Home paths and the owner's name in files | `git grep -nI '/Users/' -- . ':!docs/PUBLIC-READINESS.md'` and `git grep -nIiF -f private/readiness-names.txt`, a list of the owner's names and account handle that the owner keeps in `private/`, which is never tracked: none on 2026-12-07, run with the same patterns kept outside the repository. The list is not written here: in a tracked file it would put the names into the repository, and the search would find its own cell. | pass |
| 1h. Whole history, not only the tree | `git log -p --all --format= -- . ':!docs/PUBLIC-READINESS.md'`, searched on 2026-12-07 for `/Users/`, e-mail addresses, `ghp_`, `AKIA`, `sk-`, the list of 1g and the words of 1i: no home path, key or name; `sk-` occurs only inside words, a file name and library code. E-mail addresses: those of 1d, and Anthropic's noreply address in a co-author line that `CLAUDE.md` held from bb32f83 to e41590b. Words of 1i: the hits of 1i. `git log --all --format=%B`: no name, no e-mail address. This file's own history, `git log -p --all --format= -- docs/PUBLIC-READINESS.md`, searched for the list of 1g and the words of 1i: none. `git log --all -- private data .env` is empty: those paths were never tracked. | pass |
| 1i. Personal notes | `git grep -nIiE -f private/readiness-words.txt`, a list of words that personal notes would hold, which the owner keeps in `private/`: no note on 2026-12-07, run with the same words kept outside the repository. The hits are a sentence of `docs/SPEC.md` on the day EDGAR opens again after a holiday, words inside the library code of `site/plotly.min.js`, and the URL of data source S12 (Damodaran) in `docs/DATA.md` and `docs/SPEC.md`. The list is not written here: in a tracked file the search would find its own cell. | pass |

## 2. Secrets

| Item | Result |
|---|---|
| Keys, tokens, passwords in tracked files (`git grep -nIiE 'api[_-]?key\|secret\|token\|password\|BEGIN .*PRIVATE\|ghp_\|AKIA'`) | Only `password=ci` and `POSTGRES_PASSWORD: ci` (`.github/workflows/ci.yml:17,28,51,62`, `docs/TESTING.md:66,77`), `password=dev` in a local docker example (`docs/SPEC.md:123,127`) and the parser variable `token` in `scripts/mutation.py:292-295`. The first three are throwaway values for a container that lives for one job, as `docs/TESTING.md:91` says. pass |
| `.env` not tracked | `git ls-files \| grep -E '\.env'` prints only `.env.example`, which holds a placeholder (`.env.example:1`). `.gitignore:3-5` ignores `.env` and `.env.*` and keeps `.env.example`. `git log --all -- .env` is empty. pass |
| Other secret file types | `.gitignore:6-7` ignores `*.pem` and `*.key`; none tracked. pass |
| `SEC_USER_AGENT` | Not in any tracked file; the code refuses to run without it (`README.md:256`). pass |

## 3. Data licensing and attribution

| Item | Result |
|---|---|
| Source and terms stated | `README.md:255-258` names SEC EDGAR, quotes the permission to copy, asks to cite, uses no seal or logo, states the 2 requests a second limit. `docs/DATA.md:29` holds the same with the URL. pass |
| Raw SEC files not in the repository | `.gitignore` ignores `/data/` and `*.zip`; `manifest/fsds.csv` holds only names, hashes and counts. pass |
| Committed copies of SEC data | `tests/fixtures/fsds_2009q2/` (22 filings), `tests/fixtures/golden_rows/` (19 companies, 12 items, 3.6 MB `num.txt`) and `tests/fixtures/msft_fy2017/`, `adbe_fy2025/`. SEC data is public; README says so at line 257. pass |
| Third-party code in the tree | `site/plotly.min.js` (4.9 MB: 4,851,164 bytes, `wc -c site/plotly.min.js`) carries its MIT licence header (lines 1-6) and a BSD-3 notice for `ieee754` (line 3810), so the licence text travels with the file. pass |
| Damodaran and Treasury data | `README.md:260` says those files are not copied; no file of either is tracked. pass |
| No other vendor's data | Repository rule `CLAUDE.md:62`; `git ls-files` shows no price or vendor file. pass |

## 4. Numbers in README against `reports/` (M4 stop line)

Method. The generated tables (`<!-- table ... -->` blocks) are compared with `reports/` by a test, and `uv run python scripts/results.py` printed `different: none` today. For the free text, a script took every number of `README.md` outside those blocks and code fences (strict token match, thousands commas removed) and looked for it in every CSV, JSON, TXT and MD file of `reports/`. All but the following were found; each of those was then checked by hand.

| Text (README line) | Where the value is | Result |
|---|---|---|
| 0.785, 0.803, 0.434, 0.493 (98) | rounded from `reports/backtest_overall.csv` and `reports/backtest_difference.csv` (point 0.4927842...) | pass |
| 64.3% and 93.0% (98) | `reports/backtest_year.csv`, ridge, 2020 coverage 0.6433 and 2022 coverage 0.9298 | pass |
| 11.9%, 14.5%, 27.3%, 29.6% (212) | `reports/tags.csv`, column `no_revenue_percent`: 2019 on 11.85 to 14.51; 2011 to 2017 27.30 to 29.58 | pass |
| 5.66 GB, 3,999 (146, 144) | not in `reports/`: `manifest/fsds.csv` (sum of `bytes` 5,664,216,010; 2009q2 `num_read` 3,999, `num_kept` 405). 2.94 GB is 2,941,180,951 bytes in `reports/store.csv:8` | pass, source is `manifest/` |
| 89,950; 70,966; 18,984; 23,317 (21) | the Microsoft worked example: `docs/SPEC.md:515-525` and the fixture `tests/fixtures/msft_fy2017/`. Not in `reports/`. | done on 2026-12-22: the line names the fixture `tests/fixtures/msft_fy2017/` as the source of the four numbers |
| 1,296 tests passed, 160 s and 226 s (159) | `LOG.md` and `docs/AGENT-WORKFLOW.md:124,161`; no file of `reports/`. These are past runs on 2026-12-01 and are dated in the sentence. Today `CI=true uv run pytest -q` gives 1,336 passed, 28 deselected, 163.8 s. | pass as a dated claim; see 8 |

No number of README was found that disagrees with `reports/`.

## 5. Links

Command: a script over the 14 tracked `.md` files (outside code fences) tested every relative link and every `#anchor` against the files and headings: 0 broken. External links were not fetched (no network). Fixed in this commit, both in `README.md`:

- Line 119: `cd as-filed` named a directory that does not exist after `git clone` of a repository called `point-in-time-sec`; now `cd point-in-time-sec`. The paths `$HOME/.local/share/as-filed` on line 120 are a data directory chosen by the project and stay.
- Line 159: the commit ids `0207ce1` and `109bf07` are the ids from before the message edit of 2026-12-02 and do not exist on the remote. Now `603e6d7` and `3471438` (`docs/commit-map.csv`, rows 2 and 19). Other old ids in `LOG.md`, `docs/AGENT-WORKFLOW.md`, `docs/PLAN.md`, `docs/RESULTS.md` and `docs/what-does-not-tie.md` are explained by `LOG.md:153` and are left as they are (a reader maps them with `docs/commit-map.csv`); a note near the top of `docs/AGENT-WORKFLOW.md` would help (owner). On 2026-12-07 the citations of the same two runs, and of CI run 46784256677, in `docs/PLAN.md` and `docs/AGENT-WORKFLOW.md` were changed to these ids too; `LOG.md` keeps the old ones.

## 6. Files that should not be public

| Item | Result |
|---|---|
| `private/` untracked | `git ls-files private` is empty; ignored by `.gitignore:2`; never in history (1h). The folder holds personal notes, so it stays local. pass |
| `data/` untracked | ignored by `.gitignore:16`; never in history. pass |
| Large files | On 2026-12-07: 229 tracked files (`git ls-files \| wc -l`), 31.2 MB in the tree (`git ls-files -z \| xargs -0 cat \| wc -c`), `.git` 12.2 MB (`du -sk .git`, which prints KiB). Largest (`git ls-files -z \| xargs -0 wc -c \| sort -rn \| head -6`, under the total): `reports/backtest_forecasts.csv` 10.4 MB, `site/plotly.min.js` 4.9 MB, `reports/quarters_misses.csv` 3.8 MB, `tests/fixtures/golden_rows/num.txt` 3.6 MB, `reports/exploratory_torch_backtest.csv` 3.0 MB. MB here is 1,000,000 bytes. All below GitHub's 50 MB warning. No database dump, zip or parquet. pass |
| Working files | no `.xlsx`, `.twb`, `.hyper`, `.log`, `.DS_Store` tracked. pass |
| Files that talk about agents | `CLAUDE.md` and `docs/AGENT-WORKFLOW.md` are tracked and say that coding agents worked here. The owner has said commit messages and code should not say who wrote them (`CLAUDE.md:72` and the style rule of section 4); these two files are the rules and the workflow themselves. | decided on 2026-12-22: both stay public |

## 7. Licence and badge

| Item | Result |
|---|---|
| Licence file | `LICENSE`: MIT, holder "the Point-in-Time SEC Financials authors"; `pyproject.toml:6` `license = "MIT"`; `README.md:261` links it. pass |
| CI badge | none in `README.md`. fix (owner): after the repository exists on its final name, add `[![ci](https://github.com/<owner>/point-in-time-sec/actions/workflows/ci.yml/badge.svg)](https://github.com/<owner>/point-in-time-sec/actions/workflows/ci.yml)` under line 1. Not added here because a badge for a private repository shows nothing and the final owner and name are the owner's choice. Added on 2026-12-22 under line 1 of `README.md`, for `ChavahScript/point-in-time-sec`. |
| CI itself | `.github/workflows/ci.yml` has two jobs, `test` and `exploratory`; last local run of the CI command: 1,336 passed, 28 deselected; `uv run ruff check .` clean. pass |

## 8. Out-of-date wording (owner)

1. `README.md:9` says "Status on 2026-12-01 ... the first back-test exist". Since then the exploratory network was added (line 100) and the lock is days away. Update on the day of the lock, not before: the lock commands must not meet a changed README by accident.
2. `README.md:161` still says 1,296 tests; today the number is 1,336. The sentence is dated 2026-12-01 and is true as a record of that day.
3. `docs/PLAN.md` section 11, last row, listed the co-author line that two merge commits lacked as not done, because history is not rewritten. The messages were edited on 2026-12-02 (`LOG.md:153`) and no commit of `main` has a co-author line today (check 1b). Update the row. Done on 2026-12-07.

## Before going public

In this order: decide 1c and the last row of 6; add the badge (7); update the lines of 8 after the lock; turn on release immutability (`docs/LOCK-CHECKLIST.md` section 4) before the first release; then change the visibility yourself.

Done on 2026-12-22: 1c and the last row of 6 decided (the name and the two files stay); the badge added; release immutability on since 2026-12-13; the visibility changed to public and private vulnerability reporting turned on. The two lines of 8 wait for the lock, as written above. The line numbers of `README.md` cited in this file moved by two with the badge and were updated.
