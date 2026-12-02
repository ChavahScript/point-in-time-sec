"""Lock and score (SPEC 27)."""

from __future__ import annotations

import datetime as dt
import gzip
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from asfiled import cli, lock, panel, score, walk
from asfiled.api import Submission
from asfiled.config import ROOT, UsageError
from asfiled.report_basic import read_csv, write_csv

pytestmark = pytest.mark.m3_9
D = dt.date.fromisoformat
T = dt.datetime.fromisoformat
RULES = "# Rules\n\n- Information dates: 2026-12-10 and 2027-01-10.\n- Origins from 2014-10-10.\n"


@pytest.fixture
def row(invented_rows) -> panel.PanelRow:
    """Last known quarter 2026-09-30, target 2026-12-31."""
    (made,) = invented_rows(1, [panel.EXTRA_ORIGIN])
    assert (made.last_quarter_end, made.target_end) == (D("2026-09-30"), D("2026-12-31"))
    return made


def sub(form: str, accepted: str, items: str = "", report: str | None = None) -> Submission:
    moment = T(accepted)
    day = D(report) if report else None
    adsh = f"0000000001-26-{moment:%d%H%M}"
    return Submission(adsh, form, moment.date(), moment, day, items)


def reasons(row: panel.PanelRow, publication: str, *feed: Submission) -> list[str]:
    return [line.reason for line in lock.exclusions_of(row, feed, T(publication))]


def test_minute_before_and_after_publication(row) -> None:
    ended = replace(row, target_end=D("2026-10-31"))
    stated = "2026-12-12T15:00:00"
    early = sub("8-K", "2026-12-12T14:59:00", "2.02,9.01")
    late = sub("8-K", "2026-12-12T15:01:00", "2.02,9.01")
    assert reasons(ended, stated, early) == ["already_reported_8k"]
    assert reasons(ended, stated, late) == []
    assert reasons(ended, stated, sub("8-K", stated, "2.02")) == []


def test_other_items_are_notes(row) -> None:
    publication = "2026-12-12T15:00:00"
    note = sub("8-K", "2026-11-20T08:00:00", "7.01,9.01")
    assert reasons(row, publication, note) == ["note_701_801"]
    assert reasons(row, publication, sub("8-K", "2026-11-20T08:00:00", "8.01")) == ["note_701_801"]
    assert reasons(row, publication, sub("8-K", "2026-09-30T08:00:00", "8.01")) == []
    assert reasons(row, publication, sub("8-K", "2026-11-20T08:00:00", "5.02")) == []


def test_results_of_the_quarter_before(row) -> None:
    publication = "2026-12-12T15:00:00"
    quarter = sub("10-Q", "2026-11-04T16:05:00", report="2026-09-27")
    october = sub("8-K", "2026-10-28T16:05:00", "2.02,9.01")
    december = sub("8-K", "2026-12-09T16:05:00", "2.02")
    assert reasons(row, publication, quarter, october) == []
    assert reasons(row, publication, quarter, october, december) == ["note_202_before_end"]


def test_reported_quarters_are_excluded(row) -> None:
    ended = replace(row, target_end=D("2026-10-31"))
    publication = "2026-12-12T15:00:00"
    assert reasons(ended, publication, sub("8-K", "2026-12-03T07:00:00", "2.02")) == [
        "already_reported_8k"
    ]
    last_day = sub("8-K", "2026-10-31T07:00:00", "2.02")
    assert reasons(ended, publication, last_day) == ["note_202_before_end"]
    filing = sub("10-Q", "2026-12-11T16:30:00", report="2026-10-30")
    assert reasons(ended, publication, filing) == ["already_reported_filing"]
    january = replace(row, target_end=D("2026-12-31"))
    assert reasons(january, publication, filing) == []


def test_companies_without_a_row_are_listed(row) -> None:
    cohort = [{"cik": "7", "name": "SEVEN"}, {"cik": str(row.cik), "name": row.name}]
    lines = lock.all_exclusions(cohort, {row.cik: row}, {}, T("2026-12-12T15:00:00"))
    assert [(line.cik, line.reason) for line in lines] == [(7, "no_panel_row")]


