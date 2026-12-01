"""Committed fixture, rows for the oracle, golden sample and golden documents (A12)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import re
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import psycopg

from asfiled import db
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.fsds import utc_text
from asfiled.http import Client
from asfiled.load import ZipSource
from asfiled.report_basic import format_cell, read_csv, write_csv

FIXTURES = ROOT / "tests" / "fixtures"
FIXTURE_ZIP_SHA256 = "09d38a3fdea044be2728488ecb000fef8b5220fda805c601d2337afd1da333a8"
BLANKED = frozenset(
    [
        "cityba",
        "zipba",
        "bas1",
        "bas2",
        "baph",
        "cityma",
        "zipma",
        "mas1",
        "mas2",
        "ein",
        "footnote",
    ],
)
"""Columns emptied in the committed fixture: addresses, phone, EIN, footnotes (DATA 8)."""
SUB_HEADER = [
    "adsh",
    "cik",
    "name",
    "sic",
    "countryba",
    "afs",
    "fye",
    "form",
    "period",
    "filed",
    "accepted",
    "nciks",
]
NUM_HEADER = [
    "adsh",
    "tag",
    "version",
    "ddate",
    "qtrs",
    "uom",
    "segments",
    "coreg",
    "value",
    "footnote",
]
COHORT = ROOT / "reports" / "cohort_2026-09-30.csv"
GOLDEN_AS_OF = dt.date(2026, 9, 30)
GOLDEN_CSV = ROOT / "tests" / "golden" / "golden_20.csv"
GOLDEN_MANIFEST = ROOT / "manifest" / "golden.csv"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data"
DOCUMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*\.(?:htm|html|txt)", re.IGNORECASE)


def blank_columns(content: bytes) -> bytes:
    """The same rows, columns and order, with the columns of BLANKED emptied."""
    lines = content.decode("utf-8").split("\n")
    header = lines[0].split("\t")
    empty = [i for i, name in enumerate(header) if name in BLANKED]
    result = [lines[0]]
    for line in lines[1:]:
        cells = line.split("\t")
        if len(cells) == len(header):
            for i in empty:
                cells[i] = ""
        elif line:
            raise AsFiledError(f"a row has {len(cells)} fields, the header has {len(header)}")
        result.append("\t".join(cells))
    return "\n".join(result).encode("utf-8")


def build(zip_path: Path, target: Path) -> str:
    """Write sub.txt and num.txt. Returns the hash of the zip."""
    source = ZipSource(zip_path)
    if source.sha256 != FIXTURE_ZIP_SHA256:
        raise AsFiledError(
            f"{zip_path.name} has the hash {source.sha256}, expected {FIXTURE_ZIP_SHA256}. SEC may "
            "have reposted it: recheck the counts of SPEC 15 first."
        )
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for name in ("sub.txt", "num.txt"):
            (target / name).write_bytes(blank_columns(archive.read(name)))
    return source.sha256


def run_build(args: argparse.Namespace, config: Config) -> int:
    """`fixture build --zip data/raw/2009q2.zip`."""
    target = FIXTURES / f"fsds_{args.zip.stem}"
    print(f"zip sha256 {build(args.zip, target)}")
    for name in ("sub.txt", "num.txt"):
        content = (target / name).read_bytes()
        print(f"{name}: {len(content):,} bytes, sha256 {hashlib.sha256(content).hexdigest()}")
    return 0


def _tsv(header: list[str], rows: Iterable[dict[str, object]]) -> str:
    buffer = io.StringIO()
    buffer.write("\t".join(header) + "\n")
    for row in rows:
        cells = [format_cell(row.get(name)) for name in header]
        if any("\t" in cell or "\n" in cell for cell in cells):
            raise AsFiledError(f"a cell holds a tab or a line end: {cells}")
        buffer.write("\t".join(cells) + "\n")
    return buffer.getvalue()


def export_oracle(conn: psycopg.Connection, ciks: list[int], out: Path) -> tuple[int, int]:
    """Write the raw rows of some companies in the format of the quarterly files.

    `version` is not stored; every stored number came from a us-gaap taxonomy, so the column holds
    `us-gaap/stored`.
    """
    filings = conn.execute(
        "select adsh, cik, name, sic, countryba, afs, fye, form, period, filed, accepted, nciks"
        " from raw.filing where cik = any(%s) order by adsh",
        (ciks,),
    ).fetchall()
    numbers = conn.execute(
        "select f.adsh, n.tag, n.ddate, n.qtrs, n.value from raw.num n"
        " join raw.filing f using (filing_id) where f.cik = any(%s)"
        " order by f.adsh, n.tag, n.ddate, n.qtrs",
        (ciks,),
    ).fetchall()
    subs: list[dict[str, object]] = []
    for cells in filings:
        row = dict(zip(SUB_HEADER, cells, strict=True))
        row |= {"period": f"{row['period']:%Y%m%d}", "filed": f"{row['filed']:%Y%m%d}"}
        row["accepted"] = f"{row['accepted']:%Y-%m-%d %H:%M:%S}.0"
        subs.append(row)
    nums = [
        {
            "adsh": adsh,
            "tag": tag,
            "version": "us-gaap/stored",
            "ddate": f"{ddate:%Y%m%d}",
            "qtrs": qtrs,
            "uom": "USD",
            "value": value,
        }
        for adsh, tag, ddate, qtrs, value in numbers
    ]
    out.mkdir(parents=True, exist_ok=True)
    (out / "sub.txt").write_text(_tsv(SUB_HEADER, subs), encoding="utf-8", newline="")
    (out / "num.txt").write_text(_tsv(NUM_HEADER, nums), encoding="utf-8", newline="")
    return len(filings), len(numbers)


def run_export_oracle(args: argparse.Namespace, config: Config) -> int:
    """`export oracle --ciks 1,2 --out data/oracle`."""
    try:
        ciks = sorted({int(text) for text in args.ciks.split(",")})
    except ValueError as error:
        raise UsageError("--ciks wants company numbers separated by commas") from error
    with db.connect(config.dsn) as conn:
        filings, numbers = export_oracle(conn, ciks, args.out)
    print(f"{filings} filings and {numbers} numbers of {len(ciks)} companies")
    return 0


@dataclass(frozen=True)
class GoldenCase:
    """One drawn company-quarter. It holds no value."""

    case_id: str
    cik: int
    company: str
    fy: int
    fq: int
    quarter_end: dt.date
    links: tuple[str, ...]


def golden_digest(cik: int) -> str:
    """Order of the companies and the number h of TESTING 7."""
    return hashlib.sha256(f"as-filed-golden-v1:{cik}".encode("ascii")).hexdigest()


def golden_position(digest: str, n: int) -> int:
    """h mod n, where h is the integer of hex digits 17 to 24."""
    return int(digest[16:24], 16) % n


def filing_link(cik: int, adsh: str) -> str:
    """The index page of one filing."""
    return f"{ARCHIVES}/{cik}/{adsh.replace('-', '')}/{adsh}-index.htm"


def golden_sample(conn: psycopg.Connection, n: int) -> list[GoldenCase]:
    """The first n companies of the 2026-09-30 cohort in digest order, without values.

    The links are the filings that report the quarter end, and for a fourth quarter also those that
    report the nine months before it.
    """
    cohort = {int(row["cik"]): row["name"] for row in read_csv(COHORT)}
    if not cohort:
        raise UsageError("reports/cohort_2026-09-30.csv is missing; run: asfiled cohort build")
    cases = []
    for number, cik in enumerate(sorted(cohort, key=golden_digest)[:n], start=1):
        quarters = conn.execute(
            "select fy, fq, ddate from core.quarters(%s, %s)"
            " where item = 'revenue' and value is not null order by ddate",
            (GOLDEN_AS_OF, [cik]),
        ).fetchall()
        fy, fq, ddate = quarters[golden_position(golden_digest(cik), len(quarters))]
        filings = conn.execute(
            "select distinct adsh from core.fact_version"
            " where cik = %(cik)s and known_date <= %(t)s"
            "   and item in ('revenue', 'net_income', 'total_assets')"
            "   and (ddate = %(ddate)s"
            "        or (%(fq)s = 4 and qtrs = 3 and ddate = (date_trunc('month', %(ddate)s::date)"
            "            - interval '2 months' - interval '1 day')::date))"
            " order by adsh",
            {"cik": cik, "t": GOLDEN_AS_OF, "ddate": ddate, "fq": fq},
        ).fetchall()
        links = tuple(filing_link(cik, adsh) for (adsh,) in filings)
        cases.append(GoldenCase(f"g{number:02d}", cik, cohort[cik], fy, fq, ddate, links))
    return cases


def run_golden_sample(args: argparse.Namespace, config: Config) -> int:
    """`golden sample --n 12`: companies, quarters and links, never values."""
    with db.connect(config.dsn) as conn:
        for case in golden_sample(conn, args.n):
            print(f"{case.case_id} {case.cik} {case.company}")
            print(f"  fiscal {case.fy} Q{case.fq}, quarter end {case.quarter_end}")
            for link in case.links:
                print(f"  {link}")
    return 0


def _wanted_filings(config: Config, n: int) -> list[tuple[int, str]]:
    """Filings of the sample, and those named in the golden file if it exists already."""
    with db.connect(config.dsn) as conn:
        cases = golden_sample(conn, n)
    wanted = {(case.cik, link.split("/")[-1][:20]) for case in cases for link in case.links}
    for row in read_csv(GOLDEN_CSV):
        for column in ("accession_1", "accession_2"):
            if row[column]:
                wanted.add((int(row["cik"]), row[column]))
    return sorted(wanted)


def run_golden_fetch(args: argparse.Namespace, config: Config) -> int:
    """`golden fetch`: the main document of each filing, into data/golden/."""
    rows = {(row["url"]): row for row in read_csv(GOLDEN_MANIFEST)}
    with Client.from_config(config) as client:
        for cik, adsh in _wanted_filings(config, args.n):
            folder = f"{ARCHIVES}/{cik}/{adsh.replace('-', '')}"
            listing = client.get_json(f"{folder}/index.json")["directory"]["item"]
            names = [item["name"] for item in listing]
            name = main_document(names, {item["name"]: str(item["size"]) for item in listing})
            target = config.golden_dir / adsh / name
            url = f"{folder}/{name}"
            if target.exists() and url in rows:
                continue
            done = client.download(url, target)
            rows[url] = {
                "url": url,
                "sha256": done.sha256,
                "bytes": str(done.bytes),
                "fetched_at_utc": utc_text(done.fetched_at),
            }
            print(f"{adsh} {name} {done.bytes:,} bytes")
    header = ("url", "sha256", "bytes", "fetched_at_utc")
    write_csv(GOLDEN_MANIFEST, header, [[rows[k][c] for c in header] for k in sorted(rows)])
    return 0


def main_document(names: list[str], sizes: dict[str, str]) -> str:
    """The largest HTML page of a filing that is not an R page, an index or an exhibit."""

    def size(name: str) -> int:
        text = sizes.get(name, "")
        return int(text) if text.isdigit() else 0

    pages = [
        name
        for name in names
        if DOCUMENT.fullmatch(name)
        and not name.lower().endswith(".txt")
        and not re.fullmatch(r"R\d+\.htm", name)
        and "index" not in name.lower()
        and not re.search(r"ex[-_]?\d", name.lower())
    ]
    if not pages:
        raise AsFiledError(f"no main document among {names}")
    return max(pages, key=lambda name: (size(name), name))
