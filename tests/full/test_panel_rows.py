"""FS-T7: rows of the real panel again, from the oracle on filings known at the origin (SPEC 19).

Nothing here uses asfiled.panel but the reader of the file. The oracle gets only the filings that
were known at the origin, so a feature that needs a later fact would differ. Labels come from all
filings, one known_date after the other.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import random
from pathlib import Path

import pytest
import spec_support as s
from spec_support import D

pytestmark = [pytest.mark.full_store, pytest.mark.m3_6]
SEED = 20261130
SAMPLE = 300


def clip(value: float) -> float:
    return max(-5.0, min(5.0, value))


def expected_features(quarters: dict, answers: dict, cik: int) -> dict[str, object]:
    """The columns of one row from the quarters and the as_of answers at the origin."""

    def value(item: str, day: dt.date) -> float | None:
        found = quarters.get((cik, item, day))
        return None if found is None or found.value is None else float(found.value)

    last = max(day for (_, item, day), q in quarters.items() if item == "revenue" and q.value)
    year_ago = s.month_end(last, -12)
    y: list[float] = []
    while (number := value("revenue", s.month_end(last, -3 * len(y)))) is not None:
        y.append(number)
    changes = [abs(y[k] - y[k + 4]) for k in range(len(y) - 4)][:16]
    scale = sum(changes) / len(changes)

    def change(item: str) -> float | None:
        now, before = value(item, last), value(item, year_ago)
        return None if now is None or before is None or y[0] <= 0 else clip((now - before) / y[0])

    margin = None
    now, before = value("operating_income", last), value("operating_income", year_ago)
    if now is not None and before is not None and y[0] > 0 and y[4] > 0:
        margin = clip(now / y[0] - before / y[4])
    newest = quarters[cik, "revenue", last]
    length = 1 if newest.method == "reported" else newest.fq
    row: dict[str, object] = {f"f{k + 1}": clip((y[k] - y[k + 4]) / scale) for k in range(4)}
    row |= {
        "f5": clip((sum(y[:4]) - sum(y[4:8])) / sum(y[4:8])),
        "f6": change("receivables"),
        "f7": change("inventory"),
        "f8": margin,
        "f9": math.log10(sum(y[:4])),
        "f10": float((answers[cik, "revenue", last, length][4] - last).days),
        "scale": scale,
        "last_year": y[3],
        "n_quarters": len(y),
        "last_quarter_end": last,
        "target_end": s.month_end(last, 3),
    }
    return row


def same(a: object, b: object) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def test_fs_t7_panel_rows(store, record, tmp_path: Path) -> None:
    from asfiled import panel
    from asfiled.config import load_config
    from asfiled.core import oracle
    from asfiled.fixture import export_oracle

    config = load_config()
    path = panel.panel_file(config, D("2026-10-10"))
    if not path.exists():
        pytest.skip("the panel is not built yet (asfiled panel build)")
    through = D(json.loads((panel.panel_dir(config) / "meta.json").read_text())["through"])
    closed = frozenset(row[0] for row in store.execute("select day from ref.closed_day").fetchall())
    rows = random.Random(SEED + 7).sample(panel.read_panel(path), SAMPLE)
    differences, labels = [], 0
    for number, row in enumerate(rows):
        folder = tmp_path / str(number)
        export_oracle(store, [row.cik], folder)
        filings, facts = oracle.read_fsds(folder, s.ITEM_TAGS)
        everything = oracle.Oracle(filings, facts, s.ITEM_TAGS, closed)
        early = {f.adsh for f in filings if everything.known_date(f.adsh) <= row.origin}
        at_origin = oracle.Oracle(
            [f for f in filings if f.adsh in early],
            [f for f in facts if f.adsh in early],
            s.ITEM_TAGS,
            closed,
        )
        wanted = expected_features(
            s.oracle_quarters(at_origin.quarters(row.origin, [row.cik])),
            at_origin.as_of(row.origin, [row.cik]),
            row.cik,
        )
        differences += [
            (row.origin, row.cik, name, value, getattr(row, name))
            for name, value in wanted.items()
            if not same(value, getattr(row, name))
        ]
        label = None
        for day in sorted({everything.known_date(f.adsh) for f in filings}):
            found = s.oracle_quarters(everything.quarters(day, [row.cik])).get(
                (row.cik, "revenue", row.target_end)
            )
            if day <= through and found is not None and found.value is not None:
                label = (float(found.value), day)
                break
        if label is not None and (label[1] <= row.origin or label[0] <= 0):
            label = None
        labels += label is not None
        if label != (None if row.label is None else (row.label, row.label_known)):
            differences.append((row.origin, row.cik, "label", label, row.label))
    record("FS-T7", "rows", len(rows))
    record("FS-T7", "labels", labels)
    record("FS-T7", "differences", len(differences))
    assert differences == []
