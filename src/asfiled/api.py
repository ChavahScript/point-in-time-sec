"""Newest quarter from the submissions and companyfacts APIs (SPEC 16).

`api fetch` stores two compressed responses per company in data/api/THROUGH/. `api load` turns them
into rows of raw. A filing that cannot be taken without a guess goes on reports/api_manual.csv and is
decided there in the column `decision`: `accept` (a true restatement), `tag:NAME` (the revenue tag
to use) or `skip`, each with a note that names what the filing prints. The next `api load` follows
the decision.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import psycopg

from asfiled import db
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.fsds import utc_text
from asfiled.http import Client
from asfiled.load import FORMS, Filing, NumKey, exact_value, insert_filings, insert_numbers
from asfiled.report_basic import read_csv, write_csv

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
MANIFEST = ROOT / "manifest" / "api.csv"
MANUAL = ROOT / "reports" / "api_manual.csv"
FIRST_FILED = dt.date(2026, 10, 1)
"""Earlier filings are in the quarterly files (EL-2)."""
NEW_YORK = ZoneInfo("America/New_York")
QUARTER_DAYS = Decimal("91.3125")
MANUAL_COLUMNS = (
    "cik",
    "name",
    "adsh",
    "form",
    "accepted",
    "reason",
    "detail",
    "decision",
    "note",
)
FactKey = tuple[str, dt.date, int]
"""(tag, ddate, qtrs)."""


@dataclass(frozen=True)
class Submission:
    """One row of the submissions feed."""

    adsh: str
    form: str
    filed: dt.date
    accepted: dt.datetime
    report_date: dt.date | None
    items: str


@dataclass
class FilingFacts:
    """The usable numbers of one filing. `conflicts` holds keys with two different values."""

    numbers: dict[FactKey, Decimal] = field(default_factory=dict)
    conflicts: set[FactKey] = field(default_factory=set)
    ties: int = 0


@dataclass(frozen=True)
class Manual:
    """One line of the manual list."""

    cik: int
    name: str
    adsh: str
    form: str
    accepted: dt.datetime
    reason: str
    detail: str


@dataclass(frozen=True)
class History:
    """What the store knows about a company before the new filings."""

    latest: Filing
    revenue_tags: frozenset[str]
    revenue: Mapping[tuple[dt.date, int], Decimal]


@dataclass
class Plan:
    """What is to be loaded for one company."""

    filings: list[Filing] = field(default_factory=list)
    numbers: dict[NumKey, Decimal] = field(default_factory=dict)
    manual: list[Manual] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    ties: int = 0
    conflicts: int = 0


def round_ddate(end: dt.date) -> tuple[dt.date, bool]:
    """AP-3: the nearest month end, and whether two were equally near (then the earlier one)."""
    this = end.replace(day=calendar.monthrange(end.year, end.month)[1])
    before = end.replace(day=1) - dt.timedelta(days=1)
    back, forward = end - before, this - end
    return (this if forward < back else before), forward == back


def round_qtrs(start: dt.date | None, end: dt.date) -> int:
    """AP-4: length in quarters, 0 for a point in time."""
    if start is None:
        return 0
    days = Decimal((end - start).days + 1)
    return int((days / QUARTER_DAYS).to_integral_value())


def new_york(utc: str) -> dt.datetime:
    """AP-2: an acceptanceDateTime of the feed as New York wall clock, to the second."""
    moment = dt.datetime.fromisoformat(utc)
    if moment.tzinfo is None:
        raise AsFiledError(f"acceptanceDateTime without a zone: {utc}")
    return moment.astimezone(NEW_YORK).replace(tzinfo=None, microsecond=0)


def months_before(day: dt.date, months: int) -> dt.date:
    """The month end that many months before a month end."""
    index = day.year * 12 + day.month - 1 - months
    year, month = index // 12, index % 12 + 1
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def submissions(block: Mapping[str, Any]) -> list[Submission]:
    """Rows of `filings.recent`, or of one of the extra files."""
    rows = []
    for i, adsh in enumerate(block["accessionNumber"]):
        report = block["reportDate"][i]
        rows.append(
            Submission(
                adsh=adsh,
                form=block["form"][i],
                filed=dt.date.fromisoformat(block["filingDate"][i]),
                accepted=new_york(block["acceptanceDateTime"][i]),
                report_date=dt.date.fromisoformat(report) if report else None,
                items=block["items"][i] or "",
            )
        )
    return rows


def facts_by_filing(
    companyfacts: Mapping[str, Any], tags: Iterable[str], wanted: Iterable[str]
) -> dict[str, FilingFacts]:
    """AP-3 to AP-6: us-gaap, USD, the listed tags, qtrs 0 to 4, by accession number.

    `fy`, `fp`, `frame` and the form of the fact are not read.
    """
    result: dict[str, FilingFacts] = {adsh: FilingFacts() for adsh in wanted}
    concepts = companyfacts.get("facts", {}).get("us-gaap", {})
    for tag in sorted(tags):
        for fact in concepts.get(tag, {}).get("units", {}).get("USD", []):
            target = result.get(fact["accn"])
            if target is None or fact["val"] is None:
                continue
            end = dt.date.fromisoformat(fact["end"])
            start = dt.date.fromisoformat(fact["start"]) if fact.get("start") else None
            qtrs = round_qtrs(start, end)
            if qtrs > 4 or (start is not None and qtrs == 0):
                continue
            ddate, tie = round_ddate(end)
            target.ties += tie
            key = (tag, ddate, qtrs)
            value = exact_value(str(fact["val"]), f"{fact['accn']} {tag}")
            if target.numbers.setdefault(key, value) != value:
                target.conflicts.add(key)
    return result


def check_filing(
    sub: Submission,
    facts: FilingFacts,
    history: History,
    revenue_ranked: list[str],
    decision: str,
) -> tuple[str, str] | None:
    """AP-7 and AP-8: (reason, detail) if the filing belongs on the manual list.

    As a side effect, revenue tags other than the chosen one and conflicting numbers of other items
    are removed from `facts`.
    """
    if sub.report_date is None:
        return "no_report_date", ""
    period, _ = round_ddate(sub.report_date)
    if not facts.numbers:
        return "no_facts", "companyfacts holds no listed number of this filing"
    chosen = _revenue_tag(history, decision)
    if chosen is None:
        return "revenue_tag_unclear", " ".join(sorted(history.revenue_tags)) or "none before"
    present = [tag for tag in revenue_ranked if any(key[0] == tag for key in facts.numbers)]
    for key in [k for k in facts.numbers if k[0] in revenue_ranked and k[0] != chosen]:
        del facts.numbers[key]
        facts.conflicts.discard(key)
    length = 4 if sub.form.startswith("10-K") else 1
    if not any(key[0] == chosen and key[1] == period for key in facts.numbers):
        return "revenue_tag_missing", f"expected {chosen}, found {' '.join(present) or 'none'}"
    if any(key[0] == chosen for key in facts.conflicts):
        return "conflicting_facts", chosen
    for key in facts.conflicts:
        del facts.numbers[key]
    if decision:
        return None
    return _comparative(facts, history, chosen, period, length)


def _revenue_tag(history: History, decision: str) -> str | None:
    if decision.startswith("tag:"):
        return decision.removeprefix("tag:")
    return next(iter(history.revenue_tags)) if len(history.revenue_tags) == 1 else None


def _comparative(
    facts: FilingFacts, history: History, chosen: str, period: dt.date, length: int
) -> tuple[str, str] | None:
    """AP-8: numbers of one year before must equal the stored ones, same length.

    The quarter of a 10-Q and the year of a 10-K must be there on both sides. Year-to-date numbers
    are compared when both sides have them.
    """
    year_ago = months_before(period, 12)
    for qtrs in (length, *(q for q in (1, 2, 3, 4) if q != length)):
        new = facts.numbers.get((chosen, year_ago, qtrs))
        stored = history.revenue.get((year_ago, qtrs))
        if new is None or stored is None:
            if qtrs == length:
                side = "filing" if new is None else "store"
                return "comparative_missing", f"{year_ago} qtrs {qtrs} is not in the {side}"
        elif new != stored:
            return "comparative_differs", f"{year_ago} qtrs {qtrs}: filing {new}, stored {stored}"
    return None


def plan_company(
    cik: int,
    feed: Mapping[str, Any],
    companyfacts: Mapping[str, Any],
    history: History | None,
    loaded: frozenset[str],
    ranked: Mapping[str, list[str]],
    decisions: Mapping[str, str],
    through: dt.date,
) -> Plan:
    """Decide for every new filing of one company. `ranked` holds the tags by item."""
    plan = Plan()
    name = str(feed["name"])
    new = []
    for sub in submissions(feed["filings"]["recent"]):
        if sub.form not in FORMS or sub.filed < FIRST_FILED or sub.accepted.date() > through:
            continue
        if sub.adsh in loaded:
            plan.skipped["already_loaded"] += 1
            continue
        new.append(sub)
    tags = [tag for tags in ranked.values() for tag in tags]
    facts = facts_by_filing(companyfacts, tags, [sub.adsh for sub in new])
    for sub in sorted(new, key=lambda s: (s.accepted, s.adsh)):
        mine = facts[sub.adsh]
        decision = decisions.get(sub.adsh, "")
        if decision == "skip":
            plan.skipped["decided_skip"] += 1
            continue
        if not mine.numbers and sub.form.endswith("/A"):
            plan.skipped["amendment_without_numbers"] += 1
            continue
        problem = (
            ("no_history", "no filing of this company is stored")
            if history is None
            else check_filing(sub, mine, history, ranked["revenue"], decision)
        )
        if problem is not None:
            plan.manual.append(Manual(cik, name, sub.adsh, sub.form, sub.accepted, *problem))
            continue
        plan.filings.append(_as_filing(cik, name, sub, history.latest))
        plan.ties += mine.ties
        plan.conflicts += len(mine.conflicts)
        for (tag, ddate, qtrs), value in mine.numbers.items():
            plan.numbers[sub.adsh, tag, ddate, qtrs] = value
    return plan


def _as_filing(cik: int, name: str, sub: Submission, latest: Filing) -> Filing:
    """AP-9: the feed gives form, dates and period; the rest is copied from the latest filing."""
    return Filing(
        adsh=sub.adsh,
        cik=cik,
        name=name,
        sic=latest.sic,
        countryba=latest.countryba,
        afs=latest.afs,
        fye=latest.fye,
        form=sub.form,
        period=round_ddate(sub.report_date)[0],
        filed=sub.filed,
        accepted=sub.accepted,
        nciks=latest.nciks,
    )


def tags_by_item(conn: psycopg.Connection) -> dict[str, list[str]]:
    """Tags of each item, best rank first."""
    result: dict[str, list[str]] = {}
    for item, tag in conn.execute("select item, tag from ref.item_tag order by item, rank"):
        result.setdefault(item, []).append(tag)
    return result


def read_history(conn: psycopg.Connection, cik: int, revenue_ranked: list[str]) -> History | None:
    """The latest filing, the revenue tags of the last three FSDS filings with revenue, and the
    latest stored revenue numbers."""
    row = conn.execute(
        "select adsh, cik, name, sic, countryba, afs, fye, form, period, filed, accepted, nciks"
        " from raw.filing where cik = %s order by accepted desc, adsh desc limit 1",
        (cik,),
    ).fetchone()
    if row is None:
        return None
    tagged = conn.execute(
        "select f.filing_id, array_agg(distinct n.tag)"
        " from raw.filing f join raw.batch b using (batch_id) join raw.num n using (filing_id)"
        " where f.cik = %s and b.source <> 'companyfacts' and n.tag = any(%s)"
        "   and n.ddate = f.period"
        " group by f.filing_id, f.accepted, f.adsh order by f.accepted desc, f.adsh desc limit 3",
        (cik, revenue_ranked),
    ).fetchall()
    winners = frozenset(min(tags, key=revenue_ranked.index) for _, tags in tagged)
    stored = conn.execute(
        "select distinct on (ddate, qtrs) ddate, qtrs, value from core.fact_version"
        " where cik = %s and item = 'revenue'"
        " order by ddate, qtrs, known_date desc, accepted desc, adsh desc",
        (cik,),
    ).fetchall()
    return History(Filing(*row), winners, {(ddate, qtrs): value for ddate, qtrs, value in stored})


def store(
    conn: psycopg.Connection,
    cik: int,
    plan: Plan,
    body: bytes,
    fetched_at: dt.datetime,
    through: dt.date,
) -> None:
    """Write the rows of one company. The caller owns the transaction."""
    if not plan.filings:
        return
    sha256 = hashlib.sha256(body).hexdigest()
    name = f"CIK{cik:010d} {through}"
    earlier = conn.execute(
        "select count(*) from raw.batch where source = 'companyfacts' and sha256 = %s"
        " and (name = %s or name like %s)",
        (sha256, name, name + " #%"),
    ).fetchone()[0]
    counts = {
        "sub_kept": len(plan.filings),
        "num_kept": len(plan.numbers),
        "manual": len(plan.manual),
        "ties": plan.ties,
        "conflicts_dropped": plan.conflicts,
    }
    batch_id = conn.execute(
        "insert into raw.batch (source, name, url, sha256, bytes, fetched_at, counts)"
        " values ('companyfacts', %s, %s, %s, %s, %s, %s) returning batch_id",
        (
            name if not earlier else f"{name} #{earlier + 1}",
            FACTS_URL.format(cik=cik),
            sha256,
            len(body),
            fetched_at,
            json.dumps(counts),
        ),
    ).fetchone()[0]
    ids = insert_filings(conn, batch_id, plan.filings, "s")
    insert_numbers(conn, ids, plan.numbers)


def cohort_ciks(cohort: dt.date) -> list[int]:
    """AP-11: the companies of one cohort file."""
    rows = read_csv(ROOT / "reports" / f"cohort_{cohort}.csv")
    if not rows:
        raise UsageError(f"reports/cohort_{cohort}.csv is missing; run: asfiled cohort build")
    return sorted(int(row["cik"]) for row in rows)


def response_path(config: Config, through: dt.date, cik: int, kind: str) -> Path:
    """Where a response is stored; kind is `submissions` or `companyfacts`."""
    return config.api_dir / through.isoformat() / f"CIK{cik:010d}.{kind}.json.gz"


def read_response(path: Path) -> bytes:
    """The stored body."""
    if not path.exists():
        raise UsageError(f"{path.name} is missing in {path.parent.name}/; run: asfiled api fetch")
    return gzip.decompress(path.read_bytes())


def save_response(path: Path, body: bytes) -> None:
    """Compressed, with the same bytes for the same body."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(gzip.compress(body, mtime=0))
    part.replace(path)


