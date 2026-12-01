"""Mutation drill (TESTING 6): plant each known mistake in a copy and show which test fails first.

    uv run python scripts/mutation.py                 all mutants
    uv run python scripts/mutation.py --only MU3 MU7  some of them
    uv run python scripts/mutation.py --write         also write reports/mutants.csv

The drill works on the commit that is HEAD when it starts, not on the working tree, and changes neither. Every
mutant gets its own copy of the sources and tests in a temporary folder and its own database
`<test database>_mutation_test` on the test server; both are removed at the end.

How a mistake is planted. A mutant is described by what it does, not by a line number, so that the
drill survives an edit of the code. For the SQL mutants the script tries small edits of one file
(one operator, one name, one direction, one condition) inside a transaction that is rolled back,
and takes the first edit after which the database gives the wrong answer that the mistake stands for
(the probe). The Python mutants are one substitution each. A mutant whose edit cannot be found is
reported as `not planted` and the exit code is 1; so is one that the named tests do not catch.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import psycopg
import psycopg.conninfo

ROOT = Path(__file__).resolve().parents[1]
CORE_FILES = ("as_of.sql", "quarters.sql", "ttm.sql", "leak.sql")
FIXTURES = ("toy_a", "toy_cal", "msft_fy2017", "adbe_fy2025", "fsds_2009q2")
SUITES = {
    "store": "(m2_1 or m2_3 or m2_5 or m2_6) and not slow",
    "bootstrap": "m3_4",
    "harness": "m3_6",
}


@dataclass(frozen=True)
class Edit:
    """One edit of one file."""

    file: str
    line: int
    text: str


Probe = Callable[[psycopg.Connection], bool]


def one(conn: psycopg.Connection, sql: str, *args: object) -> object:
    row = conn.execute(sql, args).fetchone()
    return None if row is None else row[0]


def known(conn: psycopg.Connection, accepted: str, filed: str) -> str:
    return str(one(conn, "select core.known_date(%s::timestamp, %s::date)", accepted, filed))


def as_of(conn: psycopg.Connection, field: str, t: str, cik: int, item: str, ddate: str, qtrs: int):
    return one(
        conn,
        f"select {field} from core.as_of(%s::date, array[%s::int])"
        " where item = %s and ddate = %s::date and qtrs = %s",
        t, cik, item, ddate, qtrs,
    )  # fmt: skip


def adobe_rows(conn: psycopg.Connection, t: str) -> int:
    return one(
        conn,
        "select count(*) from core.as_of(%s::date, array[796343]) where ddate = '2009-05-31'",
        t,
    )


def fourth(conn: psycopg.Connection, t: str, cik: int, fy: int) -> tuple | None:
    return conn.execute(
        "select (value / 1000000)::int, reason from core.quarters(%s::date, array[%s::int])"
        " where item = 'revenue' and fy = %s and fq = 4",
        (t, cik, fy),
    ).fetchone()


MSFT, ADBE = 789019, 796343


def probe_mu1(c: psycopg.Connection) -> bool:
    """The acceptance day counts whatever the time."""
    return (
        known(c, "2026-11-04 17:31", "2026-11-04") == "2026-11-04"
        and known(c, "2026-11-06 21:00", "2026-11-06") == "2026-11-06"
        and known(c, "2026-11-04 09:00", "2026-11-02") == "2026-11-04"
    )


def probe_mu2(c: psycopg.Connection) -> bool:
    """Adobe's quarter to 2009-05-31 is there before it was filed, and not before it ended."""
    return (
        adobe_rows(c, "2009-06-01") == 15
        and adobe_rows(c, "2009-05-30") == 0
        and adobe_rows(c, "2009-06-26") == 15
    )


def probe_mu3(c: psycopg.Connection) -> bool:
    """Microsoft's restated quarter keeps its first value."""
    key = (MSFT, "revenue", "2016-09-30", 1)
    return as_of(c, "value", "2017-10-26", *key) == 20_453_000_000


def probe_mu4(c: psycopg.Connection) -> bool:
    """89,950 - 70,966: the year of one vintage minus the nine months of another."""
    found = fourth(c, "2018-05-15", MSFT, 2017)
    return found is not None and found[0] == 18984


def probe_mu5(c: psycopg.Connection) -> bool:
    key = (1, "operating_cash_flow", "2019-03-31", 1)
    return (
        str(as_of(c, "value_since", "2020-05-07", *key)) == "2020-05-07"
        and str(as_of(c, "first_known", "2020-05-07", *key)) == "2019-05-06"
        and as_of(c, "value", "2020-05-07", *key) == 10
    )