def test_named_dates(tmp_path) -> None:
    path = tmp_path / "PREREG.md"
    path.write_text(RULES, encoding="utf-8")
    lock.require_named(D("2026-12-10"), path)
    lock.require_named(D("2027-01-10"), path)
    with pytest.raises(UsageError, match=r"2026-12-10, 2027-01-10") as error:
        lock.require_named(D("2026-11-10"), path)
    assert error.value.code == 2


def test_committed_rules_file() -> None:
    """SPEC 27.1: the rules file names these two dates and no other."""
    text = (ROOT / "docs" / "rules" / "PREREG.md").read_text()
    assert lock.named_dates(text) == [D("2026-12-10"), D("2027-01-10")]


def test_time_of_a_lock() -> None:
    lock.require_time(D("2026-12-10"), T("2026-12-11T00:00:00"))
    lock.require_time(D("2026-12-10"), T("2026-12-13T23:59:00"))
    lock.require_time(D("2027-01-10"), T("2027-01-18T23:59:00"))
    with pytest.raises(UsageError, match="not over"):
        lock.require_time(D("2026-12-10"), T("2026-12-10T23:00:00"))
    for day, late in (("2026-12-10", "2026-12-14T00:00:00"), ("2027-01-10", "2027-01-19T00:00:00")):
        with pytest.raises(UsageError, match="hard stop"):
            lock.require_time(D(day), T(late))


def test_clean_tree(tmp_path) -> None:
    out = tmp_path / "release" / "lock-2026-12"
    out.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (out / "forecasts.csv").write_text("x", encoding="utf-8")
    lock.require_clean_tree(tmp_path, out)
    (tmp_path / "other.txt").write_text("x", encoding="utf-8")
    with pytest.raises(UsageError, match="not clean") as error:
        lock.require_clean_tree(tmp_path, out)
    assert error.value.code == 2


