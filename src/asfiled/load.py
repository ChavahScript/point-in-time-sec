"""Loader: `sub.txt` and `num.txt` into raw.batch, raw.filing and raw.num (SPEC 15).

`load_source` works on an open connection and inside its transaction, so a caller can roll it
back. A `Source` is a zip (`ZipSource`) or a folder (`FolderSource`) with the two files.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import io
import json
import re
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import IO

import psycopg

from asfiled import db, fsds
from asfiled.config import ROOT, AsFiledError, Config, UsageError
from asfiled.fsds import NUM_REASONS, SUB_REASONS
from asfiled.report_basic import git_commit

LOG = ROOT / "LOG.md"
FORMS = frozenset(
    {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "10-KT/A", "10-QT/A"},
)
SUB_FIELDS = (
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
)
NUM_FIELDS = ("adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value")
ADSH = re.compile(r"\d{10}-\d{2}-\d{6}")
ACCEPTED = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\.0)?")
GOODS_TAG = b"SalesRevenueGoodsNet"
"""Not one of the 22 tags. Filings that have no other revenue tag are counted for CK-5."""
GOODS_TAGS = frozenset({GOODS_TAG})
REVENUE_TAGS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
)
SMALLEST = Decimal("0.0001")
MAX_TWO_VALUES = 25
NumKey = tuple[str, str, dt.date, int]
"""(adsh, tag, ddate, qtrs)."""


@dataclass(frozen=True)
class Filing:
    """One row of sub.txt in the types of raw.filing."""

    adsh: str
    cik: int
    name: str
    sic: int | None
    countryba: str | None
    afs: str | None
    fye: str | None
    form: str
    period: dt.date
    filed: dt.date
    accepted: dt.datetime
    nciks: int


@dataclass(frozen=True)
class Difference:
    """A number of a filing that is already stored and is not the same in this file (AP-10)."""

    adsh: str
    tag: str
    ddate: dt.date
    qtrs: int
    stored: Decimal | None
    in_file: Decimal | None


@dataclass
class Counts:
    """Rows read and kept, rejects by reason. `balanced` is LD-4. `goods_only` is for CK-5."""

    sub_read: int = 0
    sub_kept: int = 0
    sub_rejected: Counter[str] = field(default_factory=Counter)
    num_read: int = 0
    num_kept: int = 0
    num_rejected: Counter[str] = field(default_factory=Counter)
    duplicate_same: int = 0
    n_10k: int = 0
    n_10q: int = 0
    goods_only: int = 0

    def balanced(self) -> bool:
        sub = self.sub_kept + self.sub_rejected.total()
        num = self.num_kept + self.num_rejected.total() + self.duplicate_same
        return sub == self.sub_read and num == self.num_read

    def as_dict(self) -> dict[str, int]:
        """Flat, with a zero for every reason that did not occur."""
        result = {"sub_read": self.sub_read, "sub_kept": self.sub_kept}
        result |= {"num_read": self.num_read, "num_kept": self.num_kept}
        result |= {reason: self.sub_rejected[reason] for reason in SUB_REASONS}
        result |= {reason: self.num_rejected[reason] for reason in NUM_REASONS}
        result |= {"duplicate_same": self.duplicate_same}
        result |= {"n_10k": self.n_10k, "n_10q": self.n_10q}
        return result | {"goods_only": self.goods_only}


@dataclass
class Parsed:
    """The kept content of one file, before it reaches the database."""

    filings: dict[str, Filing]
    numbers: dict[NumKey, Decimal]
    already: dict[str, Filing]
    already_numbers: dict[NumKey, Decimal]
    counts: Counts
    two_values: list[NumKey] = field(default_factory=list)
    """Keys for which one file holds two values; none of their rows is kept (LD-5)."""


@dataclass
class LoadResult:
    """What a load did. `loaded` is false when the same file was there already (LD-6)."""

    loaded: bool
    counts: Counts
    batch_id: int
    differences: list[Difference]
    stored_only: int = 0
    two_values: list[NumKey] = field(default_factory=list)


class FolderSource:
    """A folder with sub.txt and num.txt, as the committed fixtures have it."""

    source = "fixture"

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.name = folder.name
        self.url = f"file:{folder.name}"
        if not all((folder / name).is_file() for name in ("sub.txt", "num.txt")):
            raise UsageError(f"{folder} does not hold sub.txt and num.txt")
        content = b"".join((folder / name).read_bytes() for name in ("sub.txt", "num.txt"))
        self.bytes = len(content)
        self.sha256 = hashlib.sha256(content).hexdigest()
        self.fetched_at = dt.datetime.now(dt.UTC)

    @contextlib.contextmanager
    def open(self, name: str) -> Iterator[IO[bytes]]:
        with (self.folder / name).open("rb") as file:
            yield file


class ZipSource:
    """A quarterly zip. The two files are read without extracting them."""

    source = "fsds"

    def __init__(self, path: Path, *, url: str = "", fetched_at: dt.datetime | None = None) -> None:
        if not path.is_file():
            raise UsageError(f"{path.name} is not in {path.parent.name}/; fetch it first")
        self.path = path
        self.name = path.stem
        self.url = url or fsds.url_of(path.stem)
        self.bytes = path.stat().st_size
        with path.open("rb") as file:
            self.sha256 = hashlib.file_digest(file, "sha256").hexdigest()
        stored = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.UTC)
        self.fetched_at = fetched_at or stored

    @contextlib.contextmanager
    def open(self, name: str) -> Iterator[IO[bytes]]:
        with zipfile.ZipFile(self.path) as archive, archive.open(name) as file:
            yield io.BufferedReader(file, 1 << 20)  # type: ignore[arg-type]


Source = FolderSource | ZipSource


def read_table(file: IO[bytes], name: str, fields: tuple[str, ...]) -> Iterator[list[bytes]]:
    """Rows of a tab-delimited file without quoting (LD-1), reduced to the named fields.

    Lines end with a newline byte only. A row of sub.txt with another number of fields than the
    header is an error, because a lost field boundary moves every later column. In num.txt a tab
    inside a quoted segment name or a footnote gives a row more fields (26 of 3,409,930 rows of
    2025q2). The columns before the tab keep their place: the cut segment is not blank, so LD-3
    rejects the row as before, and a footnote is the last column. Fewer fields are an error.
    """
    surplus_ok = name == "num.txt"
    header = file.readline().rstrip(b"\n").split(b"\t")
    names = [column.decode("ascii") for column in header]
    missing = [wanted for wanted in fields if wanted not in names]
    if missing:
        raise AsFiledError(f"{name} has no column {', '.join(missing)}")
    picks = [names.index(wanted) for wanted in fields]
    if surplus_ok and picks != list(range(len(fields))):
        raise AsFiledError(f"{name}: the columns are {' '.join(names)}, expected {fields} first")
    for number, line in enumerate(file, start=2):
        cells = line.rstrip(b"\n").split(b"\t")
        if len(cells) != len(header) and not (surplus_ok and len(cells) > len(header)):
            raise AsFiledError(
                f"{name} line {number}: {len(cells)} fields, the header has {len(header)}"
            )
        yield [cells[pick] for pick in picks]


def _date(text: str, what: str) -> dt.date:
    if not re.fullmatch(r"\d{8}", text):
        raise AsFiledError(f"{what}: not a date like 20090531: '{text}'")
    return dt.datetime.strptime(text, "%Y%m%d").date()


def reject_filing(form: str, countryba: str, sic: str) -> str | None:
    """The first failing rule of LD-2, rules 1 to 4."""
    if form not in FORMS:
        return "form"
    if countryba != "US":
        return "not_us"
    if not sic:
        return "no_sic"
    if 6000 <= int(sic) <= 6799:
        return "financial"
    return None


def _filing(row: dict[str, str]) -> Filing:
    adsh = row["adsh"]
    if not ADSH.fullmatch(adsh):
        raise AsFiledError(f"sub.txt: not an accession number: '{adsh}'")
    accepted = ACCEPTED.fullmatch(row["accepted"])
    if accepted is None:
        raise AsFiledError(f"sub.txt {adsh}: accepted is '{row['accepted']}' (KA-6, LD-8)")
    return Filing(
        adsh=adsh,
        cik=int(row["cik"]),
        name=row["name"],
        sic=int(row["sic"]) if row["sic"] else None,
        countryba=row["countryba"] or None,
        afs=row["afs"] or None,
        fye=row["fye"] or None,
        form=row["form"],
        period=_date(row["period"], f"sub.txt {adsh} period"),
        filed=_date(row["filed"], f"sub.txt {adsh} filed"),
        accepted=dt.datetime.fromisoformat(accepted.group(1)),
        nciks=int(row["nciks"]),
    )


def read_filings(source: Source, loaded: frozenset[str], parsed: Parsed) -> None:
    """sub.txt: LD-2, in the order of its table."""
    counts = parsed.counts
    with source.open("sub.txt") as file:
        for cells in read_table(file, "sub.txt", SUB_FIELDS):
            row = {name: cell.decode("utf-8") for name, cell in zip(SUB_FIELDS, cells, strict=True)}
            counts.sub_read += 1
            reason = reject_filing(row["form"], row["countryba"], row["sic"])
            if reason is not None:
                counts.sub_rejected[reason] += 1
                continue
            filing = _filing(row)
            if filing.adsh in parsed.filings or filing.adsh in parsed.already:
                raise AsFiledError(f"sub.txt: {filing.adsh} is there twice")
            if filing.adsh in loaded:
                counts.sub_rejected["already_loaded"] += 1
                parsed.already[filing.adsh] = filing
                continue
            parsed.filings[filing.adsh] = filing
            counts.sub_kept += 1
            counts.n_10k += filing.form == "10-K"
            counts.n_10q += filing.form == "10-Q"


def reject_number(cells: list[bytes], tags: frozenset[bytes]) -> str | None:
    """The first failing rule of LD-3, rules 2 to 8. `cells` follow NUM_FIELDS."""
    if cells[1] not in tags:
        return "tag_not_in_list"
    if not cells[2].startswith(b"us-gaap/"):
        return "not_us_gaap"
    if cells[5] != b"USD":
        return "not_usd"
    if cells[6]:
        return "segments"
    if cells[7]:
        return "coreg"
    if not cells[8]:
        return "blank_value"
    if cells[4] not in (b"0", b"1", b"2", b"3", b"4"):
        return "long_duration"
    return None


def exact_value(text: str, what: str) -> Decimal:
    """A value that numeric(28,4) holds without rounding (DM-3)."""
    try:
        value = Decimal(text)
        exact = value.is_finite() and value == value.quantize(SMALLEST)
    except InvalidOperation as error:
        raise AsFiledError(f"{what}: not a number, or too long: '{text}'") from error
    if not exact or abs(value) >= 10**24:
        raise AsFiledError(f"{what}: '{text}' does not fit numeric(28,4)")
    return value


def read_numbers(
    source: Source,
    tags: frozenset[bytes],
    parsed: Parsed,
    progress: Callable[[int], None] | None = None,
) -> None:
    """num.txt, streamed: LD-3 and LD-5. `progress` gets the running count of kept numbers."""
    counts = parsed.counts
    kept = {adsh.encode("ascii"): adsh for adsh in parsed.filings}
    already = {adsh.encode("ascii"): adsh for adsh in parsed.already}
    goods: set[str] = set()
    refused: set[NumKey] = set()
    repeats: Counter[NumKey] = Counter()
    with source.open("num.txt") as file:
        for cells in read_table(file, "num.txt", NUM_FIELDS):
            counts.num_read += 1
            adsh = kept.get(cells[0])
            if adsh is None:
                counts.num_rejected["filing_not_kept"] += 1
                stored = already.get(cells[0])
                if stored is not None and reject_number(cells, tags) is None:
                    key, value = _number(stored, cells)
                    parsed.already_numbers[key] = value
                continue
            reason = reject_number(cells, tags)
            if reason is not None:
                counts.num_rejected[reason] += 1
                if cells[1] == GOODS_TAG and reject_number(cells, GOODS_TAGS) is None:
                    goods.add(adsh)
                continue
            key, value = _number(adsh, cells)
            if key in refused:
                counts.num_rejected["two_values"] += 1
                continue
            before = parsed.numbers.get(key)
            if before is None:
                parsed.numbers[key] = value
                counts.num_kept += 1
                if progress is not None:
                    progress(counts.num_kept)
            elif before == value:
                counts.duplicate_same += 1
                repeats[key] += 1
            else:
                # Every row of the key counts as two_values, also a repeat of the first value.
                del parsed.numbers[key]
                counts.num_kept -= 1
                counts.duplicate_same -= repeats[key]
                counts.num_rejected["two_values"] += 2 + repeats.pop(key, 0)
                parsed.two_values.append(key)
                refused.add(key)
                if len(refused) > MAX_TWO_VALUES:
                    raise AsFiledError(
                        f"more than {MAX_TWO_VALUES} numbers with two values in one file, the last "
                        f"{adsh} {key[1]} {key[2]} qtrs {key[3]}. The batch was not loaded (LD-5)."
                    )
    goods -= {adsh for adsh, tag, _, _ in parsed.numbers if tag in REVENUE_TAGS}
    counts.goods_only = len(goods)


def _number(adsh: str, cells: list[bytes]) -> tuple[NumKey, Decimal]:
    tag = cells[1].decode("ascii")
    what = f"num.txt {adsh} {tag}"
    ddate = _date(cells[3].decode("ascii"), what)
    return (adsh, tag, ddate, int(cells[4])), exact_value(cells[8].decode("ascii"), what)


def parse(
    source: Source,
    tags: frozenset[bytes],
    loaded: frozenset[str],
    progress: Callable[[int], None] | None = None,
) -> Parsed:
    """Read both files. No database is touched."""
    parsed = Parsed({}, {}, {}, {}, Counts())
    read_filings(source, loaded, parsed)
    read_numbers(source, tags, parsed, progress)
    if not parsed.counts.balanced():
        raise AsFiledError(f"reject counts do not add up (LD-4): {parsed.counts}")
    return parsed


def known_tags(conn: psycopg.Connection) -> frozenset[bytes]:
    """The 22 tags of ref.item_tag."""
    rows = conn.execute("select tag from ref.item_tag").fetchall()
    if not rows:
        raise UsageError("ref.item_tag is empty; run: uv run asfiled db migrate")
    return frozenset(tag.encode("ascii") for (tag,) in rows)


def loaded_filings(conn: psycopg.Connection, except_batches: list[int]) -> frozenset[str]:
    """Accession numbers in raw.filing that are not of the batches to be replaced."""
    rows = conn.execute(
        "select adsh from raw.filing where batch_id <> all(%s)", (except_batches,)
    ).fetchall()
    return frozenset(adsh for (adsh,) in rows)


def _insert_batch(conn: psycopg.Connection, source: Source, counts: Counts) -> int:
    row = conn.execute(
        "insert into raw.batch (source, name, url, sha256, bytes, fetched_at, counts)"
        " values (%s, %s, %s, %s, %s, %s, %s) returning batch_id",
        (
            source.source,
            source.name,
            source.url,
            source.sha256,
            source.bytes,
            source.fetched_at,
            json.dumps(counts.as_dict()),
        ),
    ).fetchone()
    return row[0]


def insert_filings(
    conn: psycopg.Connection, batch_id: int, filings: list[Filing], precision: str
) -> dict[str, int]:
    """COPY filings and return filing_id by accession number."""
    statement = (
        "copy raw.filing (adsh, cik, name, sic, countryba, afs, fye, form, period, filed,"
        " accepted, accepted_precision, nciks, batch_id) from stdin"
    )
    with conn.cursor() as cursor, cursor.copy(statement) as copy:
        for f in filings:
            copy.write_row(
                (
                    f.adsh,
                    f.cik,
                    f.name,
                    f.sic,
                    f.countryba,
                    f.afs,
                    f.fye,
                    f.form,
                    f.period,
                    f.filed,
                    f.accepted,
                    precision,
                    f.nciks,
                    batch_id,
                )
            )
    rows = conn.execute(
        "select adsh, filing_id from raw.filing where batch_id = %s", (batch_id,)
    ).fetchall()
    return dict(rows)


def insert_numbers(
    conn: psycopg.Connection, ids: dict[str, int], numbers: dict[NumKey, Decimal]
) -> None:
    """COPY numbers."""
    statement = "copy raw.num (filing_id, tag, ddate, qtrs, value) from stdin"
    with conn.cursor() as cursor, cursor.copy(statement) as copy:
        for (adsh, tag, ddate, qtrs), value in numbers.items():
            copy.write_row((ids[adsh], tag, ddate, qtrs, value))


def compare_already(conn: psycopg.Connection, parsed: Parsed) -> tuple[list[Difference], int]:
    """AP-10: numbers of filings that are stored already. The store is never changed.

    Returns the differences, and how many stored numbers are not in the file (companyfacts holds
    numbers from notes, the quarterly files do not).
    """
    if not parsed.already:
        return [], 0
    rows = conn.execute(
        "select f.adsh, n.tag, n.ddate, n.qtrs, n.value from raw.num n"
        " join raw.filing f using (filing_id) where f.adsh = any(%s)",
        (list(parsed.already),),
    ).fetchall()
    stored: dict[NumKey, Decimal] = {(a, t, d, q): v for a, t, d, q, v in rows}
    found = [
        Difference(*key, stored.get(key), value)
        for key, value in sorted(parsed.already_numbers.items())
        if stored.get(key) != value
    ]
    return found, len(stored.keys() - parsed.already_numbers.keys())


def _earlier(conn: psycopg.Connection, source: Source) -> list[tuple[int, str, dict]]:
    return conn.execute(
        "select batch_id, sha256, counts from raw.batch where source = %s and name = %s"
        " order by batch_id",
        (source.source, source.name),
    ).fetchall()


def _refuse_repost(
    conn: psycopg.Connection, source: Source, earlier: list[tuple[int, str, dict]]
) -> AsFiledError:
    """LD-7: both hashes and both sets of counts."""
    batch_ids = [batch_id for batch_id, _, _ in earlier]
    new = parse(source, known_tags(conn), loaded_filings(conn, batch_ids)).counts.as_dict()
    old_hash, old = earlier[-1][1], earlier[-1][2]
    lines = [f"  {key}: {old.get(key)} -> {value}" for key, value in new.items()]
    changed = [line for line, key in zip(lines, new, strict=True) if old.get(key) != new[key]]
    return AsFiledError(
        f"{source.name} was reposted. Loaded: {old_hash}. This file: {source.sha256}. Counts that "
        "differ:\n" + ("\n".join(changed) or "  none") + "\nWrite the comparison and both hashes "
        "into LOG.md, then load with --replace (LD-7)."
    )


def _delete_batches(conn: psycopg.Connection, batch_ids: list[int]) -> None:
    """The documented --replace path, the only place where rows of raw are deleted (DM-2)."""
    conn.execute(
        "delete from raw.num where filing_id in"
        " (select filing_id from raw.filing where batch_id = any(%s))",
        (batch_ids,),
    )
    conn.execute("delete from raw.filing where batch_id = any(%s)", (batch_ids,))
    conn.execute("delete from raw.batch where batch_id = any(%s)", (batch_ids,))


def load_source(
    conn: psycopg.Connection,
    source: Source,
    *,
    replace: bool = False,
    refresh: bool = True,
    progress: Callable[[int], None] | None = None,
) -> LoadResult:
    """Load one file in one transaction (LD-9), or find that it is loaded already (LD-6)."""
    with conn.transaction():
        db.lock_writer(conn)
        earlier = _earlier(conn, source)
        for batch_id, sha256, counts in earlier:
            if sha256 == source.sha256:
                return LoadResult(False, _counts_of(counts), batch_id, [])
        replaced: list[int] = []
        if earlier:
            if not replace:
                raise _refuse_repost(conn, source, earlier)
            if not LOG.exists() or source.sha256 not in LOG.read_text(encoding="utf-8"):
                raise UsageError(
                    f"LOG.md does not hold the hash {source.sha256}. Write the comparison of the "
                    "counts into it before --replace (LD-7)."
                )
            replaced = [batch_id for batch_id, _, _ in earlier]
        parsed = parse(source, known_tags(conn), loaded_filings(conn, replaced), progress)
        if replaced:
            _delete_batches(conn, replaced)
        batch_id = _insert_batch(conn, source, parsed.counts)
        ids = insert_filings(conn, batch_id, list(parsed.filings.values()), "m")
        insert_numbers(conn, ids, parsed.numbers)
        differences, stored_only = compare_already(conn, parsed)
        if refresh:
            db.refresh_views(conn)
    return LoadResult(True, parsed.counts, batch_id, differences, stored_only, parsed.two_values)


def _counts_of(flat: dict[str, int]) -> Counts:
    return Counts(
        sub_read=flat["sub_read"],
        sub_kept=flat["sub_kept"],
        sub_rejected=Counter({reason: flat[reason] for reason in SUB_REASONS}),
        num_read=flat["num_read"],
        num_kept=flat["num_kept"],
        num_rejected=Counter({reason: flat.get(reason, 0) for reason in NUM_REASONS}),
        duplicate_same=flat["duplicate_same"],
        n_10k=flat["n_10k"],
        n_10q=flat["n_10q"],
        goods_only=flat.get("goods_only", 0),
    )


def load_folder(conn: psycopg.Connection, folder: Path, *, refresh: bool = True) -> LoadResult:
    """Load a committed fixture: a folder with sub.txt and num.txt."""
    return load_source(conn, FolderSource(folder), refresh=refresh)


def load_zip(
    conn: psycopg.Connection,
    path: Path,
    *,
    url: str = "",
    fetched_at: dt.datetime | None = None,
    replace: bool = False,
    refresh: bool = True,
    progress: Callable[[int], None] | None = None,
) -> LoadResult:
    """Load a quarterly zip. Its name is the file name without `.zip`."""
    source = ZipSource(path, url=url, fetched_at=fetched_at)
    return load_source(conn, source, replace=replace, refresh=refresh, progress=progress)


def print_result(name: str, result: LoadResult) -> None:
    """Counts of one load, in the order of SPEC 15."""
    counts = result.counts
    if not result.loaded:
        print(f"{name}: the same file is loaded already, nothing changed")
    print(f"{name}: kept {counts.sub_kept:,} of {counts.sub_read:,} filings")
    for reason in SUB_REASONS:
        print(f"  {reason}: {counts.sub_rejected[reason]:,}")
    print(f"{name}: kept {counts.num_kept:,} of {counts.num_read:,} numbers")
    for reason in NUM_REASONS:
        print(f"  {reason}: {counts.num_rejected[reason]:,}")
    print(f"  duplicate_same: {counts.duplicate_same:,}")
    for adsh, tag, ddate, qtrs in result.two_values:
        print(f"  two values, none kept (LD-5): {adsh} {tag} {ddate} qtrs {qtrs}")
    print(f"{name}: 10-K {counts.n_10k:,}, 10-Q {counts.n_10q:,}")
    for d in result.differences:
        print(
            f"  differs: {d.adsh} {d.tag} {d.ddate} qtrs {d.qtrs}: "
            f"stored {d.stored}, file {d.in_file}; the stored value stays (AP-10)"
        )
    if result.stored_only:
        print(f"  stored numbers of already loaded filings not in the file: {result.stored_only:,}")


def load_quarter(
    config: Config, quarter: str, *, replace: bool = False, refresh: bool = True
) -> bool:
    """Load one downloaded quarter into the main database. True if rows were added."""
    fsds.check_quarter(quarter)
    row = fsds.manifest_row(quarter)
    fetched_at = None
    path = fsds.zip_path(config, quarter)
    with db.connect(config.dsn) as conn:
        _check_ready(conn)
        source = ZipSource(path)
        if row is not None and row["sha256"] == source.sha256:
            fetched_at = dt.datetime.fromisoformat(row["fetched_at_utc"])
        result = load_zip(conn, path, fetched_at=fetched_at, replace=replace, refresh=refresh)
    print_result(quarter, result)
    if result.loaded:
        values: dict[str, object] = {
            "url": source.url,
            "sha256": source.sha256,
            "bytes": source.bytes,
            "fetched_at_utc": fsds.utc_text(fetched_at or source.fetched_at),
            "loaded_at_utc": fsds.utc_text(dt.datetime.now(dt.UTC)),
            **result.counts.as_dict(),
            "tool_commit": git_commit(),
        }
        fsds.update_manifest(quarter, values)
    return result.loaded


def _check_ready(conn: psycopg.Connection) -> None:
    """Tables must exist. The reference files are loaded again, because `fetch days` writes one."""
    if conn.execute("select to_regclass('raw.num')").fetchone()[0] is None:
        raise UsageError("the database has no tables; run: uv run asfiled db migrate")
    with conn.transaction():
        db.lock_writer(conn)
        db.sync_reference(conn)
    if conn.execute("select count(*) from ref.closed_day").fetchone()[0] == 0:
        raise UsageError(
            "ref.closed_day is empty, so filing dates would be wrong. Run first: "
            "uv run --env-file .env asfiled fetch days"
        )


def refresh(config: Config) -> None:
    """Refresh the core views of the main database once, at the end of a range (DM-5)."""
    with db.connect(config.dsn) as conn, conn.transaction():
        db.lock_writer(conn)
        db.refresh_views(conn)


def run_fsds(args: argparse.Namespace, config: Config) -> int:
    """`load fsds QUARTER`."""
    load_quarter(config, args.quarter, replace=args.replace)
    if args.delete:
        fsds.zip_path(config, args.quarter).unlink()
    return 0


def run_fixture(args: argparse.Namespace, config: Config) -> int:
    """`load fixture FOLDER ...`. Refused for the main database: fixtures are not filings."""
    if not args.test:
        raise UsageError("fixtures go into the test database only; give --test")
    with db.connect(db.chosen_dsn(args, config)) as conn:
        for folder in args.folder:
            print_result(folder.name, load_folder(conn, folder))
    return 0