def probe_mu7(c: psycopg.Connection) -> bool:
    return (
        adobe_rows(c, "2009-06-26") == 0
        and adobe_rows(c, "2009-06-27") == 15
        and known(c, "2026-11-04 09:00", "2026-11-02") == "2026-11-04"
    )


def probe_mu9(c: psycopg.Connection) -> bool:
    """91,154 - 64,706 is shown, and the other fourth quarters are as before."""
    return (
        fourth(c, "2018-08-03", MSFT, 2016) == (26448, None)
        and fourth(c, "2018-08-03", MSFT, 2017) == (25605, None)
        and fourth(c, "2026-01-15", ADBE, 2025) == (6194, None)
    )


def probe_mu10(c: psycopg.Connection) -> bool:
    """Adobe's new year is refused, although the year before did not change on that day."""
    found = fourth(c, "2026-01-15", ADBE, 2025)
    return (
        found is not None
        and found[0] is None
        and found[1] == "basis_unknown"
        and fourth(c, "2018-05-15", MSFT, 2017) == (23317, None)
        and fourth(c, "2018-08-03", MSFT, 2017) == (25605, None)
    )


@dataclass(frozen=True)
class Mutant:
    name: str
    change: str
    suite: str
    required: tuple[str, ...]
    sql_file: str = ""
    probe: Probe | None = None
    python_file: str = ""
    pattern: str = ""
    replacement: str = ""
    append: str = ""


PROXY = '''

class _SameCompanies:
    """Planted mistake: the companies of the first draw are used in every draw."""

    def __init__(self, generator):
        self._generator = generator
        self._calls = 0
        self._first = None

    def integers(self, *args, **kwargs):
        drawn = self._generator.integers(*args, **kwargs)
        self._calls += 1
        if self._calls % 2 == 0:
            if self._first is None:
                self._first = drawn
            return self._first
        return drawn


_two_way = two_way


def two_way(delta, n_boot=2000, seed=20270110):
    import numpy

    real = numpy.random.Generator
    numpy.random.Generator = lambda bits: _SameCompanies(real(bits))
    try:
        return _two_way(delta, n_boot, seed)
    finally:
        numpy.random.Generator = real
'''

MUTANTS = (
    Mutant(
        "MU1", "ignore the cut-off: use the acceptance day", "store",
        ("KA-T6", "KA-T7", "KA-T9", "KA-T10", "test_p2_"),
        sql_file="as_of.sql", probe=probe_mu1,
    ),
    Mutant(
        "MU2", "filter by period end instead of known_date", "store",
        ("test_p1_", "test_p3_truncation[", "test_ao_t3_"),
        sql_file="as_of.sql", probe=probe_mu2,
    ),
    Mutant(
        "MU3", "take the first known version instead of the last", "store",
        ("test_ao_t6_", "test_p2_"),
        sql_file="as_of.sql", probe=probe_mu3,
    ),
    Mutant(
        "MU4", "Q4 from the nine months known at T", "store",
        ("test_qt_t4_", "test_qt_t9_"),
        sql_file="quarters.sql", probe=probe_mu4,
    ),
    Mutant(
        "MU5", "value_since = known_date of the last version", "store",
        ("test_ao_t5_", "test_ao_t12_", "test_p2_", "test_qt_t9_"),
        sql_file="as_of.sql", probe=probe_mu5,
    ),
    Mutant(
        "MU6", "drop the segments filter in the loader", "store",
        ("test_ld_t1_", "test_ld_t8_"),
        python_file="src/asfiled/load.py",
        pattern=r'\n +if [^\n]*:\n +return "segments"(?=\n)', replacement="",
    ),
    Mutant(
        "MU7", "< instead of <= on known_date", "store",
        ("test_ao_t6_", "test_ao_t3_"),
        sql_file="as_of.sql", probe=probe_mu7,
    ),
    Mutant(
        "MU8", "bootstrap draws companies once for all draws", "bootstrap",
        ("test_bs_t2_", "test_bs_t5_"),
        python_file="src/asfiled/core/bootstrap.py", append=PROXY,
    ),
    Mutant(
        "MU9", "no basis rule: drop QT-8", "store",
        ("test_qt_t2_", "test_qt_t4_", "test_qt_t12_"),
        sql_file="quarters.sql", probe=probe_mu9,
    ),
    Mutant(
        "MU10", "QT-9 without the check that the previous year changed on that very day", "store",
        ("test_qt_t5_",),
        sql_file="quarters.sql", probe=probe_mu10,
    ),
    Mutant(
        "MU11", "the extra origin is allowed into R(T)", "harness",
        ("test_wf_t5_", "test_pn_t6_"),
        python_file="src/asfiled/walk.py",
        pattern=r"(def training_rows\b.*?)is_grid\(row\.origin\)", replacement=r"\1True",
    ),
)  # fmt: skip