@pytest.fixture
def toy_project(tmp_path, monkeypatch, invented_rows):
    """A data folder with a panel up to 2018-01-10, a cohort file and a rules file."""
    data, reports = tmp_path / "data", tmp_path / "reports"
    prereg = tmp_path / "PREREG.md"
    prereg.write_text(RULES, encoding="utf-8")
    rows = invented_rows(45, panel.grid_origins(D("2014-10-10"), D("2018-01-10")))
    day = D("2018-01-10")
    digest = panel.write_panel(data / "panel" / "panel_grid.csv", rows)
    meta = {
        "through": "2018-01-10",
        "commit": "0" * 40,
        "panels": {"panel_grid.csv": digest},
        "companies": 45,
        "filings": 1,
        "numbers": 1,
        "versions": 1,
        "batches": [],
    }
    (data / "panel" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    members = [
        (row.cik, row.name, 7372, row.sector, row.size_group, 10**9, "d")
        for row in rows
        if row.origin == day
    ]
    members.append((9999, "NO ROW", 7372, "technology", "mid", 10**9, "d"))
    write_csv(reports / "cohort_2017-09-30.csv", panel.COHORT_COLUMNS, members)
    feed = {
        "accessionNumber": ["0000001001-18-000001"],
        "form": ["8-K"],
        "filingDate": ["2018-01-09"],
        "reportDate": [""],
        "acceptanceDateTime": ["2018-01-09T21:05:00.000Z"],
        "items": ["2.02,9.01"],
    }
    body = json.dumps({"name": "X", "filings": {"recent": feed}}).encode()
    folder = data / "api" / "2018-01-12"
    folder.mkdir(parents=True)
    (folder / "CIK0000001001.submissions.json.gz").write_bytes(gzip.compress(body))
    monkeypatch.setenv("ASFILED_DATA_DIR", str(data))
    monkeypatch.setattr(lock, "PREREG", prereg)
    monkeypatch.setattr(lock, "REPORTS", reports)
    return tmp_path


ASSETS = {
    "forecasts.csv",
    "cohort_2017-09-30.csv",
    "exclusions.csv",
    "prereg.md",
    "backtest.csv",
    "manifest.json",
}


def test_dry_run_writes_all_files(toy_project: Path) -> None:
    outs = [toy_project / "out", toy_project / "again"]
    for out in outs:
        done = cli.main(["lock", "--info-date", "2018-01-10", "--out", str(out), "--dry-run"])
        assert done == 0
    out = outs[0]
    assert {path.name for path in out.iterdir()} == {*ASSETS, "SHA256SUMS", "NOTES.md"}
    command = ["shasum", "-a", "256", "-c", "SHA256SUMS"]
    checked = subprocess.run(command, cwd=out, capture_output=True, text=True, check=True)
    assert checked.stdout.count(": OK") == len(ASSETS)
    score.check_sums(out)
    assert (out / "prereg.md").read_bytes() == (toy_project / "PREREG.md").read_bytes()
    for name in ("forecasts.csv", "backtest.csv", "exclusions.csv"):
        assert (out / name).read_bytes() == (outs[1] / name).read_bytes()
    lines = read_csv(out / "forecasts.csv")
    assert tuple(lines[0]) == lock.FORECAST_COLUMNS
    assert len(lines) == 44 * 5
    assert {line["model"] for line in lines} == set(walk.MODELS)
    assert {line["info_date"] for line in lines} == {"2018-01-10"}
    rules_of_one_line = ("last_year", "growth", "foster")
    assert all(line["lo80_usd"] for line in lines if line["model"] in rules_of_one_line)
    assert "1001" not in {line["cik"] for line in lines}
    excluded = [(x["cik"], x["reason"]) for x in read_csv(out / "exclusions.csv")]
    assert excluded == [("1001", "already_reported_8k"), ("9999", "no_panel_row")]
    (line,) = [x for x in read_csv(out / "exclusions.csv") if x["cik"] == "1001"]
    assert line["accepted_new_york"] == "2018-01-09T16:05:00"
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["counts"]["forecast_companies"] == 44
    assert manifest["counts"]["excluded_companies"] == 2


def test_a_dry_run_names_only_commands_that_ran(toy_project: Path) -> None:
    """Without a back-test file the dry run makes the back-test in memory; the manifest says so
    and does not list `asfiled backtest` among its commands."""
    out = toy_project / "out"
    assert cli.main(["lock", "--info-date", "2018-01-10", "--out", str(out), "--dry-run"]) == 0
    manifest = json.loads((out / "manifest.json").read_text())
    assert not [line for line in manifest["commands"] if line.startswith("asfiled backtest")]
    assert manifest["backtest"] == "made in memory by the dry run, data through 2018-01-10"


def test_a_date_that_is_not_named(toy_project: Path, capsys) -> None:
    out = toy_project / "out"
    assert cli.main(["lock", "--info-date", "2026-11-10", "--out", str(out)]) == 2
    message = capsys.readouterr().err
    assert "2026-12-10" in message
    assert "2027-01-10" in message
    assert not out.exists()


def toy_release(root: Path, name: str, info_date: str, target: str) -> Path:
    """Two companies and five models; the forecasts are 10 to 50 above 100."""
    folder = root / name
    lines = []
    for cik in (1, 2):
        for i, model in enumerate(walk.MODELS):
            point = 100.0 + 10 * (i + 1)
            lines.append(
                (
                    D(info_date),
                    cik,
                    f"TOY {cik}",
                    "trade",
                    "mid",
                    D("2026-09-30"),
                    D(target),
                    2026,
                    4,
                    model,
                    point,
                    point - 20,
                    point + 20,
                    10.0,
                    110.0,
                    500,
                    "",
                )
            )
    write_csv(folder / "forecasts.csv", lock.FORECAST_COLUMNS, lines)
    rows = [(3, "TOY 3", "no_panel_row", "", None)]
    write_csv(folder / "exclusions.csv", lock.EXCLUSION_COLUMNS, rows)
    lock.write_sums(folder, ["forecasts.csv", "exclusions.csv"])
    return folder


def test_score_by_hand(tmp_path) -> None:
    """Company 1 reports 120: errors 10, 0, 10, 20, 30 and the scale is 10. Company 2 reports 150:
    errors 40, 30, 20, 10, 0. Means: 2.5, 1.5, 1.5, 1.5, 1.5."""
    folder = toy_release(tmp_path, "lock-2026-12", "2026-12-10", "2026-12-31")
    lines = score.read_forecasts(folder)
    end = D("2026-12-31")
    labels = {
        (1, end): (120.0, D("2027-02-10"), ""),
        (2, end): (150.0, D("2027-02-20"), ""),
    }
    written = score.write_score(
        "lock-2026-12", D("2027-03-20"), lines, labels, folder, None, tmp_path
    )
    table = {line["model"]: line for line in read_csv(written[0])}
    assert written[0].name == "score-2026-12.csv"
    assert {model: float(line["mase"]) for model, line in table.items()} == {
        "last_year": 2.5,
        "growth": 1.5,
        "foster": 1.5,
        "ridge": 1.5,
        "trees": 1.5,
    }
    assert [float(table[m]["difference"]) for m in ("growth", "ridge")] == [1.0, 1.0]
    # ridge is 20 and 10 off against 10 and 40: one loss, one win
    assert float(table["ridge"]["win_rate"]) == 0.5
    # foster ties once (10 and 10) and wins once
    assert float(table["foster"]["win_rate"]) == 0.75
    assert float(table["growth"]["win_rate"]) == 1.0
    # intervals are plus and minus 20: last_year 110 covers 120 only, ridge 140 covers both
    assert float(table["last_year"]["coverage"]) == 0.5
    assert float(table["ridge"]["coverage"]) == 1.0
    assert float(table["ridge"]["mean_width"]) == 4.0
    # percent of last year 110: ridge 20 and 10, the median is 15 of 110
    assert float(table["ridge"]["median_relative_error"]) == pytest.approx(1500 / 110)
    assert "company sampling only" in table["ridge"]["bootstrap"]


def test_two_locks_are_not_pooled(tmp_path, capsys) -> None:
    early = toy_release(tmp_path, "lock-2026-12", "2026-12-10", "2026-12-31")
    late = toy_release(tmp_path, "lock-2027-01", "2027-01-10", "2026-12-31")
    end = D("2026-12-31")
    labels = {(1, end): (120.0, D("2027-02-10"), ""), (2, end): (None, None, "late")}
    reports = tmp_path / "reports"
    for mine, other in ((early, late), (late, early)):
        lines, others = score.read_forecasts(mine), score.read_forecasts(other)
        score.write_score(mine.name, D("2027-03-20"), lines, labels, mine, others, reports)
        assert "pairs in both locks" in capsys.readouterr().out
    names = {path.name for path in reports.iterdir()}
    assert {"score-2026-12.csv", "score-2027-01.csv"} <= names
    for stem in ("score-2026-12", "score-2027-01"):
        (release,) = {line["release"] for line in read_csv(reports / f"{stem}.csv")}
        assert release == stem.replace("score", "lock")
        counts = {x["what"]: x["value"] for x in read_csv(reports / f"{stem}_counts.csv")}
        assert counts["(cik, target) pairs in both locks"] == "2"
        assert counts["no outcome late"] == "1"
        assert counts["exclusions.csv no_panel_row"] == "1"


def test_changed_asset_is_refused(tmp_path) -> None:
    folder = toy_release(tmp_path, "lock-2026-12", "2026-12-10", "2026-12-31")
    path = folder / "forecasts.csv"
    path.write_text(path.read_text().replace("110.0", "111.0"), encoding="utf-8")
    with pytest.raises(Exception, match="SHA256SUMS"):
        score.read_forecasts(folder)
