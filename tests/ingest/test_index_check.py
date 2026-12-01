"""Daily index against the store (CK-10)."""

from __future__ import annotations

import datetime as dt

import pytest

from asfiled import index_check as ix

pytestmark = pytest.mark.m2_7
D = dt.date.fromisoformat
TEXT = """Description:           Daily Index of EDGAR Dissemination Feed by Form Type
Last Data Received:    Aug 29, 2016

Form Type   Company Name                       CIK         Date Filed  File Name
--------------------------------------------------------------------------------
10-K        ACME  WIDGETS INC /DE/             1001        20160829    edgar/data/1001/0000001001-16-000001.txt
10-K/A      ACME WIDGETS INC /DE/              1001        20160829    edgar/data/1001/0000001001-16-000002.txt
10-Q        TWO REGISTRANTS 10 CO              1002        20160829    edgar/data/1002/0000001002-16-000007.txt
10-Q        PARENT OF TWO                      1003        2016-08-29  edgar/data/1003/0000001002-16-000007.txt
10-Q        NOT WANTED                         1004        20160829    edgar/data/1004/0000001004-16-000003.txt
8-K         ACME WIDGETS INC /DE/              1001        20160829    edgar/data/1001/0000001001-16-000004.txt
"""  # noqa: E501


def test_parse_keeps_original_forms() -> None:
    rows = ix.parse(TEXT)
    assert [(row.form, row.cik, row.adsh) for row in rows] == [
        ("10-K", 1001, "0000001001-16-000001"),
        ("10-Q", 1002, "0000001002-16-000007"),
        ("10-Q", 1003, "0000001002-16-000007"),
        ("10-Q", 1004, "0000001004-16-000003"),
    ]


def test_compare_counts_a_filing_once() -> None:
    day = D("2016-08-29")
    wanted = frozenset({1001, 1002, 1003})
    days, missing = ix.compare({day: ix.parse(TEXT)}, wanted, frozenset({"0000001001-16-000001"}))
    assert days == [(day, 3, 2, 1, 1)]
    assert missing == [(day, 1002, "0000001002-16-000007", "10-Q")]


def test_open_days() -> None:
    closed = frozenset({D("2016-09-05")})
    found = ix.open_days(D("2016-09-02"), D("2016-09-07"), closed)
    assert found == [D("2016-09-02"), D("2016-09-06"), D("2016-09-07")]