def _manifest_rows() -> dict[tuple[int, str, str], dict[str, str]]:
    rows = read_csv(MANIFEST)
    return {(int(row["cik"]), row["kind"], row["fetched_at_utc"]): row for row in rows}


def _write_manifest(rows: Mapping[tuple[int, str, str], Mapping[str, str]]) -> None:
    header = ("cik", "kind", "sha256", "bytes", "fetched_at_utc")
    write_csv(MANIFEST, header, [[rows[key][name] for name in header] for key in sorted(rows)])


def run_fetch(args: argparse.Namespace, config: Config) -> int:
    """`api fetch`: two requests per company. A stored response is not requested again."""
    ciks = cohort_ciks(args.cohort)
    rows = _manifest_rows()
    done = 0
    try:
        with Client.from_config(config) as client:
            for cik in ciks:
                for kind, url in (("submissions", SUBMISSIONS_URL), ("companyfacts", FACTS_URL)):
                    path = response_path(config, args.through, cik, kind)
                    if path.exists():
                        continue
                    body = client.get(url.format(cik=cik))
                    json.loads(body)
                    save_response(path, body)
                    now = utc_text(dt.datetime.now(dt.UTC))
                    rows[cik, kind, now] = {
                        "cik": str(cik),
                        "kind": kind,
                        "sha256": hashlib.sha256(body).hexdigest(),
                        "bytes": str(len(body)),
                        "fetched_at_utc": now,
                    }
                    done += 1
    finally:
        _write_manifest(rows)
    print(f"{len(ciks)} companies, {done} responses fetched")
    return 0


