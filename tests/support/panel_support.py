"""Panel rows for tests: invented rows for the harness, the lock and the score, and the columns of a
real row computed again from the oracle's answers (SPEC 19)."""

from __future__ import annotations

import datetime as dt
import math
import random
from collections.abc import Sequence
from typing import Any

import spec_support as s
from spec_support import D


def invented_rows(
    origins: Sequence[dt.date], per_origin: int, seed: int = 1, wait: int = 60
) -> list[Any]:
    """Panel rows with a little signal in f1, known labels, and 20 past quarters each."""
    from asfiled import panel

    rng = random.Random(seed)
    rows = []
    for origin in origins:
        for number in range(per_origin):
            cik = 1000 + number
            level = 1000.0 + 10 * number
            y = tuple(level + 5 * i + rng.gauss(0, 30) for i in range(20))
            scale = sum(abs(y[i] - y[i - 4]) for i in range(4, 20)) / 16
            f1 = (y[-1] - y[-5]) / scale
            label = y[-4] + scale * (0.5 * f1 + rng.gauss(0, 0.5))
            rows.append(
                panel.PanelRow(
                    origin=origin,
                    cik=cik,
                    cohort=panel.cohort_in_force(origin),
                    name=f"C{cik}",
                    sector=panel.SECTORS[number % 8],
                    size_group=("small", "mid", "large")[number % 3],
                    last_quarter_end=s.month_end(origin, -4),
                    target_end=s.month_end(origin, -1),
                    target_fy=origin.year,
                    target_fq=1 + number % 4,
                    n_quarters=20,
                    scale=scale,
                    last_year=y[-4],
                    y=y,
                    f1=f1,
                    f2=rng.gauss(0, 1),
                    f3=rng.gauss(0, 1),
                    f4=rng.gauss(0, 1),
                    f5=rng.gauss(0, 0.1),
                    f6=None if number % 5 == 0 else rng.gauss(0, 0.1),
                    f7=None if number % 3 == 0 else rng.gauss(0, 0.1),
                    f8=rng.gauss(0, 0.1),
                    f9=math.log10(sum(y[-4:])),
                    f10=40.0,
                    features_known=origin - dt.timedelta(days=5),
                    label=label,
                    label_known=origin + dt.timedelta(days=wait),
                    label_reason="",
                )
            )
    return rows


def origins_from(first: str, n: int) -> list[dt.date]:
    from asfiled import panel

    return panel.grid_origins(D(first), D("2027-04-10"))[:n]


def quick(**changes: Any) -> Any:
    """Limits lowered for tests only (SPEC 23, TESTING P10)."""
    from asfiled import walk

    return walk.Settings(**({"min_train": 20, "min_fit": 15, "min_interval": 20} | changes))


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
