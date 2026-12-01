"""Run records and the commit of the code (MEASUREMENT 1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from asfiled import report_basic

pytestmark = pytest.mark.m2_2


@pytest.fixture
def root(monkeypatch, tmp_path: Path) -> Path:
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "old.csv").write_text("a\n1\n", encoding="utf-8")
    monkeypatch.setattr(report_basic, "ROOT", tmp_path)
    monkeypatch.setattr(report_basic, "RUNS", tmp_path / "reports" / "runs.csv")
    monkeypatch.setattr(report_basic, "git_commit", lambda: "0" * 40)
    return tmp_path


def test_a_written_table_is_noted(root: Path) -> None:
    with report_basic.track_runs("asfiled check counts"):
        report_basic.write_csv(root / "reports" / "new.csv", ("a",), [(1,), (2,)])
    (line,) = report_basic.read_csv(report_basic.RUNS)
    assert (line["file"], line["command"]) == ("reports/new.csv", "asfiled check counts")
    assert (line["rows"], line["commit"]) == ("2", "0" * 40)


def test_a_command_that_writes_nothing_is_not_noted(root: Path) -> None:
    with report_basic.track_runs("asfiled db status"):
        pass
    assert not report_basic.RUNS.exists()


def test_the_last_run_replaces_the_one_before(root: Path) -> None:
    for command, rows in (("first", [(1,)]), ("second", [(1,), (2,), (3,)])):
        with report_basic.track_runs(command):
            report_basic.write_csv(root / "reports" / "new.csv", ("a",), rows)
    (line,) = report_basic.read_csv(report_basic.RUNS)
    assert (line["command"], line["rows"]) == ("second", "3")


def test_a_failed_command_is_not_noted(root: Path) -> None:
    def fail() -> None:
        with report_basic.track_runs("asfiled lock"):
            report_basic.write_csv(root / "reports" / "new.csv", ("a",), [(1,)])
            raise ValueError("stop")

    with pytest.raises(ValueError, match="stop"):
        fail()
    assert not report_basic.RUNS.exists()
