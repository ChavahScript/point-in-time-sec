"""Client and downloader against a local server (SPEC 14)."""

from __future__ import annotations

import gzip
import hashlib
import http.server
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from asfiled import http as client_module
from asfiled.cli import main
from asfiled.config import NetworkRefused, UsageError
from asfiled.http import Client, check_free_space, check_url, check_waiting

pytestmark = pytest.mark.m2_1
Reply = Callable[[http.server.BaseHTTPRequestHandler, int], None]


class Server:
    """Answers with a list of replies; the last one repeats."""

    def __init__(self) -> None:
        self.replies: list[Reply] = []
        self.starts: list[float] = []
        self.headers: list[dict[str, str]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                number = len(outer.starts)
                outer.starts.append(time.monotonic())
                outer.headers.append(dict(self.headers.items()))
                outer.replies[min(number, len(outer.replies) - 1)](self, number)

            def log_message(self, *args: object) -> None:
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.http.server_port}"
        self.url = f"http://{self.host}/file.zip"
        self.thread = threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()


def ok(body: bytes, **headers: str) -> Reply:
    def reply(handler: http.server.BaseHTTPRequestHandler, number: int) -> None:
        handler.send_response(200)
        for name, value in headers.items():
            handler.send_header(name.replace("_", "-"), value)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    return reply


def short(body: bytes) -> Reply:
    def reply(handler: http.server.BaseHTTPRequestHandler, number: int) -> None:
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body[: len(body) // 2])

    return reply


def status(code: int, **headers: str) -> Reply:
    def reply(handler: http.server.BaseHTTPRequestHandler, number: int) -> None:
        handler.send_response(code)
        for name, value in headers.items():
            handler.send_header(name.replace("_", "-"), value)
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    return reply


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    fake = Server()
    monkeypatch.setattr(client_module, "ALLOWED_HOSTS", client_module.ALLOWED_HOSTS | {fake.host})
    yield fake
    fake.stop()


def quick() -> Client:
    return Client("Test contact@test.invalid", backoff_base=0.01)


def test_gap_between_starts(server: Server) -> None:
    server.replies = [ok(b"x")]
    client = quick()
    before, after = [], []
    for _ in range(5):
        before.append(time.monotonic())
        client.get(server.url)
        after.append(time.monotonic())
    assert len(server.starts) == 5
    assert all(after[i + 1] - before[i] >= 0.5 for i in range(4))
    assert after[-1] - before[0] >= 4 * 0.5


def test_retry_after_is_honoured(server: Server, tmp_path: Path) -> None:
    server.replies = [status(429, Retry_After="2"), ok(b"data")]
    result = quick().download(server.url, tmp_path / "file.zip")
    assert len(server.starts) == 2
    assert server.starts[1] - server.starts[0] >= 2
    assert (tmp_path / "file.zip").read_bytes() == b"data"
    assert result.sha256 == hashlib.sha256(b"data").hexdigest()
    assert result.bytes == 4


def test_six_requests_then_exit_3(server: Server, tmp_path: Path) -> None:
    server.replies = [status(503)]
    with pytest.raises(NetworkRefused) as caught:
        quick().download(server.url, tmp_path / "file.zip")
    assert caught.value.code == 3
    assert len(server.starts) == 6
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("code", [400, 401, 403, 404, 302])
def test_no_retry(server: Server, code: int) -> None:
    server.replies = [status(code, Location="http://127.0.0.1:1/elsewhere")]
    with pytest.raises(NetworkRefused) as caught:
        quick().get(server.url)
    assert len(server.starts) == 1
    if code == 403:
        assert "User-Agent" in str(caught.value)
        assert "10 minutes" in str(caught.value)


def test_cut_body_leaves_nothing_and_second_run_works(server: Server, tmp_path: Path) -> None:
    server.replies = [short(b"0123456789")] * 6 + [ok(b"0123456789")]
    with pytest.raises(NetworkRefused):
        quick().download(server.url, tmp_path / "file.zip")
    assert list(tmp_path.iterdir()) == []
    quick().download(server.url, tmp_path / "file.zip")
    assert (tmp_path / "file.zip").read_bytes() == b"0123456789"


def test_existing_file_stays_when_a_download_fails(server: Server, tmp_path: Path) -> None:
    (tmp_path / "file.zip").write_bytes(b"old")
    server.replies = [status(404)]
    with pytest.raises(NetworkRefused):
        quick().download(server.url, tmp_path / "file.zip")
    assert (tmp_path / "file.zip").read_bytes() == b"old"


def test_gzip_json(server: Server) -> None:
    server.replies = [ok(gzip.compress(b'{"a": 1.10}'), Content_Encoding="gzip")]
    assert str(quick().get_json(server.url)["a"]) == "1.10"
    assert server.headers[0]["Accept-Encoding"] == "gzip, deflate"
    assert server.headers[0]["User-Agent"] == "Test contact@test.invalid"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/files/x.zip",
        "https://www.sec.gov.example.com/Archives/edgar/data/1/",
        "https://user@www.sec.gov/Archives/edgar/data/1/",
        "http://www.sec.gov/Archives/edgar/data/1/",
        "https://www.sec.gov/cgi-bin/browse-edgar",
        "https://www.sec.gov/Archives/edgar/data/../../../cgi-bin/x",
        "https://www.sec.gov/Archives/edgar/data/%2e%2e/x",
        "https://www.sec.gov/Archives//cgi-bin/x",
        "https://data.sec.gov/api/xbrl/frames/us-gaap/Revenues/USD/CY2019Q1.json",
        "https://www.sec.gov/Archives/edgar/data/1/?x=1",
    ],
)
def test_refused_before_sending(url: str) -> None:
    with pytest.raises(NetworkRefused, match="refused before sending"):
        check_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.sec.gov/files/dera/data/financial-statement-data-sets/2009q2.zip",
        "https://www.sec.gov/Archives/edgar/daily-index/2025/QTR4/index.json",
        "https://data.sec.gov/submissions/CIK0000789019.json",
        "https://data.sec.gov/submissions/CIK0000789019-submissions-001.json",
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000789019.json",
    ],
)
def test_allowed(url: str) -> None:
    check_url(url)