def read_decisions(path: Path | None = None) -> dict[str, dict[str, str]]:
    """The manual list by accession number."""
    rows = {row["adsh"]: row for row in read_csv(path or MANUAL)}
    for row in rows.values():
        if not row["decision"]:
            continue
        kind = row["decision"].split(":")[0]
        if kind not in ("accept", "skip", "tag") or not row["note"]:
            raise UsageError(
                f"{MANUAL.name}: {row['adsh']} needs a decision of accept, skip or tag:NAME, and a "
                "note that names the filing (AP-8)"
            )
    return rows


def write_manual(
    found: Iterable[Manual], old: Mapping[str, Mapping[str, str]], path: Path | None = None
) -> int:
    """Merge new entries into the manual list. Returns the number of undecided ones."""
    rows = {adsh: dict(row) for adsh, row in old.items()}
    open_now = {entry.adsh for entry in found}
    rows = {adsh: row for adsh, row in rows.items() if row["decision"] or adsh in open_now}
    for entry in found:
        row = rows.setdefault(entry.adsh, {"decision": "", "note": ""})
        row |= {
            "cik": str(entry.cik),
            "name": entry.name,
            "adsh": entry.adsh,
            "form": entry.form,
            "accepted": entry.accepted.isoformat(),
            "reason": entry.reason,
            "detail": entry.detail,
        }
    ordered = sorted(rows.values(), key=lambda row: (int(row["cik"]), row["adsh"]))
    write_csv(path or MANUAL, MANUAL_COLUMNS, [[r[c] for c in MANUAL_COLUMNS] for r in ordered])
    return len(open_now)


