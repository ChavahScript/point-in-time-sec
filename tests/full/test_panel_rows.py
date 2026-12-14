"""FS-T7: rows of the real panel again, from the oracle on filings known at the origin (SPEC 19).

Nothing here uses asfiled.panel but the reader of the file. The oracle gets only the filings that
were known at the origin, so a feature that needs a later fact would differ. Labels come from all
filings, one known_date after the other. f11 to f25 come from the raw filings known at the origin
(`expected_codes`, as in FS-T4) and are compared, exactly, with the columns that the harness builds
from the row (`walk.features`, `walk.ridge_features`).
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
import spec_support as s
from panel_support import CODES, expected_codes, expected_features, same
from spec_support import D

pytestmark = [pytest.mark.full_store, pytest.mark.m3_6]
SEED = 20261130
SAMPLE = 300


def test_fs_t7_panel_rows(store, record, tmp_path: Path) -> None:
    from asfiled import panel, walk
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
    raw = walk.features(rows)
    ridge = walk.ridge_features(raw)
    built = [
        dict(zip(CODES, map(float, [*raw[i, 10:22], *ridge[i, 22:25]]), strict=True))
        for i in range(len(rows))
    ]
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
        per_filing = [
            (s.known_date(accepted, filed, closed), accepted, adsh, sic, fye)
            for adsh, accepted, filed, sic, fye in store.execute(
                "select adsh, accepted, filed, sic, fye from raw.filing where cik = %s", (row.cik,)
            )
        ]
        differences += [
            (row.origin, row.cik, name, value, built[number][name])
            for name, value in expected_codes(per_filing, row.origin, wanted).items()
            if value != built[number][name]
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
