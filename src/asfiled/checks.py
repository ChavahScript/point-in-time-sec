"""Checks CK-1 to CK-8 (SPEC 17). A check reads, prints and writes reports/; it never changes data.

CK-3, CK-4 and CK-8 ask SEC, one request at a time. Responses are kept in data/api/checks/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import psycopg

from asfiled import api, days, db
from asfiled.config import EXIT_CHECK, EXIT_OK, ROOT, Config, UsageError
from asfiled.http import Client
from asfiled.report_basic import git_commit, print_table, read_csv, write_csv

REPORTS = ROOT / "reports"
COHORT = REPORTS / "cohort_2026-09-30.csv"
COHORT_SALT = "as-filed-cohort-v1"
TZ_SALT = "as-filed-tz-v1"
FEED_SALT = "as-filed-feed2-v1"
TZ_PER_SEASON = 25
TZ_FROM = dt.datetime(2012, 1, 1)
FEED_COMPANIES = 100
Q4_YEARS = (2012, 2020)
POWERS = (10, 100, 1000, 10**6)
Q_ITEMS = ("revenue", "cost_of_revenue", "operating_income", "net_income")
REFUSALS = ("no_fye", "fye_changed", "off_calendar", "missing_ytd", "basis_unknown")


def digest(salt: str, text: str) -> str:
    """A fixed order that does not depend on the rows around a row."""
    return hashlib.sha256(f"{text}:{salt}".encode("ascii")).hexdigest()


def share(part: int, whole: int) -> str:
    """A percentage with two decimals, or nothing."""
    return f"{100 * part / whole:.2f}" if whole else ""


def report(name: str, header: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    """Write one table of reports/ with the commit of the code, and say so."""
    commit = git_commit()
    write_csv(REPORTS / f"{name}.csv", (*header, "commit"), [(*row, commit) for row in rows])
    print(f"reports/{name}.csv: {len(rows)} rows")


# CK-1


@dataclass(frozen=True)
class QuarterCount:
    """Filings kept in one quarter file next to the same quarter a year earlier."""

    quarter: str
    filings: int
    year_ago: int | None
    flagged: bool


def flag_drops(counts: Mapping[str, int]) -> list[QuarterCount]:
    """A quarter is flagged when it is more than 10% below the same quarter a year earlier."""
    result = []
    for quarter in sorted(counts):
        before = counts.get(f"{int(quarter[:4]) - 1}{quarter[4:]}")
        flagged = before is not None and 10 * counts[quarter] < 9 * before
        result.append(QuarterCount(quarter, counts[quarter], before, flagged))
    return result


def run_counts(args: argparse.Namespace, config: Config) -> int:
    """CK-1. Exit 1 when a quarter is flagged."""
    with db.connect(config.dsn) as conn:
        rows = conn.execute(
            "select name, (counts->>'n_10k')::int, (counts->>'n_10q')::int from raw.batch"
            " where source = 'fsds' order by name"
        ).fetchall()
    parts = {name: (n_10k, n_10q) for name, n_10k, n_10q in rows}
    result = flag_drops({name: sum(pair) for name, pair in parts.items()})
    header = ("quarter", "n_10k", "n_10q", "filings", "year_ago", "percent_of_year_ago", "flagged")
    table = [
        (
            row.quarter,
            *parts[row.quarter],
            row.filings,
            row.year_ago,
            share(row.filings, row.year_ago or 0),
            row.flagged,
        )
        for row in result
    ]
    print_table(header, table)
    report("counts", header, table)
    flagged = [row.quarter for row in result if row.flagged]
    print(f"more than 10% below the year before: {', '.join(flagged) or 'none'}")
    return EXIT_CHECK if flagged else EXIT_OK


# CK-2

IDENTITY_SQL = """
    select a.adsh, a.cik, a.ddate, a.value, l.value
      from core.fact_version a
      join core.fact_version l
        on l.filing_id = a.filing_id
       and l.cik = a.cik
       and l.ddate = a.ddate
       and l.qtrs = a.qtrs
     where a.item = 'total_assets'
       and l.item = 'liabilities_and_equity'
     order by a.adsh, a.ddate
