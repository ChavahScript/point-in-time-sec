"""`fetch fsds --range --load --delete`: the views follow the loads, also when a load fails (DM-5).

No request is sent: the download and the load are replaced.
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import pytest

from asfiled import fsds, http, load
from asfiled.config import AsFiledError, Config

pytestmark = pytest.mark.m2_1


@pytest.fixture
def calls(tmp_path: Path, monkeypatch) -> list[str]:
    """2026q1 loads, 2026q2 is refused as a reposted file; what happened, in order."""
    done: list[str] = []

    def fetch(client, config, quarter, keep):
        fsds.zip_path(config, quarter).parent.mkdir(parents=True, exist_ok=True)
        fsds.zip_path(config, quarter).write_bytes(b"zip")
        done.append(f"fetch {quarter}")
        return http.Download(fsds.url_of(quarter), "0" * 64, 3, dt.datetime(2026, 12, 1))

    def load_quarter(config, quarter, *, replace=False, refresh=True):
        if quarter == "2026q2":
            raise AsFiledError("2026q2 was reposted")
        done.append(f"load {quarter}")
        return True

    monkeypatch.setattr(fsds, "fetch", fetch)
    monkeypatch.setattr(fsds, "_loaded_quarters", lambda config: set())
    monkeypatch.setattr(load, "load_quarter", load_quarter)
    monkeypatch.setattr(load, "refresh", lambda config: done.append("refresh"))
    monkeypatch.setattr(http.Client, "from_config", classmethod(lambda cls, config: cls("a b")))
    return done


def run(tmp_path: Path, quarters: str) -> None:
    config = Config(dsn="", test_dsn="", data_dir=tmp_path, user_agent="a b")
    args = argparse.Namespace(
        quarter=None, quarter_range=quarters, load=True, delete=True, keep=False
    )
    fsds.run_fetch(args, config)


def test_a_range_refreshes_once_at_the_end(tmp_path: Path, calls: list[str]) -> None:
    run(tmp_path, "2025q4:2026q1")
    assert calls == ["fetch 2025q4", "load 2025q4", "fetch 2026q1", "load 2026q1", "refresh"]


def test_a_failed_load_still_refreshes_what_was_loaded(tmp_path: Path, calls: list[str]) -> None:
    with pytest.raises(AsFiledError, match="reposted"):
        run(tmp_path, "2026q1:2026q3")
    assert calls == ["fetch 2026q1", "load 2026q1", "fetch 2026q2", "refresh"]
