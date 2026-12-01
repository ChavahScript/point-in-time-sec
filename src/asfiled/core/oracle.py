"""A slow second implementation of SPEC 7 to 11 in plain Python (SPEC 12)."""

from __future__ import annotations

import calendar
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Context, Decimal, Inexact, InvalidOperation
from pathlib import Path

CUT_OFF = time(17, 30)
DAY = timedelta(days=1)
EXACT = Context(prec=200, traps=[Inexact, InvalidOperation])
FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "10-KT/A", "10-QT/A"}
TRANSITION_FORMS = {"10-KT", "10-QT", "10-KT/A", "10-QT/A"}
FLOWS = {
    "revenue",
    "cost_of_revenue",
    "operating_income",
    "net_income",
    "operating_cash_flow",
    "capex",
}
STOCKS = {
    "total_assets",
    "liabilities_and_equity",
    "stockholders_equity",
    "cash",
    "receivables",
    "inventory",
}


@dataclass(frozen=True)
class Filing:
    adsh: str
    cik: int
    form: str
    period: date
    fye: str | None
    filed: date
    accepted: datetime


@dataclass(frozen=True)
class Fact:
    adsh: str
    tag: str
    ddate: date
    qtrs: int
    value: Decimal


@dataclass(frozen=True)
class Quarter:
    cik: int
    item: str
    fy: int | None
    fq: int | None
    ddate: date
    value: Decimal | None
    method: str | None
    value_since: date | None
    mixed_basis: bool
    reason: str | None


@dataclass(frozen=True)
class Ttm:
    cik: int
    ddate: date
    value: Decimal | None
    method: str | None
    rollforward: Decimal | None
    basis_break: bool | None
    reason: str | None


Key = tuple[int, str, date, int]  # cik, item, ddate, qtrs
Answer = tuple[Decimal, str, date, date, date, int]
"""value, adsh, known_date, value_since, first_known, n_versions"""


@dataclass(frozen=True)
class Version:
    known: date
    accepted: datetime
    adsh: str
    value: Decimal


def month_end(day: date, months: int) -> date:
    """The last day of the month that is `months` calendar months after the month of `day`."""
    count = day.year * 12 + day.month - 1 + months
    year, month = count // 12, count % 12 + 1
    return date(year, month, calendar.monthrange(year, month)[1])


def subtract(a: Decimal, b: Decimal) -> Decimal:
    return EXACT.subtract(a, b)


# Raw files (SPEC 4 and 15)


def read_table(path: Path, columns: list[str]) -> Iterator[dict[str, str]]:
    """Rows of a tab-delimited file as dictionaries. No quoting; only `\\n` ends a line.

    A row may be longer than the header (a tab inside a text field after the needed columns, or
    inside `segments`, which is then not blank); a row without all needed columns is an error.
    """
    with path.open(encoding="utf-8", newline="\n") as file:
        header = file.readline().rstrip("\n").split("\t")
        missing = [name for name in columns if name not in header]
        if missing:
            raise ValueError(f"{path.name}: no column {', '.join(missing)}")
        places = {name: header.index(name) for name in columns}
        last = max(places.values())
        for number, line in enumerate(file, start=2):
            cells = line.rstrip("\n").split("\t")
            if len(cells) <= last:
                raise ValueError(f"{path.name}, line {number}: {len(cells)} fields")
            yield {name: cells[place] for name, place in places.items()}


def parse_day(text: str) -> date:
    if len(text) != 8 or not text.isdigit():
        raise ValueError(f"not a yyyymmdd date: {text!r}")
    return date(int(text[:4]), int(text[4:6]), int(text[6:]))


def keep_filing(row: Mapping[str, str]) -> bool:
    if row["form"] not in FORMS:
        return False
    if row["countryba"] != "US":
        return False
    if row["sic"].strip() == "":
        return False
    return not 6000 <= int(row["sic"]) <= 6799


