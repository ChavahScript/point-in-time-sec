"""CK-10: 10-K and 10-Q filings of the daily index that the store does not hold (SPEC 17).

The daily index lists every filing of a day, whether or not it is in a quarterly file. The check
reads `form.YYYYMMDD.idx` of each open day of a range, one request a day, and compares accession
numbers of the original forms. It changes no data.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from asfiled import api, db
from asfiled.checks import REPORTS, report
from asfiled.config import EXIT_OK, Config, UsageError
from asfiled.http import Client
from asfiled.report_basic import print_table, read_csv

URL = "https://www.sec.gov/Archives/edgar/daily-index/{year}/QTR{quarter}/form.{day:%Y%m%d}.idx"
ORIGINALS = frozenset({"10-K", "10-Q"})
LINE = re.compile(
    r"(?P<form>\S+(?: \S+)*)\s{2,}.*\s(?P<cik>\d{1,10})\s+(?P<filed>\d{8}|\d{4}-\d{2}-\d{2})\s+"
    r"(?P<file>edgar/data/\S+?(?P<adsh>\d{10}-\d{2}-\d{6})\.txt)\s*"
)


@dataclass(frozen=True)
class Listed:
    """One line of a daily index."""

    form: str
    cik: int
    adsh: str


def parse(text: str) -> list[Listed]:
    """The 10-K and 10-Q lines of one `form.YYYYMMDD.idx`."""
    rows = []
    for line in text.splitlines():
        match = LINE.fullmatch(line.rstrip())
        if match and match["form"] in ORIGINALS:
            rows.append(Listed(match["form"], int(match["cik"]), match["adsh"]))
    return rows


def compare(
    listed: Mapping[dt.date, Iterable[Listed]], wanted: frozenset[int], stored: frozenset[str]
) -> tuple[list[tuple], list[tuple]]:
    """(one line per day, missing filings). A filing with several registrants counts once."""
    days, missing = [], []
    for day in sorted(listed):
        owners: dict[str, set[int]] = defaultdict(set)
        forms = {}
        for row in listed[day]:
            owners[row.adsh].add(row.cik)
            forms[row.adsh] = row.form
        mine = {adsh for adsh, ciks in owners.items() if ciks & wanted}
        lost = sorted(mine - stored)
        days.append((day, len(owners), len(mine), len(mine) - len(lost), len(lost)))
        missing += [(day, min(owners[adsh] & wanted), adsh, forms[adsh]) for adsh in lost]
    return days, missing


def open_days(first: dt.date, last: dt.date, closed: frozenset[dt.date]) -> list[dt.date]:
    """Monday to Friday without the closed days."""
    every = (first + dt.timedelta(days=i) for i in range((last - first).days + 1))
    return [day for day in every if day.isoweekday() <= 5 and day not in closed]


def run(args: argparse.Namespace, config: Config) -> int:
    """`check index --first D --last D [--cohort D]`."""
    if args.last < args.first:
        raise UsageError("--last is before --first")
    folder = config.api_dir / "checks" / "index"
    with db.connect(config.dsn) as conn:
        closed = frozenset(day for (day,) in conn.execute("select day from ref.closed_day"))
        adshs = conn.execute("select adsh, cik from raw.filing").fetchall()
        if args.cohort:
            wanted = frozenset(api.cohort_ciks(args.cohort))
        else:
            # Companies with a filing near the range, not all that ever existed.
            near = conn.execute(
                "select distinct cik from raw.filing"
                " where accepted between %s::date - 200 and %s::date + 200",
                (args.first, args.last),
            )
            wanted = frozenset(cik for (cik,) in near)
    listed = {}
    with Client.from_config(config) as client:
        for day in open_days(args.first, args.last, closed):
            path = folder / f"form.{day:%Y%m%d}.idx.gz"
            if not path.exists():
                url = URL.format(year=day.year, quarter=(day.month + 2) // 3, day=day)
                api.save_response(path, client.get(url))
            listed[day] = parse(api.read_response(path).decode("latin-1"))
    days, missing = compare(listed, wanted, frozenset(adsh for adsh, _ in adshs))
    name = f"index_{args.first}_{args.last}" + (f"_cohort_{args.cohort}" if args.cohort else "")
    header = ("day", "in_index", "of_wanted_companies", "stored", "missing")
    print_table(header, days)
    report(name, header, days)
    by_hand = {row["adsh"]: row["reason"] for row in read_csv(REPORTS / "api_manual.csv")}
    lines = [(*row, by_hand.get(row[2], "")) for row in missing]
    report(f"{name}_missing", ("day", "cik", "adsh", "form", "manual_list"), lines)
    total = Counter(row[4] > 0 for row in days)
    print(f"{len(wanted)} companies, missing {len(missing)} filings on {total[True]} days")
    return EXIT_OK