def test_second_process_is_refused(server: Server, tmp_path: Path) -> None:
    server.replies = [ok(b"x")]
    first = Client("T t@test.invalid", lock_path=tmp_path / "lock")
    first.get(server.url)
    second = Client("T t@test.invalid", lock_path=tmp_path / "lock")
    with pytest.raises(NetworkRefused, match="another process"):
        second.get(server.url)
    first.close()
    second.get(server.url)
    second.close()
    assert len(server.starts) == 2


def test_disk_and_waiting_zip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    usage = type("Usage", (), {"free": 2 * 10**9})
    monkeypatch.setattr(client_module.shutil, "disk_usage", lambda path: usage)
    with pytest.raises(NetworkRefused, match="DL-6"):
        check_free_space(tmp_path)
    (tmp_path / "2011q1.zip").write_bytes(b"")
    with pytest.raises(UsageError, match="DL-7"):
        check_waiting(tmp_path, "2011q2.zip", keep=False)
    check_waiting(tmp_path, "2011q2.zip", keep=True)
    check_waiting(tmp_path, "2011q1.zip", keep=False)


@pytest.mark.parametrize("agent", [None, "", "Your Name your.address@example.com"])
def test_fetch_needs_a_contact(
    agent: str | None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    if agent is None:
        monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    else:
        monkeypatch.setenv("SEC_USER_AGENT", agent)
    for command in (["fetch", "fsds", "2009q2"], ["fetch", "days"]):
        assert main(command) == 2
        assert "SEC_USER_AGENT" in capsys.readouterr().err