def keep_number(row: Mapping[str, str], kept: Collection[str], tags: Collection[str]) -> bool:
    if row["adsh"] not in kept or row["tag"] not in tags:
        return False
    if not row["version"].startswith("us-gaap/") or row["uom"] != "USD":
        return False
    if row["segments"].strip() or row["coreg"].strip() or not row["value"].strip():
        return False
    return 0 <= int(row["qtrs"]) <= 4


def unique_facts(facts: Iterable[Fact]) -> list[Fact]:
    """OR-6: the same number twice is kept once, two different numbers are an error."""
    seen: dict[tuple[str, str, date, int], Fact] = {}
    for fact in facts:
        key = (fact.adsh, fact.tag, fact.ddate, fact.qtrs)
        first = seen.setdefault(key, fact)
        if first.value != fact.value:
            name = f"{fact.adsh}, {fact.tag}, {fact.ddate}, {fact.qtrs}"
            raise ValueError(f"two values for ({name}): {first.value} and {fact.value}")
    return list(seen.values())


def read_fsds(
    folder: Path, item_tags: Mapping[str, tuple[str, int]]
) -> tuple[list[Filing], list[Fact]]:
    """The kept filings and numbers of `sub.txt` and `num.txt` (LD-1 to LD-3, OR-1)."""
    columns = ["adsh", "cik", "sic", "countryba", "fye", "form", "period", "filed", "accepted"]
    filings: list[Filing] = []
    for row in read_table(folder / "sub.txt", columns):
        if not keep_filing(row):
            continue
        filings.append(
            Filing(
                adsh=row["adsh"],
                cik=int(row["cik"]),
                form=row["form"],
                period=parse_day(row["period"]),
                fye=row["fye"].strip() or None,
                filed=parse_day(row["filed"]),
                accepted=datetime.fromisoformat(row["accepted"].removesuffix(".0")),
            )
        )
    kept = {filing.adsh for filing in filings}
    columns = ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value"]
    facts = [
        Fact(
            adsh=row["adsh"],
            tag=row["tag"],
            ddate=parse_day(row["ddate"]),
            qtrs=int(row["qtrs"]),
            value=Decimal(row["value"]),
        )
        for row in read_table(folder / "num.txt", columns)
        if keep_number(row, kept, item_tags)
    ]
    return filings, unique_facts(facts)


