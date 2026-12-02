"""The rule of tests/done.txt (TESTING 2). No step marker: these tests always run."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from spec_support import ROOT

STEPS = {
    "m1_1",
    *(f"m2_{i}" for i in range(1, 11)),
    *(f"m3_{i}" for i in range(2, 10)),
    "m4_1",
    "m4_2",
}
SAMPLE = """
import pytest

def test_no_marker(): pass

@pytest.mark.m2_3
def test_done(): pass

@pytest.mark.m2_4
def test_in_progress(): pass

@pytest.mark.m2_3
@pytest.mark.m2_4
def test_both(): pass

@pytest.mark.m2_3
@pytest.mark.needs_data
def test_data(): pass

@pytest.mark.m2_3
@pytest.mark.full_store
def test_full(): pass
"""


def selected(folder: Path, done: str, *options: str, ci: bool) -> set[str]:
    shutil.copy(ROOT / "tests" / "conftest.py", folder / "conftest.py")
    (folder / "done.txt").write_text(done, encoding="utf-8")
    (folder / "test_sample.py").write_text(SAMPLE, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "CI"} | ({"CI": "true"} if ci else {})
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider",
         "-c", str(ROOT / "pyproject.toml"), "--rootdir", str(folder), *options, str(folder)],
        cwd=folder, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert run.returncode in (0, 5), run.stdout + run.stderr
    return set(re.findall(r"::(test_\w+)", run.stdout))


def test_ci_runs_finished_steps_only(tmp_path: Path) -> None:
    assert selected(tmp_path, "m2_3\n", ci=True) == {"test_no_marker", "test_done"}
    assert selected(tmp_path, "", ci=True) == {"test_no_marker"}
    assert selected(tmp_path, "m2_3\nm2_4\n", ci=True) == {
        "test_no_marker",
        "test_done",
        "test_in_progress",
        "test_both",
    }


def test_a_development_machine_runs_everything_but_the_full_store(tmp_path: Path) -> None:
    everything = {"test_no_marker", "test_done", "test_in_progress", "test_both", "test_data"}
    assert selected(tmp_path, "", ci=False) == everything
    assert selected(tmp_path, "", "-m", "full_store", ci=False) == {"test_full"}
    assert selected(tmp_path, "", "-m", "m2_3", ci=False) == {
        "test_done",
        "test_both",
        "test_data",
    }


def test_done_file_names_steps() -> None:
    lines = (ROOT / "tests" / "done.txt").read_text(encoding="utf-8").split("\n")
    names = [line for line in lines if line]
    assert set(names) <= STEPS
    assert len(names) == len(set(names))
    assert all(line == line.strip() for line in lines)


def test_every_step_has_a_registered_marker() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    names = {m.split(":")[0] for m in data["tool"]["pytest"]["ini_options"]["markers"]}
    extra = {"golden", "full_store", "needs_data", "needs_sec_fixture", "slow"}
    assert STEPS | extra <= names


def every_test_file() -> list[Path]:
    return sorted((ROOT / "tests").rglob("test_*.py"))


@pytest.mark.parametrize("path", every_test_file(), ids=lambda p: p.name)
def test_every_file_with_tests_names_a_step(path: Path) -> None:
    """Only the import test and this file have no step."""
    if path.name in ("test_scaffold.py", Path(__file__).name):
        return
    assert re.search(r"pytest\.mark\.m\d_\d+", path.read_text(encoding="utf-8"))