# Small edits of one SQL file


def balanced(text: str, start: int) -> int:
    """The end of the parenthesis that opens at `start`."""
    depth = 0
    for i in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return i + 1
    return len(text)


def condition_end(text: str, start: int) -> int:
    """Where a condition ends: at the next and, or, then, clause or closing parenthesis."""
    depth = 0
    for match in re.finditer(
        r"[();,]|\b(?:and|or|then|group|order|window|union|select|from|left|join|limit|end|else)\b",
        text[start:],
    ):
        token = match.group(0)
        if token == "(":
            depth += 1
        elif token == ")":
            if depth == 0:
                return start + match.start()
            depth -= 1
        elif depth == 0 and match.start() > 0:
            return start + match.start()
    return len(text)


def spans(text: str) -> Iterator[tuple[int, int, str]]:
    """(start, end, replacement) of every small edit that is tried, simplest first."""
    for match in re.finditer(r"'17:30(?::00)?'", text):
        yield match.start(), match.end(), "'24:00'"
    for match in re.finditer(r"<=|>=|<>|(?<![<>=])<(?![=>])|(?<![<>=])>(?!=)", text):
        for other in {"<=": ("<",), ">=": (">",), "<": ("<=",), ">": (">=",)}.get(match[0], ()):
            yield match.start(), match.end(), other
    names = ("known_date", "ddate", "value_since", "first_known")
    for match in re.finditer(r"\b(\w+\.)?(known_date|value_since|first_known|since)\b", text):
        prefix = match[1] or ""
        for other in names:
            if other != match[2]:
                yield match.start(), match.end(), prefix + other
        for alias in ("t", "q.t", "p.t"):
            yield match.start(), match.end(), alias
    for match in re.finditer(r"order by[^()]*", text):
        block = match[0]
        if re.search(r"\bdesc\b", block):
            yield match.start(), match.end(), re.sub(r"\s+desc\b", "", block)
        flipped = re.sub(r"\b(known_date|accepted|adsh)\b(?!\s+desc)", r"\1 desc", block)
        if flipped != block:
            yield match.start(), match.end(), flipped
    for match in re.finditer(r"\b(min|max|first_value|last_value|lag|lead)\s*\(", text):
        swap = {
            "min": "max", "max": "min", "first_value": "last_value",
            "last_value": "first_value", "lag": "lead", "lead": "lag",
        }  # fmt: skip
        yield match.start(1), match.end(1), swap[match[1]]
    for match in re.finditer(r"\bcore\.\w+\s*\(", text):
        end = balanced(text, match.end() - 1)
        for constant in ("false", "true"):
            yield match.start(), end, constant
    for match in re.finditer(r"\b(?:and|or|when|where|on)\b\s+", text):
        end = condition_end(text, match.end())
        for constant in ("false ", "true "):
            yield match.end(), end, constant
    for match in re.finditer(r"\bis (not )?distinct from\b", text):
        yield match.start(), match.end(), "is distinct from" if match[1] else "is not distinct from"
    operand = r"[\w.]+(?:\([^()]*\))?"
    operators = r"<>|!=|<=|>=|=|<|>|is not distinct from|is distinct from"
    for match in re.finditer(rf"{operand}\s*(?:{operators})\s*{operand}", text):
        for constant in ("true", "false"):
            yield match.start(), match.end(), constant
    for match in re.finditer(r"<>|!=", text):
        yield match.start(), match.end(), "="
    for match in re.finditer(r"\bexists\s*\(", text):
        end = balanced(text, match.end() - 1)
        for constant in ("false", "true"):
            yield match.start(), end, constant


def without_comments(text: str) -> str:
    """Comments become spaces, so that positions and line numbers stay."""
    return re.sub(r"--[^\n]*", lambda m: " " * len(m[0]), text)


def edits(file: str, original: str) -> Iterator[Edit]:
    text = without_comments(original)
    seen = set()
    for start, end, replacement in spans(text):
        changed = text[:start] + replacement + text[end:]
        if changed != text and changed not in seen:
            seen.add(changed)
            yield Edit(file, text.count("\n", 0, start) + 1, changed)


def core_sql(base: Path, changed: Edit | None = None) -> list[str]:
    files = []
    for name in CORE_FILES:
        path = base / "sql" / "core" / name
        files.append(
            changed.text if changed and changed.file == name else path.read_text(encoding="utf-8")
        )
    return files


