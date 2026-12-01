"""Lock and score: LS-T1 to LS-T10 (SPEC 27)."""

from __future__ import annotations

import csv
import dataclasses
import datetime as dt
import gzip
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from panel_support import invented_rows
from spec_support import ROOT, D

pytestmark = pytest.mark.m3_9

MODELS = ("last_year", "growth", "foster", "ridge", "trees")
RULES = "# Rules\n\nInformation dates: 2026-12-10 and 2027-01-10. Cohort 2026-09-30.\n"
EARLY, LATE = "lock-2026-12", "lock-2027-01"


def moment(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text)


# Exclusions


def row(target: str, last: str, origin: str = "2026-12-10") -> Any:
    made = invented_rows([D(origin)], 1)[0]
    return dataclasses.replace(made, target_end=D(target), last_quarter_end=D(last))


def submission(form: str, accepted: str, items: str = "", report: str | None = None) -> Any:
    from asfiled.api import Submission

    when = moment(accepted)
    return Submission(
        adsh=f"0000000001-26-{when:%d%H%M}",
        form=form,
        filed=when.date(),
        accepted=when,
        report_date=None if report is None else D(report),
        items=items,
    )


def reasons(panel_row: Any, publication: str, *feed: Any) -> list[str]:
    from asfiled import lock

    return [e.reason for e in lock.exclusions_of(panel_row, feed, moment(publication))]


ENDED = ("2026-10-31", "2026-07-31")


def test_ls_t3_one_minute_before_and_after() -> None:
    stated = "2026-12-12 15:00"
    before = submission("8-K", "2026-12-12 14:59", "2.02,9.01")
    after = submission("8-K", "2026-12-12 15:01", "2.02,9.01")
    assert reasons(row(*ENDED), stated, before) == ["already_reported_8k"]
    assert reasons(row(*ENDED), stated, after) == []


@pytest.mark.parametrize("items", ["7.01", "8.01", "7.01,9.01"])
def test_ls_t4_other_items_are_a_note(items: str) -> None:
    found = reasons(
        row("2026-12-31", "2026-09-30"),
        "2026-12-12 15:00",
        submission("8-K", "2026-12-01 08:00", items),
    )
    assert found == ["note_701_801"]


def test_notes_start_after_the_last_known_quarter_end() -> None:
    publication = "2026-12-12 15:00"
    target = row("2026-12-31", "2026-09-30")
    for accepted in ("2026-09-30 08:00", "2026-08-01 08:00", "2026-12-12 15:00"):
        assert reasons(target, publication, submission("8-K", accepted, "7.01")) == []
    assert reasons(target, publication, submission("8-K", "2026-10-01 08:00", "7.01")) == [
        "note_701_801"
    ]


def test_ls_t8_an_8k_before_the_target_quarter_end() -> None:
    target = row("2026-12-31", "2026-09-30")
    publication = "2026-12-12 15:00"
    quarter = submission("10-Q", "2026-11-04 16:05", report="2026-09-30")
    october = submission("8-K", "2026-10-28 16:05", "2.02,9.01")
    december = submission("8-K", "2026-12-09 16:05", "2.02,9.01")
    assert reasons(target, publication, quarter, october) == []
    assert reasons(target, publication, quarter, december) == ["note_202_before_end"]
    assert reasons(target, publication, quarter, october, december) == ["note_202_before_end"]


def test_ls_t9_reported_by_8k_without_a_10q() -> None:
    found = reasons(
        row(*ENDED), "2026-12-12 15:00", submission("8-K", "2026-12-03 07:00", "2.02,9.01")
    )
    assert found == ["already_reported_8k"]


def test_already_reported_filing() -> None:
    filing = submission("10-Q", "2026-12-11 16:30", report="2026-10-31")
    assert reasons(row(*ENDED), "2026-12-12 15:00", filing) == ["already_reported_filing"]
    earlier = submission("10-Q", "2026-09-04 16:30", report="2026-07-31")
    assert reasons(row(*ENDED), "2026-12-12 15:00", earlier) == []
    late = submission("10-Q", "2026-12-14 16:30", report="2026-10-31")
    assert reasons(row(*ENDED), "2026-12-12 15:00", late) == []


