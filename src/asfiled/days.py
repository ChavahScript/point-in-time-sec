"""Days on which EDGAR was closed (SPEC 7)."""

from __future__ import annotations

import argparse
import datetime as dt
import re
from collections.abc import Iterable, Mapping
from typing import Any

from asfiled.config import ROOT, AsFiledError, Config
from asfiled.http import Client
from asfiled.report_basic import read_csv, write_csv

URL = "https://www.sec.gov/Archives/edgar/daily-index/{year}/QTR{quarter}/index.json"
FUTURE = ROOT / "reference" / "closed_days_future.csv"
OPEN = ROOT / "reference" / "edgar_open_days.csv"
"""Weekdays without an index file on which EDGAR accepted a filing all the same, with one filing
each as evidence."""
TARGET = ROOT / "reference" / "edgar_closed_days.csv"
FIRST_YEAR = 2011
INDEX_NAME = re.compile(r"form\.(\d{8})\.idx(?:\.gz)?")
Quarter = tuple[int, int]
Row = tuple[dt.date, str, str]


def listing_days(listing: Mapping[str, Any]) -> set[dt.date]:
    """Days that have a `form.YYYYMMDD.idx` in one quarterly listing. Some older quarters hold
    `form.YYYYMMDD.idx.gz` instead."""
    names = [item["name"] for item in listing["directory"]["item"]]
    found = [match.group(1) for name in names if (match := INDEX_NAME.fullmatch(name))]
    return {dt.datetime.strptime(text, "%Y%m%d").date() for text in found}


def quarter_bounds(quarter: Quarter) -> tuple[dt.date, dt.date]:
    """First and last calendar day of (year, 1 to 4)."""
    year, number = quarter
    first = dt.date(year, 3 * number - 2, 1)
    following = dt.date(year + (number == 4), 3 * (number % 4) + 1, 1)
    return first, following - dt.timedelta(days=1)


def closed_days(
    listings: Mapping[Quarter, Mapping[str, Any]],
    future: Iterable[Mapping[str, str]],
    proven_open: Iterable[dt.date] = (),
) -> list[Row]:
    """Weekdays without an index file, and later days from the future file.

    Days after the last listed file are not past days. A weekday of a quarter whose listing is
    missing counts as not listed, so it comes from the future file too. A day of `proven_open` is
    open although its index file is missing.
    """
    future_rows = {dt.date.fromisoformat(row["day"]): row for row in future}
    open_days = set().union(*(listing_days(listing) for listing in listings.values()))
    if not open_days:
        raise AsFiledError("the listings hold no form.YYYYMMDD.idx file; nothing was written")
    last = max(open_days)
    open_days |= set(proven_open)
    covered: set[dt.date] = set()
    rows: list[Row] = []
    for quarter in sorted(listings):
        day, end = quarter_bounds(quarter)
        source = URL.format(year=quarter[0], quarter=quarter[1])
        while day <= min(end, last):
            covered.add(day)
            if day.isoweekday() <= 5 and day not in open_days:
                known = future_rows.get(day)
                rows.append((day, known["reason"] if known else "no daily index file", source))
            day += dt.timedelta(days=1)
    for day, row in future_rows.items():
        if day not in covered and day > last:
            rows.append((day, row["reason"], row["source"]))
    return sorted(rows)


def _nth_weekday(year: int, month: int, weekday: int, number: int) -> dt.date:
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (number - 1))


def _observed(day: dt.date) -> dt.date:
    """The weekday on which a holiday that falls on a weekend is kept."""
    return day + dt.timedelta(days={5: -1, 6: 1}.get(day.weekday(), 0))


def federal_holidays(year: int) -> set[dt.date]:
    """Observed federal holidays of one year, as OPM lists them (CK-6). Inauguration Day is one."""
    last_may = dt.date(year, 5, 31)
    days = {
        _observed(dt.date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),
        _nth_weekday(year, 2, 0, 3),
        last_may - dt.timedelta(days=last_may.weekday()),
        _observed(dt.date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),
        _nth_weekday(year, 10, 0, 2),
        _observed(dt.date(year, 11, 11)),
        _nth_weekday(year, 11, 3, 4),
        _observed(dt.date(year, 12, 25)),
        _observed(dt.date(year + 1, 1, 1)),
    }
    if year >= 2021:
        days.add(_observed(dt.date(year, 6, 19)))
    if year % 4 == 1:
        inauguration = dt.date(year, 1, 20)
        days.add(inauguration + dt.timedelta(days=inauguration.weekday() == 6))
    return {day for day in days if day.year == year}


def run_fetch(args: argparse.Namespace, config: Config) -> int:
    """`fetch days`: read every quarterly listing since 2011 and write the table."""
    today = dt.date.today()
    wanted = [(y, q) for y in range(FIRST_YEAR, today.year + 1) for q in range(1, 5)]
    started = today - dt.timedelta(days=4)
    wanted = [quarter for quarter in wanted if quarter_bounds(quarter)[0] <= started]
    listings = {}
    with Client.from_config(config) as client:
        for year, number in wanted:
            listings[year, number] = client.get_json(URL.format(year=year, quarter=number))
    proven = [dt.date.fromisoformat(row["day"]) for row in read_csv(OPEN)]
    rows = closed_days(listings, read_csv(FUTURE), proven)
    write_csv(TARGET, ("day", "reason", "source"), rows)
    print(f"{len(wanted)} listings read, {len(rows)} closed days written")
    return 0