def build_core(conn: psycopg.Connection, files: Sequence[str]) -> None:
    conn.execute("drop schema if exists core cascade")
    conn.execute("create schema core")
    for text in files:
        conn.execute(text)


def find_edit(base: Path, dsn: str, mutant: Mutant) -> Edit | None:
    path = base / "sql" / "core" / mutant.sql_file
    with psycopg.connect(dsn) as conn:
        conn.execute("set client_min_messages = warning")
        conn.commit()
        build_core(conn, core_sql(base))
        if mutant.probe(conn):
            raise SystemExit(f"{mutant.name}: the unchanged code already gives the wrong answer")
        conn.rollback()
        for edit in edits(mutant.sql_file, path.read_text(encoding="utf-8")):
            try:
                conn.execute("set local statement_timeout = '3s'")
                build_core(conn, core_sql(base, edit))
                if mutant.probe(conn):
                    conn.rollback()
                    return edit
            except psycopg.Error:
                pass
            conn.rollback()
    return None


# Copies and test runs


PROFILE = """

from hypothesis import Phase

settings.register_profile(
    "mutation",
    max_examples=100,
    deadline=None,
    derandomize=True,
    database=None,
    phases=[Phase.explicit, Phase.generate],
)
"""


def head() -> str:
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def make_copy(folder: Path, commit: str) -> Path:
    """The state of one commit, with a Hypothesis profile that neither shrinks nor draws new seeds."""
    archive = folder / "head.tar"
    subprocess.run(["git", "archive", "-o", str(archive), commit], cwd=ROOT, check=True)
    with tarfile.open(archive) as tar:
        tar.extractall(folder, filter="data")
    archive.unlink()
    with (folder / "tests" / "conftest.py").open("a", encoding="utf-8") as file:
        file.write(PROFILE)
    return folder


def environment(copy: Path, dsn: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("SEC_USER_AGENT", "CI")}
    return env | {
        "PYTHONPATH": str(copy / "src"),
        "ASFILED_TEST_DSN": dsn,
        "ASFILED_DSN": dsn,
        "PYTHONDONTWRITEBYTECODE": "1",
        "OMP_NUM_THREADS": "1",
    }


def run(copy: Path, dsn: str, *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *argv], cwd=copy, env=environment(copy, dsn),
        capture_output=True, text=True, check=False,
    )  # fmt: skip


def migrate(copy: Path, dsn: str) -> None:
    code = "import sys; from asfiled.cli import main; sys.exit(main(['db', 'migrate', '--test']))"
    done = run(copy, dsn, "-c", code)
    if done.returncode != 0:
        raise SystemExit(f"db migrate failed in the copy:\n{done.stdout}{done.stderr}")


def failing_tests(copy: Path, dsn: str, expression: str) -> list[str]:
    """Names of the failing tests, in the order in which they ran."""
    report = copy / "junit.xml"
    chosen = f"({expression}) and not full_store and not needs_data"
    done = run(
        copy, dsn, "-m", "pytest", "-q", "--tb=no", "-p", "no:cacheprovider",
        "--hypothesis-profile=mutation", "-m", chosen,
        f"--junitxml={report}", "tests/spec", "tests/core",
    )  # fmt: skip
    if not report.exists():
        raise SystemExit(f"pytest did not run in the copy:\n{done.stdout}{done.stderr}")
    failed = []
    for case in ET.parse(report).getroot().iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append(case.attrib["name"])
    return failed


def matches(required: str, name: str) -> bool:
    """`KA-T6` names a parameter, `test_x_` a prefix, `test_x[` a test without a longer name."""
    if required.startswith("test_"):
        bare = name.split("[")[0]
        return bare == required[:-1] if required.endswith("[") else name.startswith(required)
    return f"[{required}]" in name


@dataclass
class Outcome:
    mutant: Mutant
    where: str = ""
    failed: tuple[str, ...] = ()
    planted: bool = False

    @property
    def missed(self) -> list[str]:
        return [r for r in self.mutant.required if not any(matches(r, n) for n in self.failed)]

    @property
    def caught(self) -> bool:
        return self.planted and bool(self.failed)


def plant(mutant: Mutant, copy: Path, dsn: str) -> str:
    """Change the copy. Returns file and line, or nothing when the edit was not found."""
    if mutant.sql_file:
        edit = find_edit(copy, dsn, mutant)
        if edit is None:
            return ""
        (copy / "sql" / "core" / edit.file).write_text(edit.text, encoding="utf-8")
        return f"sql/core/{edit.file}:{edit.line}"
    path = copy / mutant.python_file
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    if mutant.append:
        path.write_text(text + mutant.append, encoding="utf-8")
        return f"{mutant.python_file}:{text.count(chr(10)) + 1}"
    match = re.search(mutant.pattern, text, flags=re.DOTALL)
    if match is None:
        return ""
    changed = re.sub(mutant.pattern, mutant.replacement, text, count=1, flags=re.DOTALL)
    path.write_text(changed, encoding="utf-8")
    line = text.count("\n", 0, match.end()) + 1
    return f"{mutant.python_file}:{line}"


