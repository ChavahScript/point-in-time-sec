"""Real files: LD-T20 and CK-T1 (SPEC 15 and 17)."""

from __future__ import annotations

import hashlib

import pytest
import spec_support as s

pytestmark = pytest.mark.m2_2

SHA256 = "09d38a3fdea044be2728488ecb000fef8b5220fda805c601d2337afd1da333a8"


@pytest.mark.needs_data
def test_ld_t20_real_zip(db) -> None:
    from asfiled import load
    from asfiled.config import load_config

    path = load_config().data_dir / "raw" / "2009q2.zip"
    if not path.exists():
        pytest.skip("needs data/raw/2009q2.zip")
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    assert found == SHA256, f"reposted: expected {SHA256}, found {found}"
    s.empty(db)
    counts = load.load_zip(db, path, refresh=False).counts
    assert (counts.sub_read, counts.sub_kept) == (22, 19)
    assert (counts.num_read, counts.num_kept) == (3999, 405)
    assert {k: v for k, v in counts.sub_rejected.items() if v} == {"form": 2, "not_us": 1}
    assert {k: v for k, v in counts.num_rejected.items() if v} == {
        "filing_not_kept": 646,
        "tag_not_in_list": 2818,
        "not_us_gaap": 94,
        "segments": 36,
    }


@pytest.mark.parametrize(("now", "flagged"), [(89, True), (90, False), (91, False)])
def test_ck_t1_filings_per_quarter(now: int, flagged: bool) -> None:
    """More than 10% below the same quarter a year earlier; 90 of 100 is exactly 10%."""
    from asfiled.checks import flag_drops

    rows = {row.quarter: row.flagged for row in flag_drops({"2025q2": 100, "2026q2": now})}
    assert rows == {"2025q2": False, "2026q2": flagged}
