"""Scaffold, HTTP client and loader: SF-T1 to SF-T8, HT-T1 to HT-T9, LD-T1 to LD-T11."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import tomllib
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
import spec_support as s
from spec_support import FIXTURES, ROOT, D

pytestmark = pytest.mark.m2_1

REAL = FIXTURES / "fsds_2009q2"
NOT_BUILT = "not built yet: needs SEC_USER_AGENT"
real_fixture = [
    pytest.mark.needs_sec_fixture,
    pytest.mark.skipif(not REAL.exists(), reason=NOT_BUILT),
]
A, B = "0000000901-20-000001", "0000000902-20-000001"


def run_main(*argv: str) -> int:
    from asfiled.cli import main

    return main(list(argv))


# Scaffold


def catalogue(dsn: str) -> list[tuple]:
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            "select n.nspname, c.relname, c.relkind::text, c.oid from pg_class c"
            " join pg_namespace n on n.oid = c.relnamespace"
            " where n.nspname in ('ref', 'raw', 'core', 'report') order by 1, 2"
        ).fetchall()


def test_sf_t1_migrate_twice(scratch) -> None:
    assert run_main("db", "migrate", "--test") == 0
    with psycopg.connect(scratch.dsn) as conn:
        found = {row[0] for row in conn.execute("select nspname from pg_namespace").fetchall()}
        rows = conn.execute("select count(*) from ref.item_tag").fetchone()
    assert {"ref", "raw", "core", "report"} <= found
    before = catalogue(scratch.dsn)
    assert run_main("db", "migrate", "--test") == 0
    assert catalogue(scratch.dsn) == before
    with psycopg.connect(scratch.dsn) as conn:
        assert conn.execute("select count(*) from ref.item_tag").fetchone() == rows


def test_sf_t2_no_column_that_leaks(db) -> None:
    """DM-1, tables and views, materialized views included."""
    rows = db.execute(
        "select n.nspname, c.relname, a.attname from pg_attribute a"
        " join pg_class c on c.oid = a.attrelid join pg_namespace n on n.oid = c.relnamespace"
        " where n.nspname in ('raw', 'core') and c.relkind in ('r', 'v', 'm', 'p')"
        " and a.attname in ('prevrpt', 'fy', 'fp')"
    ).fetchall()
    assert rows == []
    assert (
        db.execute(
            "select count(*) from information_schema.columns where table_schema in ('raw', 'core')"
            " and column_name in ('prevrpt', 'fy', 'fp')"
        ).fetchone()[0]
        == 0
    )


@pytest.mark.parametrize("agent", [None, "", "Your Name your.address@example.com"])
def test_sf_t3_fetch_without_a_contact(agent, monkeypatch, capsys) -> None:
    import urllib.request

    def never(*args: object, **kwargs: object) -> None:
        raise AssertionError("a request was sent")

    monkeypatch.setattr(urllib.request, "urlopen", never)
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", never)
    if agent is None:
        monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    else:
        monkeypatch.setenv("SEC_USER_AGENT", agent)
    assert run_main("fetch", "fsds", "2009q2") == 2
    text = capsys.readouterr()
    assert "SEC_USER_AGENT" in text.out + text.err
    assert ".env" in text.out + text.err


def test_sf_t4_wrong_test_database() -> None:
    env = os.environ | {"ASFILED_TEST_DSN": "host=/tmp port=5433 dbname=asfiled user=asfiled"}
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/spec/test_scaffold.py"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode not in (0, 5)
    assert "_test" in done.stdout + done.stderr


def test_sf_t5_items(db) -> None:
    expected_items = {item: (kind, clock) for item, (kind, clock, _) in s.ITEMS.items()}
    expected_tags = {(item, rank, tag) for tag, (item, rank) in s.ITEM_TAGS.items()}
    assert (len(expected_items), len(expected_tags)) == (12, 22)
    items = db.execute("select item, kind, clock from ref.item").fetchall()
    assert {row[0]: (row[1], row[2]) for row in items} == expected_items
    tags = db.execute("select item, rank, tag from ref.item_tag").fetchall()
    assert set(tags) == expected_tags
    text = (ROOT / "reference" / "items.csv").read_text(encoding="utf-8")
    assert all(re.search(rf"\b{tag}\b", text) for tag in s.ITEM_TAGS)


def test_it_2_a_tag_belongs_to_one_item(db) -> None:
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("insert into ref.item_tag values ('capex', 9, 'Revenues')")


def test_sf_t6_pyproject() -> None:
    path = ROOT / "pyproject.toml"
    text = path.read_text(encoding="utf-8")
    data = tomllib.loads(text)
    assert "authors" not in data["project"]
    assert "maintainers" not in data["project"]
    assert data["project"]["requires-python"] == ">=3.13,<3.14"
    assert "asfiled" in data["project"]["scripts"]
    assert "@" not in re.sub(r'^\s*"[^"]*[<>=][^"]*",?\s*$', "", text, flags=re.MULTILINE)


@pytest.mark.needs_sec_fixture
def test_sf_t7_closed_days() -> None:
    path = ROOT / "reference" / "edgar_closed_days.csv"
    if not path.exists():
        pytest.skip(NOT_BUILT)
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    days = [D(row["day"]) for row in rows]
    assert len(days) == len(set(days))
    assert all(day.isoweekday() <= 5 for day in days)
    assert all(row["source"].strip() for row in rows)
    closed = (
        "2012-12-24 2018-12-05 2018-12-24 2021-12-31 2024-12-24 2025-01-09 2025-12-24 2025-12-26"
    )
    assert {D(day) for day in closed.split()} <= set(days)
    assert not {D(day) for day in ["2012-10-29", "2012-10-30", "2021-01-20"]} & set(days)
    year_2026 = (
        "2026-01-01 2026-01-19 2026-02-16 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-10-12"
        " 2026-11-11 2026-11-26 2026-12-25"
    )
    year_2027 = (
        "2027-01-01 2027-01-18 2027-02-15 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-10-11"
        " 2027-11-11 2027-11-25 2027-12-24 2027-12-31"
    )
    assert {D(day) for day in f"{year_2026} {year_2027}".split()} <= set(days)


NO_NETWORK = """
import socket, sys
def refuse(self, address, *rest):
    raise RuntimeError("NETWORK USED: " + repr(address))