def test_no_panel_row_is_an_exclusion() -> None:
    from asfiled import lock

    made = row("2026-12-31", "2026-09-30")
    cohort = [{"cik": "7", "name": "SEVEN"}, {"cik": str(made.cik), "name": made.name}]
    lines = lock.all_exclusions(cohort, {made.cik: made}, {}, moment("2026-12-12 15:00"))
    assert [(line.cik, line.reason) for line in lines] == [(7, "no_panel_row")]


# The files of a release


@pytest.fixture
def project(tmp_path: Path, monkeypatch) -> Path:
    """A toy panel up to 2018-01-10, its cohort, a feed with one 8-K and a rules file."""
    from asfiled import lock, panel
    from asfiled.report_basic import write_csv

    data, reports = tmp_path / "data", tmp_path / "reports"
    rows = invented_rows(panel.grid_origins(D("2014-10-10"), D("2018-01-10")), 42)
    digest = panel.write_panel(data / "panel" / "panel_grid.csv", rows)
    meta = {
        "through": "2018-01-10",
        "commit": "0" * 40,
        "panels": {"panel_grid.csv": digest},
        "companies": 42,
        "filings": 1,
        "numbers": 1,
        "versions": 1,
        "batches": [],
    }
    (data / "panel" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    members = [
        (r.cik, r.name, 7372, r.sector, r.size_group, 10**9, "d")
        for r in rows
        if r.origin == D("2018-01-10")
    ]
    members.append((9999, "COMPANY WITHOUT A ROW", 7372, "technology", "mid", 10**9, "d"))
    write_csv(reports / "cohort_2017-09-30.csv", panel.COHORT_COLUMNS, members)
    recent = {
        "accessionNumber": ["0000001001-18-000001"],
        "form": ["8-K"],
        "filingDate": ["2018-01-09"],
        "reportDate": [""],
        "acceptanceDateTime": ["2018-01-09T21:05:00.000Z"],
        "items": ["2.02,9.01"],
    }
    folder = data / "api" / "2018-01-12"
    folder.mkdir(parents=True)
    (folder / "CIK0000001001.submissions.json.gz").write_bytes(
        gzip.compress(json.dumps({"name": "X", "filings": {"recent": recent}}).encode())
    )
    prereg = tmp_path / "PREREG.md"
    prereg.write_text(RULES, encoding="utf-8")
    monkeypatch.setenv("ASFILED_DATA_DIR", str(data))
    monkeypatch.setattr(lock, "PREREG", prereg)
    monkeypatch.setattr(lock, "REPORTS", reports)
    return tmp_path


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


FORECAST_COLUMNS = (
    "info_date,cik,name,sector,size_group,last_known_quarter_end,target_quarter_end,target_fy,"
    "target_fq,model,point_usd,lo80_usd,hi80_usd,scale_usd,last_year_usd,n_train,setting"
)


@pytest.mark.slow
def test_ls_t1_and_t6_dry_run(project: Path) -> None:
    from asfiled import cli

    out = project / "out"
    assert cli.main(["lock", "--info-date", "2018-01-10", "--dry-run", "--out", str(out)]) == 0
    names = {path.name for path in out.iterdir()}
    assets = {
        "forecasts.csv",
        "cohort_2017-09-30.csv",
        "exclusions.csv",
        "prereg.md",
        "backtest.csv",
        "manifest.json",
    }
    assert assets | {"SHA256SUMS"} <= names
    sums = subprocess.run(
        ["shasum", "-a", "256", "-c", "SHA256SUMS"],
        cwd=out,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sums.returncode == 0, sums.stdout + sums.stderr
    listed = {line.split()[-1].lstrip("*") for line in
              (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines()}  # fmt: skip
    assert assets <= listed
    # LS-T6
    assert (out / "prereg.md").read_bytes() == (project / "PREREG.md").read_bytes()
    header = (out / "forecasts.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header == FORECAST_COLUMNS
    lines = read(out / "forecasts.csv")
    ciks = {int(line["cik"]) for line in lines}
    assert 1001 not in ciks
    assert 9999 not in ciks
    assert len(ciks) == 41
    assert {(line["info_date"], line["model"]) for line in lines} == {
        ("2018-01-10", model) for model in MODELS
    }
    assert len(lines) == 41 * 5
    excluded = read(out / "exclusions.csv")
    assert list(excluded[0]) == ["cik", "name", "reason", "accession", "accepted_new_york"]
    assert {(line["cik"], line["reason"]) for line in excluded} == {
        ("1001", "already_reported_8k"),
        ("9999", "no_panel_row"),
    }
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    text = json.dumps(manifest)
    assert "2018-01-10" in text
    assert hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest() in text


def test_ls_t2_dirty_tree(tmp_path: Path) -> None:
    from asfiled import lock
    from asfiled.config import AsFiledError

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    out = tmp_path / "release" / EARLY
    lock.require_clean_tree(tmp_path, out)
    (tmp_path / "changed.txt").write_text("x", encoding="utf-8")
    with pytest.raises(AsFiledError) as caught:
        lock.require_clean_tree(tmp_path, out)
    assert caught.value.code == 2


def test_ls_t7_date_that_is_not_named(project: Path, capsys) -> None:
    from asfiled import cli

    out = project / "out"
    assert cli.main(["lock", "--info-date", "2026-11-10", "--out", str(out)]) == 2
    text = capsys.readouterr()
    assert "2026-12-10" in text.out + text.err
    assert "2027-01-10" in text.out + text.err
    assert not out.exists()


# Score


def release(
    root: Path, name: str, info: str, companies: dict[int, str], points: dict[str, float]
) -> list[dict[str, str]]:
    """A toy release: company -> target quarter end; every company has the same forecasts."""
    folder = root / name
    folder.mkdir(parents=True)
    lines = [FORECAST_COLUMNS]
    for cik, target in companies.items():
        for model in MODELS:
            point = points[model]
            lines.append(
                f"{info},{cik},TOY {cik},trade,mid,2026-09-30,{target},2026,4,{model},{point},"
                f"{point - 10},{point + 10},5.0,100.0,600,s"
            )
    (folder / "forecasts.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    members = "".join(f"{cik},TOY {cik},5411,trade,mid,1,d\n" for cik in companies)
    (folder / "cohort_2026-09-30.csv").write_text(
        f"cik,name,sic,sector,size_group,revenue,digest\n{members}", encoding="utf-8"
    )
    (folder / "exclusions.csv").write_text(
        "cik,name,reason,accession,accepted_new_york\n", encoding="utf-8"
    )
    (folder / "prereg.md").write_text(RULES, encoding="utf-8")
    (folder / "backtest.csv").write_text("a\n", encoding="utf-8")
    (folder / "manifest.json").write_text("{}", encoding="utf-8")
    sums = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in sorted(folder.iterdir())
    ]
    (folder / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return read(folder / "forecasts.csv")


POINTS = {"last_year": 100.0, "growth": 108.0, "foster": 112.0, "ridge": 105.0, "trees": 110.0}
COMPANIES = {1: "2026-12-31", 2: "2026-12-31", 3: "2026-12-31"}
# Company 3 has no outcome. Actual 110 and 90, scale 5, last year 100.
LABELS = {
    (1, dt.date(2026, 12, 31)): (110.0, dt.date(2027, 2, 10), ""),
    (2, dt.date(2026, 12, 31)): (90.0, dt.date(2027, 2, 12), ""),
    (3, dt.date(2026, 12, 31)): (None, None, "no_later_filing"),
}


def test_ls_t5_score_of_a_toy_release(tmp_path: Path) -> None:
    """Step by step, scale 5.

    last_year: |110 - 100| / 5 = 2 and |90 - 100| / 5 = 2, MASE 2.
    growth 108: 2 / 5 = 0.4 and 18 / 5 = 3.6, MASE 2.0, wins one of two: 0.5.
    foster 112: 0.4 and 4.4, MASE 2.4, win rate 0.5.
    ridge 105: 1 and 3, MASE 2.0, win rate 0.5.
    trees 110: 0 and 4, MASE 2.0, win rate 0.5.
    Intervals are the point plus and minus 10. last_year [90, 110] holds both; growth [98, 118],
    foster [102, 122], ridge [95, 115] and trees [100, 120] hold 110 only.
    """
    from asfiled import score

    lines = release(tmp_path / "release", EARLY, "2026-12-10", COMPANIES, POINTS)
    files = score.write_score(
        EARLY,
        D("2027-03-20"),
        lines,
        LABELS,
        tmp_path / "release" / EARLY,
        None,
        tmp_path / "reports",
    )
    assert files[0].name == "score-2026-12.csv"
    table = {line["model"]: line for line in read(files[0])}
    expected = {
        # MASE, win rate against last_year, coverage
        "last_year": (2.0, None, 1.0),
        "growth": (2.0, 0.5, 0.5),
        "foster": (2.4, 0.5, 0.5),
        "ridge": (2.0, 0.5, 0.5),
        "trees": (2.0, 0.5, 0.5),
    }
    assert set(table) == set(expected)
    for model, (mase, win_rate, coverage) in expected.items():
        line = table[model]
        assert int(line["rows"]) == 2
        assert float(line["mase"]) == pytest.approx(mase), model
        if win_rate is not None:
            assert float(line["win_rate"]) == pytest.approx(win_rate), model
        assert float(line["coverage"]) == pytest.approx(coverage), model
    text = "".join(path.read_text(encoding="utf-8") for path in files)
    assert "no_later_filing" in text
    assert "company sampling only" in text


def test_ls_t10_two_tables_and_the_overlap(tmp_path: Path, capsys) -> None:
    """Companies 1 and 2 have the same target in both locks, company 3 another one."""
    from asfiled import score

    root, reports = tmp_path / "release", tmp_path / "reports"
    early = release(root, EARLY, "2026-12-10", COMPANIES, POINTS)
    later = {1: "2026-12-31", 2: "2026-12-31", 3: "2027-01-31", 4: "2026-12-31"}
    late = release(root, LATE, "2027-01-10", later, POINTS)
    through = D("2027-03-20")
    one = score.write_score(EARLY, through, early, LABELS, root / EARLY, late, reports)
    late_labels = LABELS | {
        (3, dt.date(2027, 1, 31)): (None, None, "no_later_filing"),
        (4, dt.date(2026, 12, 31)): (None, None, "no_later_filing"),
    }
    two = score.write_score(LATE, through, late, late_labels, root / LATE, early, reports)
    assert (one[0].name, two[0].name) == ("score-2026-12.csv", "score-2027-01.csv")
    assert one[0] != two[0]
    for path, name in ((one[0], EARLY), (two[0], LATE)):
        assert {line["release"] for line in read(path)} == {name}
    assert len(score.targets(early) & score.targets(late)) == 2
    for folder, lines, other in ((EARLY, early, late), (LATE, late, early)):
        rows = score.records(lines, LABELS | late_labels)
        found = dict(score.counts(root / folder, lines, rows, other))
        assert 2 in [v for k, v in found.items() if "both" in k or "overlap" in k or "pair" in k]
    assert not [path for path in reports.iterdir() if "pool" in path.name]


def test_published_assets_must_fit_their_sums(tmp_path: Path) -> None:
    from asfiled import score
    from asfiled.config import AsFiledError

    release(tmp_path, EARLY, "2026-12-10", COMPANIES, POINTS)
    score.check_sums(tmp_path / EARLY)
    with (tmp_path / EARLY / "forecasts.csv").open("a", encoding="utf-8") as file:
        file.write("x\n")
    with pytest.raises(AsFiledError):
        score.check_sums(tmp_path / EARLY)