"""


IDENTITY_CLASSES = (
    "equal",
    "up_to_one_dollar",
    "one_side_zero",
    "opposite_sign",
    "power_of_ten",
    "below_0.1_percent",
    "0.1_to_5_percent",
    "above_5_percent",
)


def identity_class(assets: Decimal, other: Decimal) -> str:
    """How far the two totals of one balance sheet are apart. The first class that fits."""
    gap, larger = abs(assets - other), max(abs(assets), abs(other))
    smaller = min(abs(assets), abs(other))
    if gap == 0:
        return "equal"
    if gap <= 1:
        return "up_to_one_dollar"
    if smaller == 0:
        return "one_side_zero"
    if assets == -other:
        return "opposite_sign"
    if any(abs(larger / smaller / power - 1) < Decimal("0.001") for power in POWERS):
        return "power_of_ten"
    if 1000 * gap < larger:
        return "below_0.1_percent"
    return "0.1_to_5_percent" if 20 * gap <= larger else "above_5_percent"


def difference_class(first: Decimal, second: Decimal) -> str:
    """Size of the difference of two numbers that should be equal (CK-7, CK-8)."""
    gap, larger = abs(first - second), max(abs(first), abs(second))
    if gap == 0:
        return "equal"
    if gap <= 1000:
        return "up_to_1000_dollars"
    if 1000 * gap < larger:
        return "below_0.1_percent"
    return "0.1_to_5_percent" if 20 * gap <= larger else "above_5_percent"


def run_identity(args: argparse.Namespace, config: Config) -> int:
    """CK-2: every balance sheet that does not tie by more than one dollar is listed."""
    with db.connect(config.dsn) as conn:
        rows = [
            (*row, identity_class(row[3], row[4])) for row in conn.execute(IDENTITY_SQL).fetchall()
        ]
    counts = Counter(row[-1] for row in rows)
    summary = [(name, counts[name], share(counts[name], len(rows))) for name in IDENTITY_CLASSES]
    summary.append(("pairs", len(rows), share(len(rows), len(rows))))
    print_table(("class", "pairs", "percent"), summary)
    report("identity_summary", ("class", "pairs", "percent"), summary)
    misses = [(*row[:5], row[3] - row[4], row[5]) for row in rows if abs(row[3] - row[4]) > 1]
    columns = ("adsh", "cik", "ddate", "total_assets", "liabilities_and_equity", "difference")
    report("identity", (*columns, "class"), misses)
    return EXIT_OK


# CK-3


def to_minute(moment: dt.datetime) -> dt.datetime:
    """Rounded to the nearest minute; 30 seconds go up."""
    return (moment + dt.timedelta(seconds=30)).replace(second=0, microsecond=0)


def is_summer(moment: dt.datetime) -> bool:
    """Whether a New York wall clock time is in daylight saving time."""
    return bool(moment.replace(tzinfo=api.NEW_YORK).dst())


def draw_tz(filings: Iterable[tuple[str, int, dt.date, dt.datetime]]) -> list[tuple]:
    """25 filings of summer time and 25 of winter time, in digest order."""
    chosen: dict[bool, list[tuple]] = {True: [], False: []}
    for filing in sorted(filings, key=lambda row: digest(TZ_SALT, row[0])):
        season = chosen[is_summer(filing[3])]
        if len(season) < TZ_PER_SEASON:
            season.append(filing)
    return chosen[True] + chosen[False]


class Cache:
    """Responses of the checks, stored once."""

    def __init__(self, client: Client, config: Config) -> None:
        self._client = client
        self._folder = config.api_dir / "checks"

    def json(self, url: str) -> Any:
        path = self._folder / (url.rsplit("/", 1)[1].replace(".json", "") + self._kind(url))
        if not path.exists():
            api.save_response(path, self._client.get(url))
        return json.loads(api.read_response(path), parse_float=Decimal)

    @staticmethod
    def _kind(url: str) -> str:
        return ".companyfacts.json.gz" if "companyfacts" in url else ".submissions.json.gz"


def feed_time(cache: Cache, cik: int, adsh: str, filed: dt.date) -> dt.datetime | None:
    """The acceptance time of one filing in the submissions feed, New York, to the second."""
    feed = cache.json(api.SUBMISSIONS_URL.format(cik=cik))["filings"]
    blocks = [feed["recent"]]
    for extra in feed["files"]:
        first, last = (dt.date.fromisoformat(extra[k]) for k in ("filingFrom", "filingTo"))
        if first <= filed <= last:
            blocks.append(cache.json(f"https://data.sec.gov/submissions/{extra['name']}"))
    for block in blocks:
        for number, accepted in zip(
            block["accessionNumber"], block["acceptanceDateTime"], strict=True
        ):
            if number == adsh:
                return api.new_york(accepted)
    return None


def run_tz(args: argparse.Namespace, config: Config) -> int:
    """CK-3: file time against feed time, 50 of 50."""
    with db.connect(config.dsn) as conn:
        filings = conn.execute(
            "select f.adsh, f.cik, f.filed, f.accepted from raw.filing f join raw.batch b"
            " using (batch_id) where b.source = 'fsds' and f.accepted >= %s",
            (TZ_FROM,),
        ).fetchall()
    drawn = draw_tz(filings)
    if len(drawn) < 2 * TZ_PER_SEASON:
        raise UsageError(f"only {len(drawn)} filings to draw from; load more quarters")
    table = []
    with Client.from_config(config) as client:
        cache = Cache(client, config)
        for adsh, cik, filed, accepted in drawn:
            found = feed_time(cache, cik, adsh, filed)
            same = found is not None and to_minute(found) == accepted
            season = "summer" if is_summer(accepted) else "winter"
            table.append((adsh, cik, season, accepted, found, same))
    table.sort()
    report("tz", ("adsh", "cik", "season", "accepted_file", "accepted_feed", "equal"), table)
    agreed = sum(row[-1] for row in table)
    print(f"agreed: {agreed} of {len(table)}")
    for row in table:
        if not row[-1]:
            print(f"  differs: {row[0]} file {row[3]} feed {row[4]}")
    return EXIT_OK if agreed == len(table) else EXIT_CHECK


# CK-4


def cohort_order() -> list[int]:
    """The companies of the 2026-09-30 cohort in digest order (SPEC 18)."""
    rows = read_csv(COHORT)
    if not rows:
        raise UsageError("reports/cohort_2026-09-30.csv is missing; run: asfiled cohort build")
    return sorted((int(row["cik"]) for row in rows), key=lambda c: digest(COHORT_SALT, f"{c:010d}"))


Value = tuple[str, str, str, dt.date, int, Decimal | None]
"""(item, adsh, tag, ddate, qtrs, value)."""


def draw_values(values: Iterable[Value], n: int) -> list[Value]:
    """n values in digest order, one item after the other, so that items are spread evenly."""
    by_item: dict[str, list[Value]] = defaultdict(list)
    for value in values:
        by_item[value[0]].append(value)
    queues = []
    for item in sorted(by_item):
        queue = sorted(
            by_item[item], key=lambda v: digest(FEED_SALT, f"{v[1]} {v[2]} {v[3]} {v[4]}")
        )
        queues.append(queue)
    drawn: list[Value] = []
    depth = 0
    while len(drawn) < n and any(depth < len(queue) for queue in queues):
        drawn += [queue[depth] for queue in queues if depth < len(queue)]
        depth += 1
    return drawn[:n]


def compare_value(
    value: Value, facts: Sequence[Mapping[str, Any]]
) -> tuple[str, Decimal | None, str]:
    """The class of TESTING CK-T5, the number of the feed, and a detail of the class.

    `facts` are the USD facts of the tag. equal: same accession, tag, rounded period and value.
    value: another value for that period. period: the same value in another period of the filing.
    only_fsds: the feed has no such fact. only_api: the number to compare is missing (None).
    """
    _, adsh, _, ddate, qtrs, stored = value
    mine = [fact for fact in facts if fact["accn"] == adsh]
    found = []
    for fact in mine:
        end = dt.date.fromisoformat(fact["end"])
        start = dt.date.fromisoformat(fact["start"]) if fact.get("start") else None
        if (api.round_ddate(end)[0], api.round_qtrs(start, end)) == (ddate, qtrs):
            found.append(Decimal(fact["val"]))
    if stored is None:
        return ("only_api", found[0], "") if found else ("equal", None, "missing in both")
    if stored in found:
        return "equal", stored, ""
    if found:
        return "value", found[0], ""
    if any(Decimal(fact["val"]) == stored for fact in mine):
        return "period", stored, "the filing has this value for another period"
    if mine:
        return "only_fsds", None, "the filing has this tag for other periods and values"
    return "only_fsds", None, "no fact of this filing and tag"


def usd_facts(companyfacts: Mapping[str, Any], tag: str) -> list[Mapping[str, Any]]:
    """The USD facts of one us-gaap tag."""
    concepts = companyfacts.get("facts", {}).get("us-gaap", {})
    return concepts.get(tag, {}).get("units", {}).get("USD", [])


def run_feed2(args: argparse.Namespace, config: Config) -> int:
    """CK-4: a second SEC feed, made from the same filings. Differences get a cause, not a fix."""
    per_company = args.n // FEED_COMPANIES
    if per_company < 1:
        raise UsageError(f"--n must be at least {FEED_COMPANIES}")
    table = []
    with db.connect(config.dsn) as conn, Client.from_config(config) as client:
        cache = Cache(client, config)
        for cik in cohort_order()[:FEED_COMPANIES]:
            values = conn.execute(
                "select t.item, f.adsh, n.tag, n.ddate, n.qtrs, n.value from raw.num n"
                " join raw.filing f using (filing_id) join raw.batch b using (batch_id)"
                " join ref.item_tag t using (tag) where f.cik = %s and b.source = 'fsds'",
                (cik,),
            ).fetchall()
            companyfacts = cache.json(api.FACTS_URL.format(cik=cik))
            for value in draw_values(
                [(i, a, t, d, q, v) for i, a, t, d, q, v in values], per_company
            ):
                cause, other, detail = compare_value(value, usd_facts(companyfacts, value[2]))
                item, adsh, tag, ddate, qtrs, stored = value
                table.append((cik, adsh, item, tag, ddate, qtrs, stored, other, cause, detail))
    table.sort(key=lambda row: row[:6])
    columns = ("cik", "adsh", "item", "tag", "ddate", "qtrs", "stored", "feed", "result", "detail")
    report("feed2", columns, table)
    counted = Counter(row[-2] for row in table)
    summary = [(name, count, share(count, len(table))) for name, count in sorted(counted.items())]
    print_table(("result", "values", "percent"), summary)
    report("feed2_summary", ("result", "values", "percent"), summary)
    return EXIT_OK


# CK-5

TAGS_SQL = """
    with f as (
      select filing_id, extract(year from filed)::int as year
        from raw.filing
    ),
    n as (
      select n.filing_id,
             bool_or(t.item = 'revenue') as revenue,
             bool_or(n.tag = 'NetIncomeLoss') as first_income,
             bool_or(n.tag = 'ProfitLoss') as second_income
        from raw.num n
        join ref.item_tag t using (tag)
       group by n.filing_id
    )
    select f.year,
           count(*) as filings,
           count(*) filter (where n.filing_id is null) as no_number,
           count(*) filter (where not coalesce(n.revenue, false)) as no_revenue,
           count(*) filter (where n.second_income and not n.first_income) as second_income
      from f
      left join n using (filing_id)
     group by f.year
     order by f.year
