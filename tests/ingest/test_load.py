"""Loader, migration and fixtures (SPEC 5, 6, 15)."""

from __future__ import annotations

import datetime as dt
import zipfile
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from asfiled import db as database
from asfiled import load
from asfiled.config import AsFiledError, UsageError, load_config
from asfiled.fixture import (
    FIXTURE_ZIP_SHA256,
    blank_columns,
    export_oracle,
    golden_digest,
    golden_position,
)
from asfiled.fsds import NUM_REASONS, SUB_REASONS, quarter_range

pytestmark = pytest.mark.m2_1
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
REAL = FIXTURES / "fsds_2009q2"
SUB = [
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
NUM = ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value", "footnote"]
A = "0000000901-20-000001"
B = "0000000902-20-000001"


def sub_row(adsh: str = A, **changes: str) -> dict[str, str]:
    row = dict.fromkeys(SUB, "")
    row |= {"adsh": adsh, "cik": str(int(adsh[:10])), "name": "TEST", "sic": "7372"}
    row |= {"countryba": "US", "fye": "1231", "form": "10-Q", "period": "20200331"}
    row |= {"filed": "20200506", "accepted": "2020-05-06 16:05:00.0", "nciks": "1"}
    return row | changes


def num_row(adsh: str = A, value: str = "100.0000", **changes: str) -> dict[str, str]:
    row = dict.fromkeys(NUM, "")
    row |= {"adsh": adsh, "tag": "Revenues", "version": "us-gaap/2019", "ddate": "20200331"}
    row |= {"qtrs": "1", "uom": "USD", "value": value}
    return row | changes


def write(folder: Path, subs: list[dict[str, str]], nums: list[dict[str, str]]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, header, rows in (("sub.txt", SUB, subs), ("num.txt", NUM, nums)):
        lines = ["\t".join(header), *["\t".join(row[c] for c in header) for row in rows]]
        (folder / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    return folder


def zipped(folder: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w") as archive:
        for name in ("sub.txt", "num.txt"):
            archive.write(folder / name, name)
    return target


@pytest.fixture
def empty(db: psycopg.Connection) -> psycopg.Connection:
    """The test database without raw rows, inside the transaction of the test."""
    db.execute("truncate raw.num, raw.filing, raw.batch")
    return db


def rows(conn: psycopg.Connection) -> int:
    return conn.execute(
        "select (select count(*) from raw.filing) + (select count(*) from raw.num)"
        " + (select count(*) from raw.batch)"
    ).fetchone()[0]


def test_migrate_twice(db: psycopg.Connection) -> None:
    for schema in database.SCHEMAS:
        db.execute(f"drop schema {schema} cascade")
    assert "schema/10_tables.sql" in database.migrate(db)
    assert database.migrate(db) == []
    found = db.execute(
        "select nspname from pg_namespace where nspname = any(%s)", (list(database.SCHEMAS),)
    ).fetchall()
    assert {name for (name,) in found} == set(database.SCHEMAS)
    counts = db.execute(
        "select (select count(*) from ref.item), (select count(*) from ref.item_tag)"
    )
    assert counts.fetchone() == (12, 22)


def test_changed_schema_file_is_refused(db: psycopg.Connection) -> None:
    db.execute("update ref.applied_file set sha256 = repeat('0', 64) where path like 'schema/%'")
    with pytest.raises(AsFiledError, match="changed after it was applied"):
        database.migrate(db)


def test_no_forbidden_columns(db: psycopg.Connection) -> None:
    found = db.execute(
        "select table_schema, table_name, column_name from information_schema.columns"
        " where table_schema in ('raw', 'core') and column_name in ('prevrpt', 'fy', 'fp')"
    ).fetchall()
    assert found == []


def test_real_fixture_counts(empty: psycopg.Connection) -> None:
    result = load.load_folder(empty, REAL)
    expected = dict.fromkeys((*SUB_REASONS, *NUM_REASONS), 0)
    expected |= {"form": 2, "not_us": 1, "filing_not_kept": 646, "tag_not_in_list": 2818}
    expected |= {"not_us_gaap": 94, "segments": 36, "sub_read": 22, "sub_kept": 19}
    expected |= {"num_read": 3999, "num_kept": 405, "duplicate_same": 0, "n_10k": 1, "n_10q": 16}
    expected |= {"goods_only": 0}
    assert result.counts.as_dict() == expected
    assert result.counts.balanced()
    assert empty.execute(
        "select accepted, accepted_precision from raw.filing where cik = 1031296"
    ).fetchone() == (dt.datetime(2009, 5, 7, 17, 17), "m")


@pytest.mark.m2_2
@pytest.mark.needs_data
def test_real_zip(empty: psycopg.Connection) -> None:
    path = load_config().raw_dir / "2009q2.zip"
    if not path.exists():
        pytest.skip("needs data/raw/2009q2.zip")
    found = load.ZipSource(path).sha256
    assert found == FIXTURE_ZIP_SHA256, f"reposted: {found}, expected {FIXTURE_ZIP_SHA256}"
    from_zip = load.load_zip(empty, path, refresh=False).counts.as_dict()
    empty.execute("truncate raw.num, raw.filing, raw.batch")
    assert load.load_folder(empty, REAL, refresh=False).counts.as_dict() == from_zip


def test_second_load_changes_nothing(empty: psycopg.Connection) -> None:
    first = load.load_folder(empty, REAL)
    before = rows(empty)
    second = load.load_folder(empty, REAL)
    assert (first.loaded, second.loaded) == (True, False)
    assert second.counts.as_dict() == first.counts.as_dict()
    assert rows(empty) == before


def test_crash_leaves_no_rows(empty: psycopg.Connection) -> None:
    def crash(kept: int) -> None:
        if kept == 200:
            raise RuntimeError("crash")

    with pytest.raises(RuntimeError, match="crash"):
        load.load_source(empty, load.FolderSource(REAL), progress=crash)
    assert rows(empty) == 0


def test_crash_after_the_copy_leaves_no_rows(
    empty: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(*args: object) -> None:
        raise RuntimeError("crash")

    monkeypatch.setattr(load, "compare_already", crash)
    with pytest.raises(RuntimeError, match="crash"):
        load.load_folder(empty, REAL)
    assert rows(empty) == 0


def test_repost_and_replace(
    empty: psycopg.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = zipped(write(tmp_path / "a", [sub_row()], [num_row()]), tmp_path / "2020q2.zip")
    first = load.load_zip(empty, old, refresh=False)
    new_folder = write(tmp_path / "b", [sub_row()], [num_row(value="101.0000")])
    (tmp_path / "new").mkdir()
    new = zipped(new_folder, tmp_path / "new" / "2020q2.zip")
    hashes = [load.ZipSource(path).sha256 for path in (old, new)]
    with pytest.raises(AsFiledError) as caught:
        load.load_zip(empty, new, refresh=False)
    assert all(text in str(caught.value) for text in hashes)
    monkeypatch.setattr(load, "LOG", tmp_path / "LOG.md")
    with pytest.raises(UsageError, match=r"LOG\.md"):
        load.load_zip(empty, new, replace=True, refresh=False)
    (tmp_path / "LOG.md").write_text(f"compared {hashes[0]} {hashes[1]}\n", encoding="utf-8")
    second = load.load_zip(empty, new, replace=True, refresh=False)
    assert second.batch_id != first.batch_id
    assert empty.execute("select value from raw.num").fetchall() == [(Decimal("101.0000"),)]
    assert empty.execute("select count(*) from raw.batch").fetchone() == (1,)


def test_quotes_and_unusual_line_ends(empty: psycopg.Connection, tmp_path: Path) -> None:
    subs = [sub_row(name='O\'NEIL "X" \u2028\x0b CO'), sub_row(B)]
    nums = [num_row(footnote='an open " quote'), num_row(B, footnote="b\rb")]
    result = load.load_folder(empty, write(tmp_path / "q", subs, nums), refresh=False)
    assert (result.counts.sub_kept, result.counts.num_kept) == (2, 2)


def test_tab_inside_a_segment_or_a_footnote(empty: psycopg.Connection, tmp_path: Path) -> None:
    nums = [num_row(segments='"Investment=A,\tB;"'), num_row(footnote="a\tb")]
    result = load.load_folder(empty, write(tmp_path / "t", [sub_row()], nums), refresh=False)
    assert result.counts.num_rejected["segments"] == 1
    assert empty.execute("select value from raw.num").fetchall() == [(Decimal("100.0000"),)]
    bad = write(tmp_path / "bad", [sub_row(name="A\tB")], [])
    with pytest.raises(AsFiledError, match="line 2: 13 fields"):
        load.load_folder(empty, bad, refresh=False)


def test_two_values_refuse_the_key_and_not_the_file(
    empty: psycopg.Connection, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nums = [
        num_row(),
        num_row(value="101.0000", version="us-gaap/2018"),
        num_row(value="100.0000", version="us-gaap/2017"),
        num_row(tag="Assets", qtrs="0", value="7"),
    ]
    result = load.load_folder(empty, write(tmp_path / "c", [sub_row()], nums), refresh=False)
    assert result.counts.num_rejected["two_values"] == 3
    assert (result.counts.num_kept, result.counts.balanced()) == (1, True)
    assert empty.execute("select tag, value from raw.num").fetchall() == [
        ("Assets", Decimal("7.0000"))
    ]
    load.print_result("c", result)
    printed = capsys.readouterr().out
    assert f"two values, none kept (LD-5): {A} Revenues 2020-03-31 qtrs 1" in printed
    assert "101" not in printed


def test_a_repeat_before_the_other_value_is_counted_as_two_values(
    empty: psycopg.Connection, tmp_path: Path
) -> None:
    """LD-5: none of the rows of the key is kept, and each is counted as two_values."""
    nums = [
        num_row(),
        num_row(value="100", version="us-gaap/2018"),
        num_row(value="101.0000", version="us-gaap/2017"),
    ]
    counts = load.load_folder(empty, write(tmp_path / "r", [sub_row()], nums), refresh=False).counts
    assert (counts.num_kept, counts.duplicate_same) == (0, 0)
    assert (counts.num_rejected["two_values"], counts.balanced()) == (3, True)


def test_too_many_keys_with_two_values_abort(empty: psycopg.Connection, tmp_path: Path) -> None:
    days = [f"{2000 + i}0331" for i in range(load.MAX_TWO_VALUES + 1)]
    nums = [num_row(value=v, ddate=d, version=f"us-gaap/20{v}") for d in days for v in ("18", "19")]
    with pytest.raises(AsFiledError, match="more than 25 numbers with two values"):
        load.load_folder(empty, write(tmp_path / "m", [sub_row()], nums), refresh=False)
    assert rows(empty) == 0


def test_filings_with_only_the_goods_tag(empty: psycopg.Connection, tmp_path: Path) -> None:
    goods = {"tag": "SalesRevenueGoodsNet"}
    nums = [num_row(**goods), num_row(), num_row(B, **goods), num_row(B, tag="Assets", qtrs="0")]
    folder = write(tmp_path / "g", [sub_row(), sub_row(B)], nums)
    assert load.load_folder(empty, folder, refresh=False).counts.goods_only == 1


def test_same_value_twice(empty: psycopg.Connection, tmp_path: Path) -> None:
    nums = [num_row(), num_row(value="100", version="us-gaap/2018")]
    counts = load.load_folder(empty, write(tmp_path / "s", [sub_row()], nums), refresh=False).counts
    assert (counts.num_kept, counts.duplicate_same, counts.balanced()) == (1, 1, True)


Change = dict[str, str]
NUM_CASES: list[tuple[str, Change]] = [
    ("filing_not_kept", {"adsh": "0000000999-20-000001"}),
    ("tag_not_in_list", {"tag": "SalesRevenueGoodsNet"}),
    ("not_us_gaap", {"version": A}),
    ("not_usd", {"uom": "shares"}),
    ("segments", {"segments": "Segment=A;"}),
    ("coreg", {"coreg": "PARENT"}),
    ("blank_value", {"value": ""}),
    ("long_duration", {"qtrs": "5"}),
]


def test_every_number_reason_in_order(empty: psycopg.Connection, tmp_path: Path) -> None:
    nums = []
    merged: Change = {}
    for _, change in reversed(NUM_CASES):
        nums.append(num_row() | change)
        merged |= change
        nums.append(num_row() | merged)
    counts = load.load_folder(empty, write(tmp_path / "n", [sub_row()], nums), refresh=False).counts
    assert counts.num_rejected == dict.fromkeys(NUM_REASONS[:-1], 2)  # two_values is no row rule
    assert counts.num_kept == 0


def test_every_filing_reason_in_order(empty: psycopg.Connection, tmp_path: Path) -> None:
    cases = [
        ("form", {"form": "8-K", "countryba": "", "sic": ""}),
        ("not_us", {"countryba": "CA", "sic": "6022"}),
        ("not_us", {"countryba": ""}),
        ("no_sic", {"sic": ""}),
        ("financial", {"sic": "6000"}),
        ("financial", {"sic": "6799"}),
        ("", {"sic": "5990"}),
        ("", {"sic": "6800", "form": "10-KT/A"}),
    ]
    subs = [sub_row(f"0000000901-20-{i:06d}", **change) for i, (_, change) in enumerate(cases)]
    counts = load.load_folder(empty, write(tmp_path / "f", subs, []), refresh=False).counts
    assert counts.sub_rejected == {"form": 1, "not_us": 2, "no_sic": 1, "financial": 2}
    assert counts.sub_kept == 2


@pytest.mark.parametrize("value", ["12345678901234567890.1234", "-0.0001", "0.0000"])
def test_exact_values(empty: psycopg.Connection, tmp_path: Path, value: str) -> None:
    load.load_folder(
        empty, write(tmp_path / "e", [sub_row()], [num_row(value=value)]), refresh=False
    )
    assert empty.execute("select value from raw.num").fetchone() == (Decimal(value),)


@pytest.mark.parametrize("value", ["0.00001", "abc", "NaN", "Infinity", "1" + "0" * 25])
def test_values_that_do_not_fit(empty: psycopg.Connection, tmp_path: Path, value: str) -> None:
    with pytest.raises(AsFiledError, match=r"numeric|not a number"):
        load.load_folder(
            empty, write(tmp_path / "v", [sub_row()], [num_row(value=value)]), refresh=False
        )


@pytest.mark.parametrize("change", [{"accepted": ""}, {"filed": ""}, {"period": ""}])
def test_missing_dates_abort(empty: psycopg.Connection, tmp_path: Path, change: Change) -> None:
    with pytest.raises(AsFiledError, match=A):
        load.load_folder(empty, write(tmp_path / "d", [sub_row(**change)], []), refresh=False)


def test_already_loaded_from_the_api(
    empty: psycopg.Connection, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    batch = empty.execute(
        "insert into raw.batch (source, name, url, sha256, bytes, fetched_at, counts) values"
        " ('companyfacts', 'CIK', '', repeat('a', 64), 1, now(), '{}') returning batch_id"
    ).fetchone()[0]
    filing = empty.execute(
        "insert into raw.filing (adsh, cik, name, form, period, filed, accepted,"
        " accepted_precision, nciks, batch_id) values (%s, 901, 'T', '10-Q', '2020-03-31',"
        " '2020-05-06', '2020-05-06 16:05:01', 's', 1, %s) returning filing_id",
        (A, batch),
    ).fetchone()[0]
    empty.execute(
        "insert into raw.num values (%s, 'Revenues', '2020-03-31', 1, 100),"
        " (%s, 'Assets', '2020-03-31', 0, 5)",
        (filing, filing),
    )
    subs = [sub_row(), sub_row(B)]
    nums = [num_row(value="101.0000"), num_row(tag="NetIncomeLoss", value="1.0000"), num_row(B)]
    result = load.load_folder(empty, write(tmp_path / "x", subs, nums), refresh=False)
    assert result.counts.sub_rejected == {"already_loaded": 1}
    assert result.counts.num_rejected == {"filing_not_kept": 2}
    found = {d.tag: (d.stored, d.in_file) for d in result.differences}
    assert found == {
        "Revenues": (Decimal(100), Decimal(101)),
        "NetIncomeLoss": (None, Decimal(1)),
    }
    assert result.stored_only == 1
    assert empty.execute(
        "select value from raw.num where filing_id = %s and tag = 'Revenues'", (filing,)
    ).fetchone() == (Decimal(100),)
    load.print_result("x", result)
    assert "stored 100.0000, file 101.0000" in capsys.readouterr().out


def test_load_without_core(empty: psycopg.Connection) -> None:
    empty.execute("drop schema core cascade")
    empty.execute("create schema core")
    assert load.load_folder(empty, REAL).loaded


@pytest.mark.parametrize(
    "name", ["toy_a", "toy_cal", "leak_toy", "msft_fy2017", "adbe_fy2025", "fsds_2009q2"]
)
def test_fixtures_load_and_export(empty: psycopg.Connection, tmp_path: Path, name: str) -> None:
    result = load.load_folder(empty, FIXTURES / name, refresh=False)
    ciks = [c for (c,) in empty.execute("select distinct cik from raw.filing").fetchall()]
    exported = export_oracle(empty, ciks, tmp_path / name)
    assert exported == (result.counts.sub_kept, result.counts.num_kept)
    before = _raw(empty)
    empty.execute("truncate raw.num, raw.filing, raw.batch")
    load.load_folder(empty, tmp_path / name, refresh=False)
    assert _raw(empty) == before


def _raw(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "select f.adsh, f.cik, f.name, f.sic, f.fye, f.form, f.period, f.filed, f.accepted,"
        " f.nciks, n.tag, n.ddate, n.qtrs, n.value from raw.filing f"
        " left join raw.num n using (filing_id) order by f.adsh, n.tag, n.ddate, n.qtrs"
    ).fetchall()


def test_blanked_columns() -> None:
    header = "adsh\tbaph\tein\tfootnote\tname"
    assert (
        blank_columns(f"{header}\nA\t1\t2\t3\tN\n".encode()) == f"{header}\nA\t\t\t\tN\n".encode()
    )


def test_golden_vector() -> None:
    digest = golden_digest(878927)
    assert digest.startswith("32548a23a8b2904e")
    assert int(digest[16:24], 16) == 0xD8360310
    assert golden_position(digest, 61) == 9


def test_quarter_range() -> None:
    assert quarter_range("2010q3:2011q2") == ["2010q3", "2010q4", "2011q1", "2011q2"]
    assert len(quarter_range("2011q1:2026q3")) == 63
    for text in ("2011q1", "2011q5:2012q1", "2012q1:2011q1"):
        with pytest.raises(UsageError):
            quarter_range(text)


def test_files_are_committed_in_the_stated_form() -> None:
    for path in FIXTURES.glob("*/*.txt"):
        assert b"\r" not in path.read_bytes()