PREPARE = """
import sys
from pathlib import Path
import psycopg
from asfiled import db as database
from asfiled.load import load_folder
root, dsn, names = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
with psycopg.connect(dsn) as conn:
    conn.execute("set client_min_messages = warning")
    database.migrate(conn)
    conn.execute("truncate raw.num, raw.filing, raw.batch")
    database.sync_closed_days(conn, root / "tests" / "fixtures" / "closed_days.csv")
    for name in names:
        load_folder(conn, root / "tests" / "fixtures" / name, refresh=False)
    database.refresh_views(conn)
"""


def prepare(copy: Path, dsn: str) -> None:
    """The unchanged code and the fixtures, committed to the database, for the probes."""
    done = run(copy, dsn, "-c", PREPARE, str(copy), dsn, *FIXTURES)
    if done.returncode != 0:
        raise SystemExit(f"the fixtures did not load in the copy:\n{done.stdout}{done.stderr}")


def drill(mutant: Mutant, dsn: str, commit: str) -> Outcome:
    outcome = Outcome(mutant)
    with tempfile.TemporaryDirectory(prefix="as-filed-mutant-") as name:
        copy = make_copy(Path(name), commit)
        prepare(copy, dsn)
        outcome.where = plant(mutant, copy, dsn)
        if not outcome.where:
            return outcome
        outcome.planted = True
        migrate(copy, dsn)
        outcome.failed = tuple(failing_tests(copy, dsn, SUITES[mutant.suite]))
    return outcome


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", metavar="MU", help="names of mutants")
    parser.add_argument("--write", action="store_true", help="write reports/mutants.csv")
    args = parser.parse_args(argv)
    known_names = {m.name for m in MUTANTS}
    if args.only and not set(args.only) <= known_names:
        parser.error(f"mutants are {', '.join(m.name for m in MUTANTS)}")
    chosen = [m for m in MUTANTS if not args.only or m.name in args.only]

    sys.path.insert(0, str(ROOT / "src"))
    from asfiled.config import load_config, require_test_dsn
    from asfiled.report_basic import write_csv

    test_dsn = require_test_dsn(load_config().test_dsn)
    base = psycopg.conninfo.conninfo_to_dict(test_dsn)["dbname"].removesuffix("_test")
    name = f"{base}_mutation_test"
    dsn = psycopg.conninfo.make_conninfo(test_dsn, dbname=name)
    commit = head()
    outcomes = []
    try:
        for mutant in chosen:
            with psycopg.connect(test_dsn, autocommit=True) as admin:
                admin.execute(f'drop database if exists "{name}" with (force)')
                admin.execute(f'create database "{name}" template template0')
            outcome = drill(mutant, dsn, commit)
            outcomes.append(outcome)
            state = "not planted" if not outcome.planted else "caught"
            if outcome.planted and not outcome.caught:
                state = "SURVIVED"
            print(f"{mutant.name}: {state}. {mutant.change}")
            if outcome.planted:
                print(f"  planted at {outcome.where}; {len(outcome.failed)} tests fail")
                print(f"  first: {outcome.failed[0] if outcome.failed else '-'}")
                if outcome.missed:
                    print(f"  named in TESTING 6 and not failing: {', '.join(outcome.missed)}")
            sys.stdout.flush()
    finally:
        with psycopg.connect(test_dsn, autocommit=True) as admin:
            admin.execute(f'drop database if exists "{name}" with (force)')
    if args.write:
        rows = [
            (
                o.mutant.name,
                o.mutant.change,
                o.where,
                "yes" if o.caught else "no",
                o.failed[0] if o.failed else "",
                len(o.failed),
                " ".join(o.missed),
                commit,
            )
            for o in outcomes
        ]
        header = (
            "mutant", "change", "planted_at", "caught", "first_failing_test", "failing_tests",
            "named_but_not_failing", "commit",
        )  # fmt: skip
        write_csv(ROOT / "reports" / "mutants.csv", header, rows)
    caught = sum(o.caught and not o.missed for o in outcomes)
    print(f"{caught} of {len(outcomes)} mutants caught by every test that TESTING 6 names")
    return 0 if caught == len(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
