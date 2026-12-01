"""An invented store and invented panel rows."""

from __future__ import annotations

import calendar
import datetime as dt
import os
import random
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from asfiled import db as database
from asfiled.api import months_before
from asfiled.load import Filing, insert_filings, insert_numbers
from asfiled.panel import (
    SECTORS,
    Member,
    PanelRow,
    Quarter,
    cohort_dates,
    cohort_in_force,
    make_row,
)

os.environ.setdefault("OMP_NUM_THREADS", "1")

CLOSED = Path(__file__).resolve().parents[1] / "fixtures" / "closed_days.csv"
FLOWS = ("Revenues", "OperatingIncomeLoss")
STOCKS = ("AccountsReceivableNetCurrent", "InventoryNet")


def quarter_end(index: int, year_end: int) -> dt.date:
    """The end of quarter number `index`; number 0 ends three months after the year end of 2009."""
    months = 2009 * 12 + year_end - 1 + 3 * (index + 1)
    year, month = months // 12, months % 12 + 1
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def company(rng: random.Random, cik: int, n_quarters: int) -> tuple[list[Filing], dict]:
    """The filings and numbers of one company."""
    year_end = rng.choice((12, 12, 12, 6, 9, 1))
    base = rng.randrange(60_000, 900_000)
    growth, wobble = rng.uniform(-0.01, 0.03), rng.uniform(0.01, 0.08)
    season = [1 + rng.uniform(-0.15, 0.15) for _ in range(4)]
    values: dict[str, list[int]] = {tag: [] for tag in (*FLOWS, *STOCKS)}
    for i in range(n_quarters):
        level = base * (1 + growth) ** i * season[i % 4] * (1 + rng.gauss(0, wobble))
        values["Revenues"].append(1000 * max(int(level), 1))
        values["OperatingIncomeLoss"].append(int(1000 * level * rng.uniform(0.02, 0.2)))
        values["AccountsReceivableNetCurrent"].append(int(1000 * level * rng.uniform(0.3, 0.5)))
        values["InventoryNet"].append(int(1000 * level * rng.uniform(0.1, 0.3)))
    has_inventory = rng.random() < 0.7
    filings, numbers = [], {}
    for i in range(n_quarters):
        period, fq = quarter_end(i, year_end), i % 4 + 1
        wait = rng.randrange(50, 75) if fq == 4 else rng.randrange(25, 45)
        day = period + dt.timedelta(days=wait)
        evening = rng.random() < 0.3
        accepted = dt.datetime.combine(day, dt.time(18 if evening else 16, rng.randrange(60)))
        adsh = f"{cik:010d}-{day.year % 100:02d}-{i + 1:06d}"
        filings.append(
            Filing(
                adsh=adsh,
                cik=cik,
                name=f"INVENTED {cik}",
                sic=rng.choice((2834, 7372, 1311, 2080, 3711, 4213, 5411, 7011)),
                countryba="US",
                afs="1-LAF",
                fye=f"{year_end:02d}{calendar.monthrange(2010, year_end)[1]}",
                form="10-K" if fq == 4 else "10-Q",
                period=period,
                filed=day,
                accepted=accepted,
                nciks=1,
            )
        )
        if i >= 4 and rng.random() < 0.015:
            changed = rng.randrange(i - fq - 3, i - fq + 1) if i - fq - 3 >= 0 else i - 4
            values["Revenues"][changed] += 1000 * rng.randrange(1, 900)
        lengths = [4] if fq == 4 else sorted({1, fq})
        for tag in FLOWS:
            for end in (i, i - 4):
                for qtrs in lengths:
                    if end - qtrs + 1 < 0:
                        continue
                    total = sum(values[tag][end - qtrs + 1 : end + 1])
                    numbers[adsh, tag, quarter_end(end, year_end), qtrs] = Decimal(total)
        for tag in STOCKS:
            if tag == "InventoryNet" and not has_inventory:
                continue
            numbers[adsh, tag, period, 0] = Decimal(values[tag][i])
    return filings, numbers


def panel_rows(n_companies: int, origins: list[dt.date], seed: int = 1) -> list[PanelRow]:
    """One row per company and origin. A label becomes known 20 to 130 days after the origin."""
    rows = []
    for i in range(n_companies):
        rng = random.Random(f"{seed} {i}")
        base, slope = rng.uniform(1e8, 1e9), rng.uniform(-0.01, 0.03)
        season = [rng.uniform(0.85, 1.15) for _ in range(4)]
        level = [base * (1 + slope) ** k * season[k % 4] * rng.gauss(1, 0.05) for k in range(90)]
        for origin in origins:
            day = origin - dt.timedelta(days=40)
            last = months_before(day, day.month % 3)
            if last > day:
                last = months_before(day, 3)
            k = (last.year - 2008) * 4 + last.month // 3
            revenue = {}
            for back in range(20):
                end = months_before(last, 3 * back)
                known = end + dt.timedelta(days=35)
                revenue[end] = Quarter(
                    end.year, end.month // 3, level[k - back], None, known, known
                )
            member = Member(
                cohort_in_force(origin),
                1001 + i,
                f"INVENTED {i}",
                SECTORS[i % 8],
                ("small", "mid", "large")[i % 3],
            )
            row = make_row(origin, member, {"revenue": revenue})
            if isinstance(row, str):
                continue
            wait = random.Random(f"{seed} {i} {origin}").randrange(20, 130)
            late = origin + dt.timedelta(days=wait)
            rows.append(replace(row, label=level[k + 1], label_known=late))
    return sorted(rows, key=lambda row: (row.origin, row.cik))


@pytest.fixture
def invented_rows():
    """The function panel_rows."""
    return panel_rows


@pytest.fixture
def invented_store(db):
    """A function that fills the empty store. `invented_store(40, 48, 1)` gives 40 companies with 48
    quarters from 2010 on, the cohorts up to the last filing, and the connection."""

    def fill(n_companies: int, n_quarters: int, seed: int, cohorts: bool = True):
        rng = random.Random(seed)
        db.execute("truncate raw.num, raw.filing, raw.batch")
        database.sync_closed_days(db, CLOSED)
        batch = db.execute(
            "insert into raw.batch (source, name, url, sha256, bytes, fetched_at, counts)"
            " values ('fixture', 'invented', '', %s, 0, '2026-12-01', '{}') returning batch_id",
            ("0" * 64,),
        ).fetchone()[0]
        for i in range(n_companies):
            filings, numbers = company(rng, 1001 + i, n_quarters)
            insert_numbers(db, insert_filings(db, batch, filings, "m"), numbers)
        database.refresh_views(db)
        last = db.execute("select max(known_date) from core.filing_clock").fetchone()[0]
        if cohorts:
            for day in cohort_dates():
                if day <= last:
                    db.execute("select report.cohort_build(%s)", (day,))
        return db

    return fill


@pytest.fixture
def change_future(db):
    """A function that multiplies by 10, or deletes, everything known after a day."""

    def change(day: dt.date, how: str) -> None:
        late = "(select filing_id from core.filing_clock where known_date > %s)"
        if how == "times_ten":
            db.execute(f"update raw.num set value = value * 10 where filing_id in {late}", (day,))
        else:
            db.execute("create temporary table late on commit drop as " + late[1:-1], (day,))
            db.execute("delete from raw.num where filing_id in (select filing_id from late)")
            db.execute("delete from raw.filing where filing_id in (select filing_id from late)")
            db.execute("drop table late")
        database.refresh_views(db)

    return change