socket.socket.connect = refuse
socket.socket.connect_ex = refuse
"""


def without_network(code: str, dsn: str, **extra: str) -> subprocess.CompletedProcess:
    """Run Python code without SEC_USER_AGENT and with every Python socket closed (libpq is C)."""
    env = {k: v for k, v in os.environ.items() if k != "SEC_USER_AGENT"}
    env |= {"ASFILED_TEST_DSN": dsn, "ASFILED_DSN": dsn} | extra
    return subprocess.run(
        [sys.executable, "-c", NO_NETWORK + code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_sf_t8_migrate_and_load_without_env(scratch) -> None:
    folders = [str(FIXTURES / name) for name in s.TOY_FIXTURES]
    code = f"""
from asfiled.cli import main
assert main(["db", "migrate", "--test"]) == 0
assert main(["load", "fixture", *{folders!r}, "--test"]) == 0
"""
    done = without_network(code, scratch.dsn)
    assert done.returncode == 0, done.stdout + done.stderr
    with psycopg.connect(scratch.dsn) as conn:
        assert conn.execute("select count(distinct cik) from raw.filing").fetchone()[0] == 8


@pytest.mark.slow
def test_sf_t8_core_tests_without_env(scratch) -> None:
    code = """
from asfiled.cli import main
assert main(["db", "migrate", "--test"]) == 0
import pytest
sys.exit(pytest.main(["-q", "-x", "--hypothesis-profile=ci", "-p", "no:cacheprovider",
    "-m", "(m2_3 or m2_4 or m2_5 or m2_6) and not needs_sec_fixture"]))
