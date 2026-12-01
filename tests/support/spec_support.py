"""Shared helpers of the specification, property, end-to-end and full-store tests.

Everything here follows docs/SPEC.md and the published relations and functions. Nothing is taken
from the code under test.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import psycopg.conninfo

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
TOY_FIXTURES = ("toy_a", "toy_cal", "leak_toy", "msft_fy2017", "adbe_fy2025")
ALL_FIXTURES = (*TOY_FIXTURES, "fsds_2009q2")

MSFT, ADBE, TOY_A = 789019, 796343, 1
REVENUES = "Revenues"
RC = "RevenueFromContractWithCustomerExcludingAssessedTax"
RC_INCL = "RevenueFromContractWithCustomerIncludingAssessedTax"
SALES = "SalesRevenueNet"
CASH_FLOW = "NetCashProvidedByUsedInOperatingActivities"

# SPEC 6: item, kind, clock, tags in rank order.
ITEMS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "revenue": ("F", "Q", (REVENUES, RC, RC_INCL, SALES)),
    "cost_of_revenue": (
        "F",
        "Q",
        ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"),
    ),
    "operating_income": ("F", "Q", ("OperatingIncomeLoss",)),
    "net_income": ("F", "Q", ("NetIncomeLoss", "ProfitLoss")),
    "operating_cash_flow": ("F", "Y", (CASH_FLOW, f"{CASH_FLOW}ContinuingOperations")),
    "capex": (
        "F",
        "Y",
        ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
    ),
    "total_assets": ("S", "I", ("Assets",)),
    "liabilities_and_equity": ("S", "I", ("LiabilitiesAndStockholdersEquity",)),
    "stockholders_equity": (
        "S",
        "I",
        (
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ),
    ),
    "cash": ("S", "I", ("CashAndCashEquivalentsAtCarryingValue",)),
    "receivables": ("S", "I", ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent")),
    "inventory": ("S", "I", ("InventoryNet",)),
}
ITEM_TAGS: dict[str, tuple[str, int]] = {
    tag: (item, rank)
    for item, (_, _, tags) in ITEMS.items()
    for rank, tag in enumerate(tags, start=1)
}

Key = tuple[int, str, dt.date, int]
Answer = tuple[Decimal, str, dt.date, dt.date, dt.date, int]


def D(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


def million(value: int | str | None) -> Decimal | None:
    return None if value is None else Decimal(value) * 1_000_000


def month_end(day: dt.date, months: int = 0) -> dt.date:
    """The end of the month that lies `months` months after the month of `day` (SPEC 10.1)."""
    index = day.year * 12 + day.month - 1 + months + 1
    return dt.date(index // 12, index % 12 + 1, 1) - dt.timedelta(days=1)


def month_ends(first: dt.date, last: dt.date) -> list[dt.date]:
    found, day = [], month_end(first)
    while day <= last:
        found.append(day)
        day = month_end(day, 1)
    return found


@dataclass(frozen=True)
class Num:
    tag: str
    ddate: dt.date
    qtrs: int
    value: Decimal


@dataclass(frozen=True)
class Doc:
    """One invented filing."""

    adsh: str
    cik: int
    form: str
    period: dt.date
    accepted: dt.datetime
    nums: tuple[Num, ...] = ()
    filed: dt.date | None = None
    fye: str | None = "1231"
    nciks: int = 1
    sic: int = 7372

    @property
    def filed_day(self) -> dt.date:
        return self.filed or self.accepted.date()

    def with_nums(self, nums: Iterable[Num]) -> Doc:
        return replace(self, nums=tuple(nums))


def doc(
    adsh: str,
    cik: int,
    form: str,
    period: str,
    accepted: str,
    *nums: tuple[str, str, int, int | str],
    **other: Any,
) -> Doc:
    """`doc("...", 1, "10-Q", "2020-03-31", "2020-05-08 16:05", (REVENUES, "2020-03-31", 1, 5))`."""
    return Doc(
        adsh,
        cik,
        form,
        D(period),
        dt.datetime.fromisoformat(accepted),
        tuple(Num(tag, D(ddate), qtrs, Decimal(value)) for tag, ddate, qtrs, value in nums),
        **other,
    )


def adsh_of(cik: int, number: int, year: int = 20) -> str:
    return f"{cik:010d}-{year:02d}-{number:06d}"


def insert(db: psycopg.Connection, docs: Sequence[Doc], *, name: str = "invented") -> None:
    """Put invented filings into raw.*, as one batch, without the loader and without a refresh."""
    batch = db.execute(
        "insert into raw.batch (source, name, url, sha256, bytes, fetched_at, counts)"
        " values ('fixture', %s, '', repeat('0', 64), 0, now(), '{}') returning batch_id",
        (name,),
    ).fetchone()[0]
    with db.cursor() as cur:
        for item in docs:
            filing_id = cur.execute(
                "insert into raw.filing (adsh, cik, name, sic, countryba, afs, fye, form, period,"
                " filed, accepted, accepted_precision, nciks, batch_id) values (%s, %s, %s, %s,"
                " 'US', '1-LAF', %s, %s, %s, %s, %s, 'm', %s, %s) returning filing_id",
                (
                    item.adsh,
                    item.cik,
                    f"COMPANY {item.cik}",
                    item.sic,
                    item.fye,
                    item.form,
                    item.period,
                    item.filed_day,
                    item.accepted,
                    item.nciks,
                    batch,
                ),
            ).fetchone()[0]
            if item.nums:
                cur.executemany(
                    "insert into raw.num (filing_id, tag, ddate, qtrs, value)"
                    " values (%s, %s, %s, %s, %s)",
                    [(filing_id, n.tag, n.ddate, n.qtrs, n.value) for n in item.nums],
                )


def empty(db: psycopg.Connection) -> None:
    db.execute("truncate raw.num, raw.filing, raw.batch")


def refresh(db: psycopg.Connection) -> None:
    """DM-5: filing_clock first."""
    db.execute("refresh materialized view core.filing_clock")
    db.execute("refresh materialized view core.fact_version")


def store(db: psycopg.Connection, docs: Sequence[Doc]) -> psycopg.Connection:
    """The test database holds exactly these invented filings."""
    empty(db)
    insert(db, docs)
    refresh(db)
    return db


def all_ciks(db: psycopg.Connection) -> list[int]:
    return [
        row[0] for row in db.execute("select distinct cik from raw.filing order by 1").fetchall()
    ]


def known_dates(db: psycopg.Connection) -> list[dt.date]:
    rows = db.execute("select distinct known_date from core.filing_clock order by 1").fetchall()
    return [row[0] for row in rows]


def as_of(
    db: psycopg.Connection, t: dt.date | None, ciks: Sequence[int] | None
) -> dict[Key, Answer]:
    rows = db.execute(
        "select cik, item, ddate, qtrs, value, adsh, known_date, value_since, first_known,"
        " n_versions from core.as_of(%s::date, %s::int[])",
        (t, None if ciks is None else list(ciks)),
    ).fetchall()
    found = {(r[0], r[1], r[2], r[3]): (r[4], r[5], r[6], r[7], r[8], r[9]) for r in rows}
    assert len(found) == len(rows), "AO-2: a key has more than one row"
    return found


QUARTER_FIELDS = (
    "cik",
    "item",
    "fy",
    "fq",
    "ddate",
    "value",
    "method",
    "value_since",
    "mixed_basis",
    "reason",
)
TTM_FIELDS = ("cik", "ddate", "value", "method", "rollforward", "basis_break", "reason")


@dataclass(frozen=True)
class Q:
    cik: int
    item: str
    fy: int | None
    fq: int | None
    ddate: dt.date
    value: Decimal | None
    method: str | None
    value_since: dt.date | None
    mixed_basis: bool
    reason: str | None


@dataclass(frozen=True)
class T12:
    cik: int
    ddate: dt.date
    value: Decimal | None
    method: str | None
    rollforward: Decimal | None
    basis_break: bool | None
    reason: str | None


def quarters(
    db: psycopg.Connection, t: dt.date | None, ciks: Sequence[int] | None
) -> dict[tuple[int, str, dt.date], Q]:
    rows = db.execute(
        f"select {', '.join(QUARTER_FIELDS)} from core.quarters(%s::date, %s::int[])",
        (t, None if ciks is None else list(ciks)),
    ).fetchall()
    found = {(r[0], r[1], r[4]): Q(*r) for r in rows}
    assert len(found) == len(rows), "more than one row per (cik, item, ddate)"
    return found


def quarter_by_label(
    db: psycopg.Connection, t: dt.date, cik: int, fy: int, fq: int, item: str = "revenue"
) -> Q | None:
    rows = [q for q in quarters(db, t, [cik]).values() if (q.item, q.fy, q.fq) == (item, fy, fq)]
    assert len(rows) <= 1
    return rows[0] if rows else None


def ttm(
    db: psycopg.Connection, t: dt.date | None, ciks: Sequence[int] | None, item: str | None
) -> dict[int, T12]:
    rows = db.execute(
        f"select {', '.join(TTM_FIELDS)} from core.ttm(%s::date, %s::int[], %s)",
        (t, None if ciks is None else list(ciks), item),
    ).fetchall()
    found = {r[0]: T12(*r) for r in rows}
    assert len(found) == len(rows), "more than one row per company"
    return found


def closed_days(path: Path | None = None) -> frozenset[dt.date]:
    import csv

    with (path or FIXTURES / "closed_days.csv").open(encoding="utf-8", newline="") as file:
        return frozenset(D(row["day"]) for row in csv.DictReader(file))


def next_open_day(day: dt.date, closed: frozenset[dt.date]) -> dt.date:
    """SPEC 7, for the tests that need a reference value."""
    day += dt.timedelta(days=1)
    while day.isoweekday() > 5 or day in closed:
        day += dt.timedelta(days=1)
    return day


def known_date(accepted: dt.datetime, filed: dt.date, closed: frozenset[dt.date]) -> dt.date:
    """KA-1 to KA-4."""
    day = accepted.date()
    open_day = day.isoweekday() <= 5 and day not in closed
    before = accepted.time() < dt.time(17, 30)
    return max(day if open_day and before else next_open_day(day, closed), filed)


def make_oracle(docs: Sequence[Doc], closed: frozenset[dt.date] | None = None) -> Any:
    """An `Oracle` over the same invented filings (SPEC 12)."""
    from asfiled.core import oracle

    filings = [
        oracle.Filing(
            adsh=d.adsh,
            cik=d.cik,
            form=d.form,
            period=d.period,
            fye=d.fye,
            filed=d.filed_day,
            accepted=d.accepted,
        )
        for d in docs
    ]
    facts = [
        oracle.Fact(adsh=d.adsh, tag=n.tag, ddate=n.ddate, qtrs=n.qtrs, value=n.value)
        for d in docs
        for n in d.nums
    ]
    return oracle.Oracle(filings, facts, ITEM_TAGS, closed if closed is not None else closed_days())


def oracle_quarters(answer: Iterable[Any]) -> dict[tuple[int, str, dt.date], Q]:
    rows = [Q(*(getattr(row, name) for name in QUARTER_FIELDS)) for row in answer]
    found = {(q.cik, q.item, q.ddate): q for q in rows}
    assert len(found) == len(rows)
    return found


def oracle_ttm(answer: Any) -> T12 | None:
    if answer is None:
        return None
    return T12(*(getattr(answer, name) for name in TTM_FIELDS))


def read_fixture_docs(*names: str) -> tuple[list[Any], list[Any]]:
    """Filings and facts of committed fixtures, as `read_fsds` of the oracle reads them."""
    from asfiled.core import oracle

    filings: list[Any] = []
    facts: list[Any] = []
    for name in names:
        more = oracle.read_fsds(FIXTURES / name, ITEM_TAGS)
        filings += more[0]
        facts += more[1]
    return filings, facts


def _header(name: str) -> list[str]:
    with (FIXTURES / "toy_a" / name).open(encoding="utf-8") as file:
        return file.readline().rstrip("\n").split("\t")


SUB_HEADER = _header("sub.txt")
NUM_HEADER = _header("num.txt")


def sub_row(adsh: str, **changes: str) -> dict[str, str]:
    """One kept row of sub.txt; `changes` replace fields."""
    row = dict.fromkeys(SUB_HEADER, "") | {
        "adsh": adsh,
        "cik": str(int(adsh[:10])),
        "name": "INVENTED COMPANY",
        "sic": "7372",
        "countryba": "US",
        "afs": "1-LAF",
        "fye": "1231",
        "form": "10-Q",
        "period": "20200331",
        "filed": "20200508",
        "accepted": "2020-05-08 16:05:00.0",
        "nciks": "1",
    }
    return row | changes


def num_row(adsh: str, **changes: str) -> dict[str, str]:
    """One kept row of num.txt; `changes` replace fields."""
    row = dict.fromkeys(NUM_HEADER, "") | {
        "adsh": adsh,
        "tag": REVENUES,
        "version": "us-gaap/2020",
        "ddate": "20200331",
        "qtrs": "1",
        "uom": "USD",
        "value": "100.0000",
    }
    return row | changes


def write_fsds(
    folder: Path, subs: Sequence[dict[str, str]], nums: Sequence[dict[str, str]]
) -> Path:
    """sub.txt and num.txt in the format of SPEC 4: tabs, one header line, no quoting."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, header, rows in (("sub.txt", SUB_HEADER, subs), ("num.txt", NUM_HEADER, nums)):
        lines = ["\t".join(header), *("\t".join(row[c] for c in header) for row in rows)]
        (folder / name).write_bytes(("\n".join(lines) + "\n").encode())
    return folder


