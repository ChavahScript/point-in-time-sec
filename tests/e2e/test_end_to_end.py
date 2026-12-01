"""End to end: empty database, migrate, load, dump, twice (E2E-T1, E2E-T1b, E2E-T2).

The dump is compared with the tables of SPEC 8 to 11 here, and its SHA-256 with the committed one.
`uv run python tests/e2e/dump.py` prints a dump, for looking at a difference.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
import spec_support as s
from dump import DATES, TOY_DATES, dump, fill
from spec_support import D, million

pytestmark = pytest.mark.m2_10
HERE = Path(__file__).resolve().parent


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def expected_hash(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8").split()[0]


def built(dsn: str, names: tuple[str, ...], dates: tuple[str, ...]) -> str:
    with psycopg.connect(dsn) as conn:
        fill(conn, names)
    with psycopg.connect(dsn) as conn:
        return dump(conn, dates)


@pytest.mark.needs_sec_fixture
def test_e2e_t1(scratch) -> None:
    text = built(scratch.dsn, s.ALL_FIXTURES, DATES)
    with psycopg.connect(scratch.dsn) as conn:
        check_worked_examples(conn)
        adobe = s.as_of(conn, D("2009-06-30"), [s.ADBE])
        assert len(adobe) == 32
        assert adobe[s.ADBE, "revenue", D("2009-05-31"), 1][0] == 704_673_000
        assert s.as_of(conn, D("2009-06-30"), [s.MSFT]) == {}
    assert sha256(text) == expected_hash("expected.sha256")


def test_e2e_t1b(scratch) -> None:
    text = built(scratch.dsn, s.TOY_FIXTURES, TOY_DATES)
    with psycopg.connect(scratch.dsn) as conn:
        check_worked_examples(conn)
    assert sha256(text) == expected_hash("expected_toy.sha256")


@pytest.mark.needs_sec_fixture
def test_e2e_t2_reverse_order(scratch) -> None:
    text = built(scratch.dsn, tuple(reversed(s.ALL_FIXTURES)), DATES)
    assert sha256(text) == expected_hash("expected.sha256")


def test_e2e_t2_toy_reverse_order(scratch) -> None:
    text = built(scratch.dsn, tuple(reversed(s.TOY_FIXTURES)), TOY_DATES)
    assert sha256(text) == expected_hash("expected_toy.sha256")


def check_worked_examples(conn: psycopg.Connection) -> None:
    """The rows of SPEC 8 to 11 at the dates of the dump."""
    msft, toy, late = D("2018-05-15"), D("2020-06-15"), D("2026-01-15")

    def value(t, cik, fy, fq, item="revenue"):
        row = s.quarter_by_label(conn, t, cik, fy, fq, item)
        return None if row is None else row.reason or row.value

    answers = s.as_of(conn, msft, [s.MSFT])
    assert answers[s.MSFT, "revenue", D("2016-09-30"), 1] == (
        million(21928),
        "0001564590-17-020171",
        D("2017-10-26"),
        D("2017-10-26"),
        D("2016-10-20"),
        2,
    )
    assert answers[s.MSFT, "revenue", D("2017-06-30"), 4][0] == million(89950)
    fourth = s.quarter_by_label(conn, msft, s.MSFT, 2017, 4)
    assert (fourth.value, fourth.value_since, fourth.mixed_basis) == (
        million(23317),
        D("2017-08-02"),
        True,
    )
    assert s.ttm(conn, msft, [s.MSFT], "revenue")[s.MSFT] == s.T12(
        s.MSFT, D("2018-03-31"), million(103592), "sum4", million(99259), True, None
    )
    # Toy A, last line of SPEC 10.4
    expected = [98, 110, 120, "basis_unknown", 90]
    labels = [(2019, 1), (2019, 2), (2019, 3), (2019, 4), (2020, 1)]
    assert [value(toy, 1, *label) for label in labels] == expected
    cash = [value(toy, 1, *label, "operating_cash_flow") for label in labels]
    assert cash == [10, 15, 20, 25, 8]
    assert s.ttm(conn, toy, [1], "revenue")[1].reason == "missing_quarter"
    # Companies 2 to 5
    assert [value(toy, 2, 2020, fq) for fq in (1, 4)] == [50, "missing_ytd"]
    assert s.ttm(conn, toy, [2], "revenue")[2].value == Decimal(230)
    assert [value(toy, 3, 2019, fq) for fq in (1, 2)] == [12, 12]
    assert [value(toy, 5, 2019, fq) for fq in (3, 4)] == [100, 100]
    assert [value(late, 5, *label) for label in
            ((2019, 3), (2019, 4), (2020, 3), (2020, 4), (2021, 3))] == [
        100, "basis_unknown", 60, "basis_unknown", 60,
    ]  # fmt: skip
    # Adobe, SPEC 10.3 and 11
    assert value(late, s.ADBE, 2025, 4) == million(6194)
    assert value(late, s.ADBE, 2024, 4) == million(5606)
    assert s.ttm(conn, late, [s.ADBE], "revenue")[s.ADBE] == s.T12(
        s.ADBE, D("2025-11-30"), million(23769), "fy", None, False, None
    )
