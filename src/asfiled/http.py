"""HTTP client for SEC (SPEC 14): one request at a time, a gap between starts, bounded retries.

`Client.get` returns a body, `Client.download` streams a file. Both fail with `NetworkRefused`
(exit code 3) and leave no file behind.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import fcntl
import hashlib
import http.client
import json
import os
import random
import re
import shutil
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from asfiled.config import Config, NetworkRefused, UsageError, require_user_agent

ALLOWED_HOSTS = frozenset({"www.sec.gov", "data.sec.gov"})
ALLOWED_PATHS = {
    "www.sec.gov": (
        "/files/dera/data/financial-statement-data-sets/",
        "/Archives/edgar/daily-index/",
        "/Archives/edgar/data/",
    ),
    "data.sec.gov": (
        "/submissions/",
        "/api/xbrl/companyfacts/",
        "/api/xbrl/companyconcept/",
    ),
}
MIN_GAP = 0.5
RETRIES = 5
BACKOFF_BASE = 2.0
BACKOFF_CAP = 60.0
MAX_RETRY_AFTER = 900.0
TIMEOUT = 60.0
CHUNK = 1 << 16
MIN_FREE_BYTES = 3 * 10**9
PATH_OK = re.compile(r"[A-Za-z0-9._/-]+")

FORBIDDEN = (
    "SEC answered 403 for {url}. Two causes are known: the User-Agent is missing or not accepted "
    "(check SEC_USER_AGENT in .env), or this address is blocked for about 10 minutes because of "
    "too many requests. Stop, wait, and do not route around it."
)


@dataclass(frozen=True)
class Download:
    """What was stored: the facts a manifest row needs."""

    url: str
    sha256: str
    bytes: int
    fetched_at: dt.datetime


class _Retry(Exception):
    """A failure that may go away: 429, 5xx, a network error, a body that was cut."""

    def __init__(self, reason: str, wait: float | None = None) -> None:
        super().__init__(reason)
        self.wait = wait


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The contact in the User-Agent must not follow a redirect to another host (DL-2)."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def check_url(url: str) -> None:
    """DL-2 and DL-8: only the two SEC hosts, https, and paths that are known to be allowed."""
    parts = urlsplit(url)
    host = parts.netloc
    if host not in ALLOWED_HOSTS:
        raise NetworkRefused(f"refused before sending: {host or url} is not a host of this project")
    if parts.path.startswith("/cgi-bin") or "/cgi-bin" in parts.path:
        raise NetworkRefused(f"refused before sending: robots.txt disallows {parts.path}")
    if host in ALLOWED_PATHS:
        clean = PATH_OK.fullmatch(parts.path) and not {"", ".", ".."} & set(
            parts.path[1:].removesuffix("/").split("/")
        )
        allowed = parts.path.startswith(ALLOWED_PATHS[host])
        if parts.scheme != "https" or parts.query or not clean or not allowed:
            raise NetworkRefused(f"refused before sending: {url} is not on the list of paths")


def check_free_space(folder: Path) -> None:
    """DL-6: at least 3 GB free."""
    free = shutil.disk_usage(folder).free
    if free < MIN_FREE_BYTES:
        raise NetworkRefused(
            f"{free / 1e9:.1f} GB free at {folder.name}/, at least {MIN_FREE_BYTES / 1e9:.0f} GB "
            "needed before a download (DL-6)"
        )


def _retry_after(value: str | None) -> float | None:
    """Seconds of a Retry-After header, which is a number or a date."""
    if not value:
        return None
    if value.strip().isdigit():
        return float(value)
    try:
        moment = email.utils.parsedate_to_datetime(value)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.UTC)
    return max(0.0, (moment - dt.datetime.now(dt.UTC)).total_seconds())


class Client:
    """One client per command. `sleep` and `rng` can be replaced in tests."""

    def __init__(
        self,
        user_agent: str,
        *,
        lock_path: Path | None = None,
        min_gap: float | None = None,
        backoff_base: float | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self._user_agent = user_agent
        self._lock_path = lock_path
        self._lock_file: Any = None
        self._min_gap = MIN_GAP if min_gap is None else max(min_gap, MIN_GAP)
        self._backoff_base = BACKOFF_BASE if backoff_base is None else backoff_base
        self._sleep = sleep
        self._rng = rng
        self._last_start: float | None = None
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self.requests = 0

    @classmethod
    def from_config(cls, config: Config) -> Client:
        """EN-1: fails before the first request if the contact is missing."""
        agent = require_user_agent(config)
        config.data_dir.mkdir(parents=True, exist_ok=True)
        return cls(agent, lock_path=config.data_dir / ".sec.lock")

    def get(self, url: str) -> bytes:
        """The decoded body of one page."""
        return self._with_retries(url, lambda: self._read_body(url))

    def get_json(self, url: str) -> Any:
        """A JSON document with exact numbers (DM-3)."""
        return json.loads(self.get(url), parse_float=Decimal)

    def download(self, url: str, path: Path) -> Download:
        """DL-5: stream to `*.part`, hash, compare the length, rename."""
        path.parent.mkdir(parents=True, exist_ok=True)
        check_free_space(path.parent)
        part = path.with_name(path.name + ".part")
        try:
            result = self._with_retries(url, lambda: self._stream(url, part))
            os.replace(part, path)
        finally:
            part.unlink(missing_ok=True)
        return result

    def _with_retries[T](self, url: str, attempt: Callable[[], T]) -> T:
        check_url(url)
        self._hold_lock()
        reason = ""
        for number in range(RETRIES + 1):
            if number:
                print(f"retry {number} of {RETRIES}: {reason}")
            try:
                return attempt()
            except _Retry as error:
                reason = str(error)
                if number < RETRIES:
                    self._back_off(number, error.wait, url)
        raise NetworkRefused(f"{url}: gave up after {RETRIES + 1} requests, last reason: {reason}")

    def _back_off(self, number: int, wait: float | None, url: str) -> None:
        delay = self._rng(0.0, min(BACKOFF_CAP, self._backoff_base * 2**number))
        if wait is not None:
            if wait > MAX_RETRY_AFTER:
                raise NetworkRefused(f"{url}: the server asks to wait {wait:.0f} s. Try later.")
            delay = max(delay, wait)
        self._sleep(delay)

    def _hold_lock(self) -> None:
        """One process at a time talks to SEC. The lock ends with the process."""
        if self._lock_path is None or self._lock_file is not None:
            return
        file = self._lock_path.open("a+")
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            file.close()
            raise NetworkRefused("another process of this project is downloading; wait") from error
        self._lock_file = file

    def close(self) -> None:
        """Release the lock."""
        if self._lock_file is not None:
            self._lock_file.close()
            self._lock_file = None

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _open(self, url: str, encodings: str) -> Any:
        """DL-1: wait for the gap, then send one request. Errors become retries or refusals."""
        if self._last_start is not None:
            left = self._last_start + self._min_gap - time.monotonic()
            if left > 0:
                time.sleep(left)
        self._last_start = time.monotonic()
        self.requests += 1
        headers = {"User-Agent": self._user_agent, "Accept-Encoding": encodings}
        try:
            return self._opener.open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT)
        except urllib.error.HTTPError as error:
            with error:
                self._raise_for_status(url, error)
            raise
        except (OSError, http.client.HTTPException) as error:
            raise _Retry(f"network error {type(error).__name__}") from error

    @staticmethod
    def _raise_for_status(url: str, error: urllib.error.HTTPError) -> None:
        if error.code == 403:
            raise NetworkRefused(FORBIDDEN.format(url=url)) from None
        if error.code == 429 or error.code >= 500:
            wait = _retry_after(error.headers.get("Retry-After"))
            raise _Retry(f"HTTP {error.code}", wait) from None
        raise NetworkRefused(f"{url}: HTTP {error.code}, not retried") from None

    def _read_body(self, url: str) -> bytes:
        with self._open(url, "gzip, deflate") as response:
            chunks = list(_chunks(response))
            encoding = (response.headers.get("Content-Encoding") or "identity").lower()
        return _decode(b"".join(chunks), encoding)

    def _stream(self, url: str, part: Path) -> Download:
        digest = hashlib.sha256()
        size = 0
        with self._open(url, "identity") as response, part.open("wb") as file:
            if (response.headers.get("Content-Encoding") or "identity").lower() != "identity":
                raise NetworkRefused(f"{url}: an encoded body was sent for a file")
            for chunk in _chunks(response):
                digest.update(chunk)
                size += len(chunk)
                file.write(chunk)
            file.flush()
            os.fsync(file.fileno())
        now = dt.datetime.now(dt.UTC).replace(microsecond=0)
        return Download(url, digest.hexdigest(), size, now)


def _chunks(response: Any) -> Any:
    """The body in pieces; a body shorter than Content-Length is an error (DL-5)."""
    expected = response.headers.get("Content-Length")
    size = 0
    try:
        while chunk := response.read(CHUNK):
            size += len(chunk)
            yield chunk
    except (OSError, http.client.HTTPException) as error:
        raise _Retry(f"network error {type(error).__name__} after {size} bytes") from error
    if expected is not None and size != int(expected):
        raise _Retry(f"{size} bytes received, {expected} announced")


def _decode(body: bytes, encoding: str) -> bytes:
    if encoding == "identity":
        return body
    if encoding not in ("gzip", "deflate"):
        raise NetworkRefused(f"unknown Content-Encoding {encoding}")
    try:
        if encoding == "gzip":
            return zlib.decompress(body, wbits=31)
        try:
            return zlib.decompress(body)
        except zlib.error:
            return zlib.decompress(body, wbits=-15)
    except zlib.error as error:
        raise _Retry("the compressed body is damaged") from error


def check_waiting(folder: Path, name: str, keep: bool) -> None:
    """DL-7: one zip at a time, unless --keep is given."""
    waiting = sorted(p.name for p in folder.glob("*.zip") if p.name != name)
    if waiting and not keep:
        raise UsageError(
            f"{', '.join(waiting)} waits in {folder.name}/. Load and delete it first, or give "
            "--keep (DL-7)."
        )