"""


def run_tags(args: argparse.Namespace, config: Config) -> int:
    """CK-5: filings without a revenue item, by year of the filing date."""
    with db.connect(config.dsn) as conn:
        rows = conn.execute(TAGS_SQL).fetchall()
        goods = conn.execute(
            "select name, (counts->>'goods_only')::int from raw.batch where source = 'fsds'"
            " order by name"
        ).fetchall()
    header = (
        "year",
        "filings",
        "no_listed_number",
        "no_revenue_item",
        "no_revenue_percent",
        "only_second_net_income_tag",
    )
    table = [(y, n, none, rev, share(rev, n), second) for y, n, none, rev, second in rows]
    print_table(header, table)
    report("tags", header, table)
    columns = ("quarter", "only_sales_revenue_goods_net")
    print_table(columns, goods)
    report("tags_goods_only", columns, goods)
    return EXIT_OK


# CK-6


def compare_days(
    closed: Mapping[dt.date, str], filings: Mapping[dt.date, int], quarters: Iterable[str]
) -> list[tuple[dt.date, str, int | None]]:
    """(day, kind, filings) for the three parts of CK-6, within the loaded quarters."""
    rows: list[tuple[dt.date, str, int | None]] = []
    for quarter in sorted(quarters):
        day, end = days.quarter_bounds((int(quarter[:4]), int(quarter[5])))
        holidays = days.federal_holidays(day.year)
        while day <= end:
            weekday = day.isoweekday() <= 5
            count = filings.get(day, 0)
            if weekday and day not in closed and count == 0:
                rows.append((day, "open_without_filing", 0))
            if day in closed and count:
                rows.append((day, "closed_with_filing", count))
            if not weekday and count:
                rows.append((day, "weekend_with_filing", count))
            if weekday and day in closed and day not in holidays:
                rows.append((day, "closed_not_a_holiday", None))
            if weekday and day not in closed and day in holidays:
                rows.append((day, "open_on_a_holiday", None))
            day += dt.timedelta(days=1)
    return rows


def run_days(args: argparse.Namespace, config: Config) -> int:
    """CK-6: closed days against the store and against the rule for federal holidays."""
    with db.connect(config.dsn) as conn:
        closed = dict(conn.execute("select day, reason from ref.closed_day").fetchall())
        filings = dict(
            conn.execute("select accepted::date, count(*) from raw.filing group by 1").fetchall()
        )
        names = conn.execute(
            "select name from raw.batch where source = 'fsds' and name >= '2011q1'"
        ).fetchall()
    rows = compare_days(closed, filings, [name for (name,) in names])
    header = ("day", "kind", "filings")
    print_table(header, rows)
    report("days", header, rows)
    bad = [row for row in rows if row[1] == "closed_with_filing"]
    print(f"filings accepted on closed days: {sum(row[2] or 0 for row in bad)}")
    return EXIT_CHECK if bad else EXIT_OK


# CK-7

ANNUAL_SQL = """
    select known_date, array_agg(distinct cik order by cik)
      from core.filing_clock
     where form = '10-K'
     group by known_date
     order by known_date