def zip_fsds(folder: Path, target: Path) -> Path:
    import zipfile

    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as archive:
        for name in ("sub.txt", "num.txt"):
            archive.write(folder / name, name)
    return target


class ScratchDatabase:
    """An empty database on the test server; its name ends in _test. Dropped at the end."""

    def __init__(self, test_dsn: str, label: str) -> None:
        self.admin = test_dsn
        base = psycopg.conninfo.conninfo_to_dict(test_dsn)["dbname"].removesuffix("_test")
        self.name = f"{base}_{label}_test"
        self.dsn = psycopg.conninfo.make_conninfo(test_dsn, dbname=self.name)

    def __enter__(self) -> ScratchDatabase:
        with psycopg.connect(self.admin, autocommit=True) as conn:
            conn.execute(f'drop database if exists "{self.name}" with (force)')
            conn.execute(f'create database "{self.name}" template template0')
        return self

    def __exit__(self, *args: object) -> None:
        with psycopg.connect(self.admin, autocommit=True) as conn:
            conn.execute(f'drop database if exists "{self.name}" with (force)')


def revenue_history(
    cik: int,
    values: Sequence[int | str],
    first_end: dt.date,
    *,
    year_end: int = 12,
    tag: str = REVENUES,
    lag: int = 40,
    nciks: int = 1,
    sic: int = 7372,
) -> list[Doc]:
    """One filing per quarter, accepted `lag` days after the quarter end at 16:05, filed that day.

    A 10-Q prints the quarter and the year to date, a 10-K the year alone. Years that start before
    `first_end` print only what the values give.
    """
    docs: list[Doc] = []
    amounts = [Decimal(v) for v in values]
    for i, amount in enumerate(amounts):
        end = month_end(first_end, 3 * i)
        fq = ((end.month - year_end) % 12) // 3 or 4
        nums = [] if fq == 4 else [Num(tag, end, 1, amount)]
        if fq > 1 and i + 1 >= fq:
            nums.append(Num(tag, end, fq, sum(amounts[i + 1 - fq : i + 1], Decimal(0))))
        docs.append(
            Doc(
                adsh_of(cik, i + 1),
                cik,
                "10-K" if fq == 4 else "10-Q",
                end,
                dt.datetime.combine(end + dt.timedelta(days=lag), dt.time(16, 5)),
                tuple(nums),
                fye=f"{year_end:02d}{month_end(dt.date(2019, year_end, 1)).day}",
                nciks=nciks,
                sic=sic,
            )
        )
    return docs