"""
    done = without_network(code, scratch.dsn, PYTEST_ADDOPTS="")
    assert "NETWORK USED" not in done.stdout + done.stderr
    assert done.returncode in (0, 5), done.stdout[-4000:] + done.stderr[-2000:]


def test_en_3_example_file_holds_four_quoted_lines() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    assert lines == [
        'SEC_USER_AGENT="Your Name your.address@example.com"',
        'ASFILED_DSN="host=/tmp port=5433 dbname=asfiled user=asfiled"',
        'ASFILED_TEST_DSN="host=/tmp port=5433 dbname=asfiled_test user=asfiled"',
        'ASFILED_DATA_DIR="data"',
    ]


# HTTP client, against a server on 127.0.0.1


Reply = Callable[[http.server.BaseHTTPRequestHandler], None]


class FakeServer:
    """Answers request number n with reply number n; the last reply repeats."""

    def __init__(self) -> None:
        self.replies: list[Reply] = []
        self.starts: list[float] = []
        self.paths: list[str] = []
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                fake.starts.append(time.monotonic())
                fake.paths.append(self.path)
                fake.replies[min(len(fake.starts), len(fake.replies)) - 1](self)

            def log_message(self, *args: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server.server_port}"
        self.url = f"http://{self.host}/file.zip"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def answer(code: int = 200, body: bytes = b"", length: int | None = None, **headers: str) -> Reply:
    def reply(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(code)
        for name, value in headers.items():
            handler.send_header(name.replace("_", "-"), value)
        handler.send_header("Content-Length", str(len(body) if length is None else length))
        handler.end_headers()
        handler.wfile.write(body)
        handler.close_connection = True

    return reply


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeServer]:
    from asfiled import http as module

    fake = FakeServer()
    monkeypatch.setattr(module, "ALLOWED_HOSTS", module.ALLOWED_HOSTS | {fake.host})
    yield fake
    fake.stop()


def client(**options):
    from asfiled.http import Client

    return Client("Test contact@test.invalid", **({"backoff_base": 0.01} | options))


def test_ht_t1_gap_between_starts(server) -> None:
    """Request i starts between before[i] and after[i], so a busy machine cannot hide a gap."""
    server.replies = [answer(body=b"x")]
    one = client()
    before, after = [], []
    for _ in range(5):
        before.append(time.monotonic())
        one.get(server.url)
        after.append(time.monotonic())
    assert len(server.starts) == 5
    assert all(after[i + 1] - before[i] >= 0.5 for i in range(4))
    assert after[-1] - before[0] >= 4 * 0.5


def test_ht_t2_retry_after(server, tmp_path: Path) -> None:
    server.replies = [answer(429, Retry_After="2"), answer(body=b"content")]
    client().download(server.url, tmp_path / "file.zip")
    assert len(server.starts) == 2
    assert server.starts[1] - server.starts[0] >= 2.0
    assert (tmp_path / "file.zip").read_bytes() == b"content"


def test_ht_t3_always_503(server, tmp_path: Path) -> None:
    from asfiled.config import AsFiledError

    server.replies = [answer(503)]
    with pytest.raises(AsFiledError) as caught:
        client().download(server.url, tmp_path / "file.zip")
    assert caught.value.code == 3
    assert len(server.starts) == 6
    assert list(tmp_path.iterdir()) == []


def test_ht_t4_403_stops_at_once(server, tmp_path: Path) -> None:
    from asfiled.config import AsFiledError

    server.replies = [answer(403)]
    with pytest.raises(AsFiledError) as caught:
        client().download(server.url, tmp_path / "file.zip")
    assert caught.value.code == 3
    assert len(server.starts) == 1
    message = str(caught.value)
    assert "User-Agent" in message
    assert "block" in message.lower()
    assert "10 minutes" in message


@pytest.mark.parametrize("code", [400, 401, 404])
def test_dl_3_no_retry(server, code: int) -> None:
    from asfiled.config import AsFiledError

    server.replies = [answer(code)]
    with pytest.raises(AsFiledError):
        client().get(server.url)
    assert len(server.starts) == 1


def test_ht_t5_connection_closed_half_way(server, tmp_path: Path) -> None:
    from asfiled.config import AsFiledError

    body = b"0123456789" * 1000
    server.replies = [answer(body=body[:5000], length=len(body))] * 6 + [answer(body=body)]
    with pytest.raises(AsFiledError):
        client().download(server.url, tmp_path / "file.zip")
    assert [p for p in tmp_path.iterdir() if p.suffix != ".part"] == []
    client().download(server.url, tmp_path / "file.zip")
    assert (tmp_path / "file.zip").read_bytes() == body


def test_ht_t6_shorter_than_content_length(server, tmp_path: Path) -> None:
    from asfiled.config import AsFiledError

    server.replies = [answer(body=b"12345", length=6)]
    with pytest.raises(AsFiledError):
        client().download(server.url, tmp_path / "file.zip")
    assert not (tmp_path / "file.zip").exists()


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/file.zip",
        "https://www.sec.gov.example.com/files/x.zip",
        "https://sec.gov/files/x.zip",
        "https://efts.sec.gov/files/x.zip",
    ],
)
def test_ht_t7_other_host(server, url: str, monkeypatch) -> None:
    import socket

    from asfiled.config import AsFiledError

    def never(*args: object, **kwargs: object) -> None:
        raise AssertionError("a request was sent")

    monkeypatch.setattr(socket, "create_connection", never)
    with pytest.raises(AsFiledError):
        client().get(url)


@pytest.mark.needs_sec_fixture
def test_ht_t8_recorded_listings() -> None:
    from asfiled import days

    folder = FIXTURES / "daily_index"
    quarters = [(2021, 4), (2025, 4)]
    paths = {q: folder / f"{q[0]}_QTR{q[1]}.json" for q in quarters}
    if not all(path.exists() for path in paths.values()):
        pytest.skip(NOT_BUILT)
    listings = {q: json.loads(p.read_text(encoding="utf-8")) for q, p in paths.items()}
    future = [{"day": "2026-01-01", "reason": "New Year's Day", "source": "future file"}]
    expected = (
        "2021-10-11 2021-11-11 2021-11-25 2021-12-24 2021-12-31"
        " 2025-10-13 2025-11-11 2025-11-27 2025-12-24 2025-12-25 2025-12-26 2026-01-01"
    )
    rows = days.closed_days(listings, future)
    assert [row[0] for row in rows] == [D(day) for day in expected.split()]
    assert [row[0] for row in days.closed_days(listings, [])] == [
        D(day) for day in expected.split()[:-1]
    ]


def test_ht_t8_synthetic_listing() -> None:
    """2030 Q1, invented: days after the last listed file come from the future file only."""
    from asfiled import days

    text = (FIXTURES / "daily_index" / "synthetic_2030_QTR1.json").read_text(encoding="utf-8")
    listing = json.loads(text)
    listed = {D(f"{m[:4]}-{m[4:6]}-{m[6:]}") for m in re.findall(r"form\.(\d{8})\.idx", text)}
    future_day = max(listed) + dt.timedelta(days=30)
    while future_day.isoweekday() > 5:
        future_day += dt.timedelta(days=1)
    expected = {
        day
        for i in range((max(listed) - D("2030-01-01")).days + 1)
        if (day := D("2030-01-01") + dt.timedelta(days=i)).isoweekday() <= 5 and day not in listed
    }
    assert expected
    future = [{"day": future_day.isoformat(), "reason": "r", "source": "s"}]
    rows = days.closed_days({(2030, 1): listing}, future)
    assert {row[0] for row in rows} == expected | {future_day}


def test_ht_t9_free_disk(server, tmp_path: Path, monkeypatch) -> None:
    import shutil

    from asfiled import fsds
    from asfiled.config import AsFiledError, load_config

    monkeypatch.setenv("ASFILED_DATA_DIR", str(tmp_path))
    server.replies = [answer(body=b"x")]
    monkeypatch.setattr(fsds, "BASE_URL", f"http://{server.host}")
    monkeypatch.setattr(fsds, "MANIFEST", tmp_path / "fsds.csv")
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda path: usage._replace(free=2 * 10**9))
    with pytest.raises(AsFiledError, match=r".+"):
        fsds.fetch(client(), load_config(), "2011q1", False)
    assert server.starts == []
    assert not list(tmp_path.rglob("*.zip*"))


def test_ht_t9_second_zip(server, tmp_path: Path, monkeypatch) -> None:
    from asfiled import fsds
    from asfiled.config import AsFiledError, load_config

    monkeypatch.setenv("ASFILED_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(fsds, "BASE_URL", f"http://{server.host}")
    monkeypatch.setattr(fsds, "MANIFEST", tmp_path / "fsds.csv")
    server.replies = [answer(body=b"x")]
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "2011q1.zip").write_bytes(b"waiting")
    with pytest.raises(AsFiledError, match=r".+"):
        fsds.fetch(client(), load_config(), "2011q2", False)
    assert server.starts == []
    fsds.fetch(client(), load_config(), "2011q2", True)
    assert len(server.starts) == 1


def test_ht_t9_forbidden_path(monkeypatch) -> None:
    import socket

    from asfiled.config import AsFiledError

    def never(*args: object, **kwargs: object) -> None:
        raise AssertionError("a request was sent")

    monkeypatch.setattr(socket, "create_connection", never)
    with pytest.raises(AsFiledError, match=r".+"):
        client().get("https://www.sec.gov/cgi-bin/browse-edgar")


# Loader


@pytest.fixture
def empty(db: psycopg.Connection) -> psycopg.Connection:
    s.empty(db)
    return db


def rows_in_raw(db: psycopg.Connection) -> tuple:
    return db.execute(
        "select (select count(*) from raw.batch), (select count(*) from raw.filing),"
        " (select count(*) from raw.num)"
    ).fetchone()


SUB_REASONS = ("form", "not_us", "no_sic", "financial", "already_loaded")
NUM_REASONS = (
    "filing_not_kept",
    "tag_not_in_list",
    "not_us_gaap",
    "not_usd",
    "segments",
    "coreg",
    "blank_value",
    "long_duration",
)


def stored_counts(db: psycopg.Connection) -> dict:
    return db.execute("select counts from raw.batch").fetchone()[0]


class TestRealFixture:
    pytestmark = real_fixture

    def test_ld_t1_counts(self, empty) -> None:
        from asfiled import load

        counts = load.load_folder(empty, REAL).counts
        assert (counts.sub_read, counts.sub_kept) == (22, 19)
        assert (counts.num_read, counts.num_kept) == (3999, 405)
        rejected = dict.fromkeys(SUB_REASONS, 0) | dict(counts.sub_rejected)
        assert rejected == dict.fromkeys(SUB_REASONS, 0) | {"form": 2, "not_us": 1}
        rejected = dict.fromkeys(NUM_REASONS, 0) | dict(counts.num_rejected)
        assert rejected == dict.fromkeys(NUM_REASONS, 0) | {
            "filing_not_kept": 646,
            "tag_not_in_list": 2818,
            "not_us_gaap": 94,
            "segments": 36,
        }
        assert counts.sub_kept + sum(counts.sub_rejected.values()) == counts.sub_read
        total = counts.num_kept + sum(counts.num_rejected.values()) + counts.duplicate_same
        assert total == counts.num_read
        assert rows_in_raw(empty) == (1, 19, 405)
        assert empty.execute(
            "select accepted, accepted_precision from raw.filing where cik = 1031296"
        ).fetchone() == (dt.datetime(2009, 5, 7, 17, 17), "m")

    def test_ld_t2_twice(self, empty) -> None:
        from asfiled import load

        load.load_folder(empty, REAL)
        before = rows_in_raw(empty)
        assert not load.load_folder(empty, REAL).loaded
        assert rows_in_raw(empty) == before

    def test_ld_t3_crash_after_200_numbers(self, empty) -> None:
        from asfiled import load

        def crash(kept: int) -> None:
            if kept >= 200:
                raise RuntimeError("crash after 200 numbers")

        with pytest.raises(RuntimeError, match="crash after 200"):
            load.load_source(empty, load.FolderSource(REAL), progress=crash)
        assert rows_in_raw(empty) == (0, 0, 0)

    def test_ld_t11_empty_core(self, empty) -> None:
        from asfiled import load

        empty.execute("drop schema core cascade")
        empty.execute("create schema core")
        assert load.load_folder(empty, REAL).counts.num_kept == 405

    def test_dm_5_load_refreshes_both_views(self, empty) -> None:
        from asfiled import load

        load.load_folder(empty, REAL)
        assert empty.execute("select count(*) from core.filing_clock").fetchone()[0] == 19
        assert empty.execute("select count(*) from core.fact_version").fetchone()[0] == 399


def load_rows(db, folder: Path, subs, nums):
    from asfiled import load

    return load.load_folder(db, s.write_fsds(folder, subs, nums), refresh=False)


def test_ld_t4_reposted_file(empty, tmp_path: Path) -> None:
    from asfiled import load
    from asfiled.config import AsFiledError

    folder = s.write_fsds(tmp_path / "f", [s.sub_row(A)], [s.num_row(A)])
    old = s.zip_fsds(folder, tmp_path / "old" / "2020q2.zip")
    folder = s.write_fsds(tmp_path / "f", [s.sub_row(A)], [s.num_row(A, value="100.0001")])
    new = s.zip_fsds(folder, tmp_path / "new" / "2020q2.zip")
    load.load_zip(empty, old, refresh=False)
    before = rows_in_raw(empty)
    with pytest.raises(AsFiledError) as caught:
        load.load_zip(empty, new, refresh=False)
    for path in (old, new):
        assert hashlib.sha256(path.read_bytes()).hexdigest() in str(caught.value)
    assert rows_in_raw(empty) == before


def test_ld_t5_quotes(empty, tmp_path: Path) -> None:
    subs = [s.sub_row(A, name="PAPA JOHN'S"), s.sub_row(B, name='THE "B" COMPANY')]
    nums = [
        s.num_row(A, footnote='an opening " quote only'),
        s.num_row(A, tag="Assets", qtrs="0", footnote="'"),
        s.num_row(B, footnote='"closed"'),
    ]
    counts = load_rows(empty, tmp_path / "q", subs, nums).counts
    assert (counts.sub_kept, counts.num_kept) == (2, 3)
    assert rows_in_raw(empty)[1:] == (2, 3)
    assert empty.execute("select name from raw.filing where adsh = %s", (A,)).fetchone() == (
        "PAPA JOHN'S",
    )


def test_ld_t6_two_values(empty, tmp_path: Path) -> None:
    nums = [
        s.num_row(A, value="100"),
        s.num_row(A, value="101", version="us-gaap/2019"),
        s.num_row(A, value="100", version="us-gaap/2018"),
        s.num_row(A, tag="NetIncomeLoss", value="7"),
    ]
    result = load_rows(empty, tmp_path / "c", [s.sub_row(A)], nums)
    assert result.counts.num_rejected["two_values"] == 3
    assert (result.counts.num_kept, result.counts.balanced()) == (1, True)
    assert [key[:2] for key in result.two_values] == [(A, "Revenues")]
    assert rows_in_raw(empty) == (1, 1, 1)


def test_ld_t7_same_value_twice(empty, tmp_path: Path) -> None:
    nums = [s.num_row(A, value="100"), s.num_row(A, value="100.0000", version="us-gaap/2019")]
    counts = load_rows(empty, tmp_path / "d", [s.sub_row(A)], nums).counts
    assert (counts.num_kept, counts.duplicate_same) == (1, 1)
    assert rows_in_raw(empty) == (1, 1, 1)


NUM_FAULTS = {
    "filing_not_kept": {"adsh": "0000000999-20-000001"},
    "tag_not_in_list": {"tag": "SalesRevenueGoodsNet"},
    "not_us_gaap": {"version": A},
    "not_usd": {"uom": "shares"},
    "segments": {"segments": "BusinessSegments=A;"},
    "coreg": {"coreg": "SUBSIDIARY"},
    "blank_value": {"value": ""},
    "long_duration": {"qtrs": "5"},
}


@pytest.mark.parametrize("reason", NUM_REASONS)
def test_ld_t8_one_fault(empty, tmp_path: Path, reason: str) -> None:
    nums = [s.num_row(A), s.num_row(A) | NUM_FAULTS[reason]]
    counts = load_rows(empty, tmp_path / "n", [s.sub_row(A)], nums).counts
    assert {k: v for k, v in counts.num_rejected.items() if v} == {reason: 1}
    assert counts.num_kept == 1


@pytest.mark.parametrize("position", range(len(NUM_REASONS)))
def test_ld_t8_the_first_failing_rule_counts(empty, tmp_path: Path, position: int) -> None:
    row = s.num_row(A)
    for reason in NUM_REASONS[position:]:
        row |= NUM_FAULTS[reason]
    counts = load_rows(empty, tmp_path / "n", [s.sub_row(A)], [row]).counts
    assert {k: v for k, v in counts.num_rejected.items() if v} == {NUM_REASONS[position]: 1}


SUB_FAULTS = {
    "form": {"form": "8-K"},
    "not_us": {"countryba": "CA"},
    "no_sic": {"sic": ""},
    "financial": {"sic": "6022"},
}


@pytest.mark.parametrize("position", range(4))
def test_ld_2_the_first_failing_rule_of_a_filing(empty, tmp_path: Path, position: int) -> None:
    reasons = SUB_REASONS[:4]
    row = s.sub_row(A)
    for reason in reversed(reasons[position:]):
        # no_sic and financial exclude each other; the empty code stays.
        if not (reason == "financial" and position < 3):
            row |= SUB_FAULTS[reason]
    counts = load_rows(empty, tmp_path / "s", [row], [s.num_row(A)]).counts
    assert {k: v for k, v in counts.sub_rejected.items() if v} == {reasons[position]: 1}
    assert dict(counts.num_rejected) == {"filing_not_kept": 1}


@pytest.mark.parametrize(
    ("sic", "kept"), [("5999", 1), ("6000", 0), ("6799", 0), ("6800", 1), ("100", 1)]
)
def test_ld_2_financial_range(empty, tmp_path: Path, sic: str, kept: int) -> None:
    counts = load_rows(empty, tmp_path / "s", [s.sub_row(A, sic=sic)], []).counts
    assert counts.sub_kept == kept


@pytest.mark.parametrize(
    "form", ["10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "10-KT/A", "10-QT/A"]
)
def test_ld_2_eight_forms(empty, tmp_path: Path, form: str) -> None:
    assert load_rows(empty, tmp_path / "s", [s.sub_row(A, form=form)], []).counts.sub_kept == 1


@pytest.mark.parametrize("form", ["8-K", "6-K", "20-F", "10-K405", "S-1", "10-QSB"])
def test_ld_2_other_forms(empty, tmp_path: Path, form: str) -> None:
    assert load_rows(empty, tmp_path / "s", [s.sub_row(A, form=form)], []).counts.sub_kept == 0


def test_ld_t9_exact_value(empty, tmp_path: Path) -> None:
    load_rows(
        empty,
        tmp_path / "v",
        [s.sub_row(A)],
        [s.num_row(A, value="12345678901234567890.1234")],
    )
    assert empty.execute("select value from raw.num").fetchone()[0] == Decimal(
        "12345678901234567890.1234"
    )


def test_ld_t10_filing_already_loaded_from_the_api(empty, tmp_path: Path, capsys) -> None:
    from asfiled import load

    s.insert(
        empty,
        [
            s.doc(
                A,
                901,
                "10-Q",
                "2020-03-31",
                "2020-05-08 16:05:07",
                (s.REVENUES, "2020-03-31", 1, 100),
                ("Assets", "2020-03-31", 0, 7),
            )
        ],
    )
    empty.execute("update raw.batch set source = 'companyfacts'")
    result = load_rows(
        empty,
        tmp_path / "x",
        [s.sub_row(A)],
        [s.num_row(A, value="101"), s.num_row(A, tag="Assets", qtrs="0", value="7")],
    )
    assert {k: v for k, v in result.counts.sub_rejected.items() if v} == {"already_loaded": 1}
    values = empty.execute("select tag, value from raw.num order by tag").fetchall()
    assert values == [("Assets", 7), ("Revenues", 100)]
    load.print_result("x", result)
    text = capsys.readouterr().out
    assert "100" in text
    assert "101" in text


def test_dm_2_no_update_or_delete_of_raw_rows() -> None:
    """Only the documented --replace path deletes raw rows; nothing updates them."""
    for path in [*(ROOT / "src").rglob("*.py"), *(ROOT / "sql").rglob("*.sql")]:
        if "core" in path.parts:
            continue
        text = path.read_text(encoding="utf-8").lower()
        assert not re.search(r"update\s+raw\.(filing|num)\b", text), path
        if path.name != "load.py":
            assert not re.search(r"delete\s+from\s+raw\.(filing|num)\b", text), path