"""

YEAR_SQL = """
    with k as (
      select distinct on (cik) cik, adsh, period
        from core.filing_clock
       where form = '10-K'
         and known_date = %(t)s
         and cik = any(%(ciks)s)
       order by cik, accepted desc, adsh desc
    ),
    q as materialized (
      select cik, item, fy, fq, ddate, value, method, reason
        from core.quarters(%(t)s, %(ciks)s)
       where item = any(%(items)s)
    ),
    nine as materialized (
      select cik, item, ddate, value
        from core.as_of(%(t)s, %(ciks)s)
       where qtrs = 3
         and item = any(%(items)s)
    )
    select k.cik, k.adsh, q.item, q.fy, q.fq, q.ddate, q.value, q.method, q.reason, y.value
      from q
      join k
        on k.cik = q.cik
       and q.ddate <= k.period
       and q.ddate > (date_trunc('month', k.period) - interval '11 months' - interval '1 day')::date
      left join nine y
        on y.cik = q.cik
       and y.item = q.item
       and y.ddate = q.ddate
       and q.fq = 3
     order by k.cik, q.item, q.ddate
"""


@dataclass
class YearCount:
    """CK-7 counts of one calendar year and item."""

    rows: int = 0
    values: int = 0
    derived: int = 0
    derived_nonpositive: int = 0
    fourth_quarters: int = 0
    checked: int = 0
    ties: int = 0

    def __post_init__(self) -> None:
        self.refused: Counter[str] = Counter()
        self.refused_fourth: Counter[str] = Counter()


def count_year(
    rows: Iterable[tuple], counts: dict[tuple[int, str], YearCount], misses: list[tuple]
) -> None:
    """Add the quarters of the fiscal years that ended with the 10-Ks of one day."""
    groups: dict[tuple[int, str, str], dict[int, tuple]] = defaultdict(dict)
    for row in rows:
        cik, adsh, item, _, fq, ddate, value, method, reason, _ = row
        count = counts.setdefault((ddate.year, item), YearCount())
        count.rows += 1
        count.values += value is not None
        if reason is not None:
            count.refused[reason] += 1
        if fq == 4:
            count.fourth_quarters += 1
            if reason is not None:
                count.refused_fourth[reason] += 1
        if value is not None and method in ("ytd_diff", "fy_minus_ytd3"):
            count.derived += 1
            count.derived_nonpositive += item == "revenue" and value <= 0
        if fq is not None:
            groups[cik, adsh, item][fq] = row
    for (cik, adsh, item), by_quarter in groups.items():
        parts = [by_quarter[fq][6] if fq in by_quarter else None for fq in (1, 2, 3)]
        nine = by_quarter[3][9] if 3 in by_quarter else None
        if nine is None or any(part is None for part in parts):
            continue
        ddate = by_quarter[3][5]
        count = counts[ddate.year, item]
        count.checked += 1
        count.ties += sum(parts) == nine
        if sum(parts) != nine:
            misses.append(
                (cik, adsh, item, ddate, sum(parts), nine, difference_class(sum(parts), nine))
            )


def check_sums(conn: psycopg.Connection) -> None:
    """CK-7: quarters as known on the day of each 10-K."""
    counts: dict[tuple[int, str], YearCount] = {}
    misses: list[tuple] = []
    for day, ciks in conn.execute(ANNUAL_SQL).fetchall():
        values = {"t": day, "ciks": ciks, "items": list(Q_ITEMS)}
        count_year(conn.execute(YEAR_SQL, values).fetchall(), counts, misses)
    header = (
        "year",
        "item",
        "rows",
        "values",
        "derived",
        "derived_revenue_not_positive",
        "fourth_quarters",
        *(f"refused_{code}" for code in REFUSALS),
        *(f"fourth_refused_{code}" for code in REFUSALS),
        "three_quarters_checked",
        "three_quarters_tie",
        "tie_percent",
    )
    table = [
        (
            year,
            item,
            c.rows,
            c.values,
            c.derived,
            c.derived_nonpositive,
            c.fourth_quarters,
            *(c.refused[code] for code in REFUSALS),
            *(c.refused_fourth[code] for code in REFUSALS),
            c.checked,
            c.ties,
            share(c.ties, c.checked),
        )
        for (year, item), c in sorted(counts.items())
    ]
    report("quarters", header, table)
    columns = ("cik", "adsh_10k", "item", "ddate", "sum_of_quarters", "nine_months", "class")
    report("quarters_misses", columns, sorted(misses))
    classes = Counter(row[-1] for row in misses)
    print("misses by size: " + ", ".join(f"{name} {n:,}" for name, n in sorted(classes.items())))
    checked, ties = (sum(getattr(c, name) for c in counts.values()) for name in ("checked", "ties"))
    refused = sum((c.refused_fourth for c in counts.values()), Counter())
    fourth = sum(c.fourth_quarters for c in counts.values())
    below = sum(c.derived_nonpositive for c in counts.values())
    print(f"three quarters equal nine months: {ties:,} of {checked:,} ({share(ties, checked)}%)")
    print(f"derived revenue at or below zero: {below:,}")
    for code in REFUSALS:
        print(f"fourth quarters refused, {code}: {refused[code]:,} of {fourth:,}")


# CK-8

FOURTH_SQL = """
    select q.item, q.ddate, q.value, k.adsh
      from core.filing_clock k
     cross join lateral core.quarters(k.known_date, array[k.cik]) q
     where k.cik = %s
       and k.form = '10-K'
       and q.ddate = k.period
       and q.fq = 4
       and q.method = 'fy_minus_ytd3'
       and q.value is not null
       and q.item in ('revenue', 'net_income')
       and extract(year from q.ddate) between %s and %s
     order by q.item, q.ddate, k.adsh