def run_load(args: argparse.Namespace, config: Config) -> int:
    """`api load`: one transaction for all companies."""
    decisions = read_decisions()
    chosen = {adsh: row["decision"] for adsh, row in decisions.items()}
    fetched = {
        (int(row["cik"]), row["sha256"]): row["fetched_at_utc"] for row in read_csv(MANIFEST)
    }
    manual: list[Manual] = []
    total: Counter[str] = Counter()
    with db.connect(config.dsn) as conn, conn.transaction():
        db.lock_writer(conn)
        ranked = tags_by_item(conn)
        known = conn.execute("select adsh from raw.filing").fetchall()
        loaded = frozenset(adsh for (adsh,) in known)
        for cik in cohort_ciks(args.cohort):
            feed = read_response(response_path(config, args.through, cik, "submissions"))
            body = read_response(response_path(config, args.through, cik, "companyfacts"))
            plan = plan_company(
                cik,
                json.loads(feed),
                json.loads(body, parse_float=Decimal),
                read_history(conn, cik, ranked["revenue"]),
                loaded,
                ranked,
                chosen,
                args.through,
            )
            when = fetched.get((cik, hashlib.sha256(body).hexdigest()))
            moment = dt.datetime.fromisoformat(when) if when else dt.datetime.now(dt.UTC)
            store(conn, cik, plan, body, moment, args.through)
            manual += plan.manual
            total += plan.skipped
            total += Counter(
                filings=len(plan.filings),
                numbers=len(plan.numbers),
                ties=plan.ties,
                conflicts_dropped=plan.conflicts,
            )
        db.refresh_views(conn)
    undecided = write_manual(manual, decisions)
    for name, count in sorted(total.items()):
        print(f"{name}: {count:,}")
    print(f"on the manual list, undecided: {undecided}")
    return 0