class Oracle:
    """Answers the questions of SPEC 8, 10 and 11 from lists of filings and facts."""

    def __init__(
        self,
        filings: Iterable[Filing],
        facts: Iterable[Fact],
        item_tags: Mapping[str, tuple[str, int]],
        closed_days: Iterable[date],
    ) -> None:
        self._closed = frozenset(closed_days)
        self._filings: dict[str, Filing] = {}
        for filing in filings:
            if self._filings.setdefault(filing.adsh, filing) != filing:
                raise ValueError(f"two different filings with accession number {filing.adsh}")
            if filing.fye is not None:
                self._year_end(filing.fye)
        self._known = {adsh: self._known_date(filing) for adsh, filing in self._filings.items()}
        for item, _ in item_tags.values():
            if item not in FLOWS | STOCKS:
                raise ValueError(f"item {item!r} is not in SPEC section 6")
        self._versions = self._collect(facts, item_tags)
        self._keys: dict[int, list[Key]] = {}
        for key in self._versions:
            self._keys.setdefault(key[0], []).append(key)

    def _collect(
        self, facts: Iterable[Fact], item_tags: Mapping[str, tuple[str, int]]
    ) -> dict[Key, list[Version]]:
        """The versions of every key, oldest first. Inside a filing the best tag wins (IT-1)."""
        best: dict[tuple[str, str, date, int], tuple[int, Fact]] = {}
        for fact in unique_facts(facts):
            if fact.adsh not in self._filings:
                raise KeyError(fact.adsh)
            if fact.tag not in item_tags:
                continue
            item, rank = item_tags[fact.tag]
            place = (fact.adsh, item, fact.ddate, fact.qtrs)
            if place not in best or rank < best[place][0]:
                best[place] = (rank, fact)
        versions: dict[Key, list[Version]] = {}
        for (adsh, item, ddate, qtrs), (_, fact) in best.items():
            filing = self._filings[adsh]
            version = Version(self._known[adsh], filing.accepted, adsh, fact.value)
            versions.setdefault((filing.cik, item, ddate, qtrs), []).append(version)
        for rows in versions.values():
            rows.sort(key=lambda row: (row.known, row.accepted, row.adsh))
        return versions

    # Known-at rule (SPEC 7)

    def _is_open(self, day: date) -> bool:
        return day.weekday() < 5 and day not in self._closed

    def _known_date(self, filing: Filing) -> date:
        day = filing.accepted.date()
        if filing.accepted.time() >= CUT_OFF or not self._is_open(day):
            day += DAY
            while not self._is_open(day):
                day += DAY
        return max(day, filing.filed)

    def known_date(self, adsh: str) -> date:
        return self._known[adsh]

    # Versions and as_of (SPEC 8)

    def _answer(self, key: Key, t: date) -> Answer | None:
        known = [row for row in self._versions.get(key, []) if row.known <= t]
        if not known:
            return None
        last = known[-1]
        since = last.known
        for row in reversed(known):
            if row.value != last.value:
                break
            since = row.known
        return (last.value, last.adsh, last.known, since, known[0].known, len(known))

    def as_of(self, t: date | None, ciks: Collection[int] | None) -> dict[Key, Answer]:
        if t is None or ciks is None:
            return {}
        answers: dict[Key, Answer] = {}
        for cik in sorted(set(ciks)):
            for key in self._keys.get(cik, []):
                answer = self._answer(key, t)
                if answer is not None:
                    answers[key] = answer
        return answers

    # Fiscal calendar (SPEC 9)

    @staticmethod
    def _year_end(fye: str) -> int:
        """The month of `fye`, which is mmdd."""
        if len(fye) != 4 or not fye.isdigit() or not 1 <= int(fye[:2]) <= 12:
            raise ValueError(f"fye is not mmdd: {fye!r}")
        return int(fye[:2])

    def _calendar(self, cik: int, t: date) -> tuple[int | None, str | None]:
        """The fiscal year end month at t, or the code that refuses the whole calendar."""
        known = [f for f in self._filings.values() if f.cik == cik and self._known[f.adsh] <= t]
        known.sort(key=lambda f: (self._known[f.adsh], f.accepted, f.adsh))
        with_fye = [f.fye for f in known if f.fye is not None]
        if not with_fye:
            return None, "no_fye"
        start = month_end(max(f.period for f in known), -24)
        recent = [f for f in known if f.period > start]
        months = {self._year_end(f.fye) for f in recent if f.fye is not None}
        if len(months) > 1 or any(f.form in TRANSITION_FORMS for f in recent):
            return None, "fye_changed"
        return self._year_end(with_fye[-1]), None

    # Discrete quarters (SPEC 10)

    def quarters(self, t: date | None, ciks: Collection[int] | None) -> list[Quarter]:
        if t is None or ciks is None:
            return []
        rows: list[Quarter] = []
        for cik in sorted(set(ciks)):
            year_end, code = self._calendar(cik, t)
            lengths: dict[tuple[str, date], set[int]] = {}
            for _, item, ddate, qtrs in self.as_of(t, [cik]):
                lengths.setdefault((item, ddate), set()).add(qtrs)
            for item, ddate in sorted(lengths):
                row = self._quarter(t, cik, item, ddate, lengths[(item, ddate)], year_end, code)
                if row is not None:
                    rows.append(row)
        return rows

    def _quarter(
        self,
        t: date,
        cik: int,
        item: str,
        ddate: date,
        lengths: set[int],
        year_end: int | None,
        code: str | None,
    ) -> Quarter | None:
        """One row, or None if no number of these lengths is usable (10.1)."""
        months = None if year_end is None else (ddate.month - year_end) % 12
        if months is None or months % 3 != 0:
            reason = code or "off_calendar"
            return Quarter(cik, item, None, None, ddate, None, None, None, False, reason)
        fq = months // 3 or 4
        fy = ddate.year if ddate.month <= year_end else ddate.year + 1
        if item in STOCKS:
            first, longer = 0, None
        elif fq == 1:
            first, longer = 1, None
        elif fq == 4:
            first, longer = None, 4
        else:
            first, longer = 1, fq
        if first in lengths:
            value, _, _, since, _, _ = self._answer((cik, item, ddate, first), t)
            return Quarter(cik, item, fy, fq, ddate, value, "reported", since, False, None)
        if longer in lengths:
            return self._difference(t, (cik, item, ddate, longer), fy, fq)
        return None

    def _difference(self, t: date, longer: Key, fy: int, fq: int) -> Quarter:
        """A subtraction: QT-1 and QT-3 to QT-9."""
        cik, item, ddate, qtrs = longer
        shorter = (cik, item, month_end(ddate, -3), qtrs - 1)
        method = "fy_minus_ytd3" if qtrs == 4 else "ytd_diff"
        whole, _, _, since, first_known, _ = self._answer(longer, t)
        part = self._answer(shorter, since)
        value, mixed, reason = None, False, None
        if part is None:
            reason = "missing_ytd"
        elif self._one_sided(longer, shorter, since) or (
            qtrs == 4 and since == first_known and self._previous_one_sided(longer, since)
        ):
            reason = "basis_unknown"
        else:
            value = subtract(whole, part[0])
            mixed = self._answer(shorter, t)[0] != part[0]
        return Quarter(cik, item, fy, fq, ddate, value, method, since, mixed, reason)

    def _one_sided(self, longer: Key, shorter: Key, a: date) -> bool:
        """QT-8: the longer number was restated on day a and the shorter number was not."""
        now, before = self._answer(longer, a), self._answer(longer, a - DAY)
        if now is None or before is None or now[0] == before[0]:
            return False
        part_now = self._answer(shorter, a)
        part_then = self._answer(shorter, before[3])
        if part_now is None:
            return False  # nothing to subtract: missing_ytd in QT-8, not applicable in QT-9
        return part_then is not None and part_now[0] == part_then[0]

    def _previous_one_sided(self, year: Key, a: date) -> bool:
        """QT-9: the test of QT-8 for the fiscal year before, on day a."""
        cik, item, ddate, _ = year
        last = month_end(ddate, -12)
        return self._one_sided((cik, item, last, 4), (cik, item, month_end(last, -3), 3), a)

    # Trailing twelve months (SPEC 11)

    def ttm(self, t: date | None, cik: int | None, item: str | None) -> Ttm | None:
        if t is None or cik is None or item not in FLOWS:
            return None
        rows = {
            row.ddate: row
            for row in self.quarters(t, [cik])
            if row.item == item and row.fq is not None
        }
        if not rows:
            return None
        ddate = max(rows)
        fq = rows[ddate].fq
        if fq == 4:
            value = self._answer((cik, item, ddate, 4), t)[0]
            return Ttm(cik, ddate, value, "fy", None, False, None)
        total = Decimal(0)
        for back in (0, -3, -6, -9):
            row = rows.get(month_end(ddate, back))
            if row is None or row.value is None:
                return Ttm(cik, ddate, None, None, None, None, "missing_quarter")
            total = EXACT.add(total, row.value)
        year = self._answer((cik, item, month_end(ddate, -3 * fq), 4), t)
        this = self._answer((cik, item, ddate, fq), t)
        prior = self._answer((cik, item, month_end(ddate, -12), fq), t)
        forward = None
        if year is not None and this is not None and prior is not None:
            forward = subtract(EXACT.add(year[0], this[0]), prior[0])
        broken = forward is not None and forward != total
        return Ttm(cik, ddate, total, "sum4", forward, broken, None)