"""


def check_fourth(conn: psycopg.Connection, cache: Cache) -> None:
    """CK-8: the three-month fourth quarter of 10-K notes against year minus nine months."""
    ranked = api.tags_by_item(conn)
    table = []
    for cik in cohort_order()[:FEED_COMPANIES]:
        rows = conn.execute(FOURTH_SQL, (cik, *Q4_YEARS)).fetchall()
        if not rows:
            continue
        companyfacts = cache.json(api.FACTS_URL.format(cik=cik))
        for item, ddate, value, adsh in rows:
            printed = None
            for tag in ranked[item]:
                facts = api.facts_by_filing(companyfacts, [tag], [adsh])[adsh]
                key = (tag, ddate, 1)
                printed = None if key in facts.conflicts else facts.numbers.get(key)
                if printed is not None:
                    break
            if printed is not None:
                size = difference_class(value, printed)
                table.append((cik, adsh, item, ddate, value, printed, value == printed, size))
    header = ("cik", "adsh_10k", "item", "ddate", "year_minus_nine_months", "printed", "equal")
    header += ("class",)
    report("quarters_q4", header, sorted(table))
    same = sum(row[-1] for row in table)
    percent = share(same, len(table))
    print(f"printed fourth quarters that agree: {same:,} of {len(table):,} ({percent}%)")


def run_quarters(args: argparse.Namespace, config: Config) -> int:
    """CK-7, and CK-8 unless --no-network is given."""
    with db.connect(config.dsn) as conn:
        check_sums(conn)
        if not args.no_network:
            with Client.from_config(config) as client:
                check_fourth(conn, Cache(client, config))
    return EXIT_OK
