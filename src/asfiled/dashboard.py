"""Static site from the committed tables of reports/ (`asfiled dashboard`).

The site is `index.html` plus the Plotly bundle that ships with the pinned `plotly` package. Every
plotted number is a cell of a CSV file, passed through unchanged: nothing is rounded, scaled or
recomputed on the way, so a test can compare each plotted value with its cell. The output depends
only on the CSV files and on the pinned package (sorted keys, no random ids, no time stamps).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import plotly
import plotly.graph_objects as go

from asfiled.config import ROOT, Config, UsageError

REPORTS = ROOT / "reports"
SITE = ROOT / "site"
BUNDLE = "plotly.min.js"

CLOCKS = ("period_end", "plus_45_90", "latest_value", "both")
CLOCK_LABELS = {
    "period_end": "period end",
    "plus_45_90": "period end + 45 or 90 days",
    "latest_value": "latest value",
    "both": "period end and latest value",
}
MODELS = ("last_year", "growth", "foster", "ridge", "trees")
MODEL_LABELS = {
    "last_year": "same quarter last year",
    "growth": "same quarter times latest growth",
    "foster": "Foster AR(1)",
    "ridge": "ridge (primary)",
    "trees": "gradient-boosted trees",
}
# Okabe-Ito: distinguishable with the common kinds of colour blindness.
MODEL_COLORS = {
    "last_year": "#7f7f7f",
    "growth": "#e69f00",
    "foster": "#56b4e9",
    "ridge": "#0072b2",
    "trees": "#d55e00",
}
COMPONENT_COLORS = {
    "early_period": "#d55e00",
    "late_period": "#56b4e9",
    "other_value": "#e69f00",
}
INK = "#1f2933"
GRID = "#d9dee3"
SOURCES = (
    "leak.csv",
    "leak_items.csv",
    "backtest_overall.csv",
    "backtest_coverage.csv",
    "backtest_difference.csv",
    "backtest_year.csv",
    "backtest_sector.csv",
    "cohort_counts.csv",
)


def read_table(reports: Path, name: str) -> list[dict[str, str]]:
    """Rows of one CSV file; a missing file says how to make it."""
    path = reports / name
    if not path.is_file():
        raise UsageError(f"{path} is missing; the dashboard reads the committed tables of reports/")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def number(cell: str) -> float | None:
    """A cell as a float, or None for an empty cell (a group too small to be scored)."""
    return None if cell == "" else float(cell)


def integer(cell: str) -> int:
    return int(cell)


def column(rows: Sequence[dict[str, str]], name: str, kind: Callable[[str], Any] = number) -> list:
    return [kind(row[name]) for row in rows]


def layout(title: str, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "title": {"text": title, "x": 0, "xanchor": "left", "font": {"size": 15}},
        "font": {"family": "system-ui, -apple-system, Segoe UI, sans-serif", "color": INK},
        "paper_bgcolor": "#ffffff",
        "plot_bgcolor": "#ffffff",
        "margin": {"l": 70, "r": 20, "t": 60, "b": 70},
        "legend": {"orientation": "h", "y": -0.25},
        "xaxis": {"gridcolor": GRID, "linecolor": GRID, "automargin": True},
        "yaxis": {"gridcolor": GRID, "linecolor": GRID, "automargin": True},
        "hoverlabel": {"font": {"size": 13}},
    }
    for key, value in extra.items():
        base[key] = base[key] | value if isinstance(value, dict) and key in base else value
    return base


def figure(traces: Sequence[Any], chart: str, title: str, **extra: Any) -> go.Figure:
    """A figure whose traces carry fixed ids, so that two builds give the same bytes."""
    result = go.Figure(layout=layout(title, **extra))
    for position, trace in enumerate(traces):
        trace.uid = f"{chart}-{position}"
        result.add_trace(trace)
    return result


def leak_components(reports: Path) -> go.Figure:
    rows = {row["clock"]: row for row in read_table(reports, "leak.csv")}
    ordered = [rows[clock] for clock in CLOCKS]
    labels = [CLOCK_LABELS[clock] for clock in CLOCKS]
    traces = [
        go.Bar(
            name=name.replace("_", " "),
            x=labels,
            y=column(ordered, name, integer),
            customdata=column(ordered, "cells", integer),
            marker={"color": COMPONENT_COLORS[name]},
            hovertemplate="%{x}<br>" + name + ": %{y:,} of %{customdata:,} month-end cells"
            "<extra></extra>",
        )
        for name in ("early_period", "late_period", "other_value")
    ]
    return figure(
        traces,
        "leak_components",
        "Answers that differ from the known-at answer, by shortcut",
        barmode="stack",
        yaxis={"title": {"text": "month-end cells"}, "tickformat": ","},
    )


def leak_days(reports: Path) -> go.Figure:
    rows = {row["clock"]: row for row in read_table(reports, "leak.csv")}
    ordered = [rows[clock] for clock in CLOCKS]
    labels = [CLOCK_LABELS[clock] for clock in CLOCKS]
    colors = {"median_days_early": "#0072b2", "p90_days_early": "#d55e00"}
    names = {"median_days_early": "median", "p90_days_early": "90th percentile"}
    traces = [
        go.Bar(
            name=names[name],
            x=labels,
            y=column(ordered, name),
            marker={"color": colors[name]},
            hovertemplate="%{x}<br>" + names[name] + ": %{y} days<extra></extra>",
        )
        for name in ("median_days_early", "p90_days_early")
    ]
    return figure(
        traces,
        "leak_days",
        "How early a shortcut shows a fact, in days",
        barmode="group",
        yaxis={"title": {"text": "days before the fact was filed"}},
    )


def leak_items(reports: Path) -> go.Figure:
    rows = read_table(reports, "leak_items.csv")
    groups = list(dict.fromkeys(row["items"] for row in rows))
    lookup = {(row["items"], row["clock"]): row for row in rows}
    z = [
        [number(lookup[group, clock]["median_days_early"]) for clock in CLOCKS] for group in groups
    ]
    trace = go.Heatmap(
        x=[CLOCK_LABELS[clock] for clock in CLOCKS],
        y=[group.replace("_", " ") for group in groups],
        z=z,
        text=z,
        texttemplate="%{text}",
        colorscale="Blues",
        colorbar={"title": {"text": "days"}},
        hovertemplate="%{y}, %{x}<br>median %{z} days early<extra></extra>",
    )
    return figure(
        [trace],
        "leak_items",
        "Median days early by statement and shortcut",
        yaxis={"autorange": "reversed"},
    )


def backtest_mase(reports: Path) -> go.Figure:
    rows = read_table(reports, "backtest_overall.csv")
    samples = list(dict.fromkeys(row["sample"] for row in rows))
    lookup = {(row["sample"], row["model"]): row for row in rows}
    traces = [
        go.Bar(
            name=sample.replace("_", " "),
            x=[MODEL_LABELS[model] for model in MODELS],
            y=[number(lookup[sample, model]["mase"]) for model in MODELS],
            marker={"color": ["#0072b2", "#56b4e9"][position]},
            hovertemplate="%{x}<br>MASE %{y}<extra></extra>",
        )
        for position, sample in enumerate(samples)
    ]
    return figure(
        traces,
        "backtest_mase",
        "Back-test error (MASE) by model; 1.0 is the in-sample error of the one-line rule",
        barmode="group",
        yaxis={"title": {"text": "MASE (lower is better)"}, "rangemode": "tozero"},
    )


def intervals_trace(
    name: str, labels: list[str], lows: list[float], highs: list[float], color: str, width: int
) -> go.Scatter:
    """One line segment per label from `lo` to `hi`; None breaks the line between labels."""
    xs: list[str | None] = []
    ys: list[float | None] = []
    for label, low, high in zip(labels, lows, highs, strict=True):
        xs += [label, label, None]
        ys += [low, high, None]
    return go.Scatter(
        name=name,
        x=xs,
        y=ys,
        mode="lines",
        line={"color": color, "width": width},
        hoverinfo="skip",
    )


def backtest_coverage(reports: Path) -> go.Figure:
    rows = read_table(reports, "backtest_coverage.csv")
    labels = [MODEL_LABELS[row["model"]] for row in rows]
    nominal = column(rows, "nominal")
    traces = [
        intervals_trace(
            "95% interval", labels, column(rows, "lo"), column(rows, "hi"), "#9aa5b1", 6
        ),
        go.Scatter(
            name="measured coverage",
            x=labels,
            y=column(rows, "coverage"),
            mode="markers",
            marker={"size": 11, "color": [MODEL_COLORS[row["model"]] for row in rows]},
            hovertemplate="%{x}<br>coverage %{y}<extra></extra>",
        ),
        go.Scatter(
            name="nominal level",
            x=labels,
            y=nominal,
            mode="lines",
            line={"color": INK, "dash": "dash", "width": 1.5},
            hovertemplate="nominal %{y}<extra></extra>",
        ),
    ]
    return figure(
        traces,
        "backtest_coverage",
        "Share of outcomes inside the 80% interval, with a bootstrap interval",
        yaxis={"title": {"text": "coverage"}, "range": [0.7, 0.9], "tickformat": ".0%"},
    )


def backtest_difference(reports: Path) -> go.Figure:
    rows = read_table(reports, "backtest_difference.csv")
    labels = [MODEL_LABELS.get(row["model"], row["model"]) for row in rows]
    traces = [
        intervals_trace(
            "95% interval, blocks of 4 origins",
            labels,
            column(rows, "lo_blocks_of_4"),
            column(rows, "hi_blocks_of_4"),
            "#cbd2d9",
            10,
        ),
        intervals_trace(
            "95% interval, two-way", labels, column(rows, "lo"), column(rows, "hi"), "#7b8794", 5
        ),
        go.Scatter(
            name="point estimate",
            x=labels,
            y=column(rows, "point"),
            mode="markers",
            marker={"size": 11, "color": "#0072b2"},
            hovertemplate="%{x}<br>point %{y}<extra></extra>",
        ),
    ]
    return figure(
        traces,
        "backtest_difference",
        "Gain over last year's quarter: error of the rule minus error of the model",
        yaxis={"title": {"text": "scaled error saved (above 0: model better)"}, "zeroline": True},
    )


def backtest_year(reports: Path) -> go.Figure:
    rows = read_table(reports, "backtest_year.csv")
    traces = []
    for model in MODELS:
        mine = sorted((row for row in rows if row["model"] == model), key=lambda r: r["year"])
        traces.append(
            go.Scatter(
                name=MODEL_LABELS[model],
                x=column(mine, "year", int),
                y=column(mine, "mase"),
                mode="lines+markers",
                line={"color": MODEL_COLORS[model], "width": 3 if model == "ridge" else 1.8},
                marker={"size": 6},
                hovertemplate=MODEL_LABELS[model] + "<br>%{x}: MASE %{y}<extra></extra>",
            )
        )
    return figure(
        traces,
        "backtest_year",
        "MASE by year of the origin",
        xaxis={"title": {"text": "year of the forecast origin"}, "dtick": 1},
        yaxis={"title": {"text": "MASE (lower is better)"}, "rangemode": "tozero"},
    )


def backtest_sector(reports: Path) -> go.Figure:
    rows = read_table(reports, "backtest_sector.csv")
    sectors = sorted({row["sector"] for row in rows})
    lookup = {(row["sector"], row["model"]): row for row in rows}
    z = [
        [
            number(lookup[sector, model]["mase"]) if (sector, model) in lookup else None
            for sector in sectors
        ]
        for model in MODELS
    ]
    trace = go.Heatmap(
        x=[sector.replace("_", " ") for sector in sectors],
        y=[MODEL_LABELS[model] for model in MODELS],
        z=z,
        text=z,
        texttemplate="%{text:.3f}",
        colorscale="Blues",
        reversescale=True,
        colorbar={"title": {"text": "MASE"}},
        hovertemplate="%{y}<br>%{x}: MASE %{z}<extra></extra>",
    )
    return figure(
        [trace],
        "backtest_sector",
        "MASE by sector and model",
        yaxis={"autorange": "reversed"},
        margin={"l": 190, "b": 110},
    )


def cohort_funnel(reports: Path) -> go.Figure:
    rows = read_table(reports, "cohort_counts.csv")
    outcomes = ("CO-1", "CO-3", "CO-4", "CO-5", "CO-6", "eligible")
    palette = ["#999999", "#e69f00", "#56b4e9", "#009e73", "#cc79a7", "#0072b2"]
    traces = []
    for outcome, color in zip(outcomes, palette, strict=True):
        mine = sorted(
            (row for row in rows if row["outcome"] == outcome), key=lambda r: r["cohort_date"]
        )
        traces.append(
            go.Scatter(
                name="eligible" if outcome == "eligible" else f"fails {outcome}",
                x=column(mine, "cohort_date", str),
                y=column(mine, "companies", integer),
                mode="lines+markers",
                line={"color": color, "width": 3 if outcome == "eligible" else 1.8},
                marker={"size": 5},
                hovertemplate=outcome + "<br>%{x}: %{y:,} companies<extra></extra>",
            )
        )
    return figure(
        traces,
        "cohort_funnel",
        "Companies by the first cohort rule they fail, per cohort date",
        yaxis={"title": {"text": "companies"}, "tickformat": ","},
    )


CHARTS: tuple[tuple[str, str, str, tuple[str, ...], Callable[[Path], go.Figure]], ...] = (
    (
        "leak",
        "leak_components",
        "Each shortcut is compared with the known-at answer on {cells} month-end cells. "
        "A bar is the number of cells where the shortcut answers differently, split into a period "
        "that is too early, too late, or the same period with another value.",
        ("leak.csv",),
        leak_components,
    ),
    (
        "leak",
        "leak_days",
        "For facts a shortcut shows too early: the median and the 90th percentile of the days "
        "between the day the shortcut shows the fact and the day it was filed (for the "
        "latest-value rule, the days until the value was replaced).",
        ("leak.csv",),
        leak_days,
    ),
    (
        "leak",
        "leak_items",
        "The same median in days, by the statement an item belongs to: income statement, cash "
        "flow and balance sheet.",
        ("leak_items.csv",),
        leak_items,
    ),
    (
        "backtest",
        "backtest_mase",
        "MASE of the five models on the common sample of company-quarters, and again without the "
        "origins of 2020. Lower is better; a value below the last-year bar beats the baseline.",
        ("backtest_overall.csv",),
        backtest_mase,
    ),
    (
        "backtest",
        "backtest_difference",
        "How much scaled error each model saves against the same quarter last year. The thick grey "
        "line is the two-way bootstrap interval and the thin pale line the interval that resamples "
        "blocks of four origins; the dot is the point estimate.",
        ("backtest_difference.csv",),
        backtest_difference,
    ),
    (
        "backtest",
        "backtest_coverage",
        "How often the realised revenue fell inside the model's 80% interval. The dashed line is "
        "the nominal 80%; each segment is the bootstrap interval of the measured share.",
        ("backtest_coverage.csv",),
        backtest_coverage,
    ),
    (
        "backtest",
        "backtest_year",
        "MASE of each model for the origins of each year; 2020 is the year in which every model "
        "is worst.",
        ("backtest_year.csv",),
        backtest_year,
    ),
    (
        "backtest",
        "backtest_sector",
        "MASE by sector and model; darker is better. A blank cell is a group too small "
        "to be scored.",
        ("backtest_sector.csv",),
        backtest_sector,
    ),
    (
        "cohort",
        "cohort_funnel",
        "For each cohort date, how many companies are dropped by the first rule they fail "
        "(CO-1 no recent 10-K, CO-3 refused revenue quarter, CO-4 too short a revenue "
        "history, CO-5 revenue too small, CO-6 several registrants in one filing) and how many "
        "are eligible.",
        ("cohort_counts.csv",),
        cohort_funnel,
    ),
)
SECTIONS = {
    "leak": (
        "Leak table",
        "Four ways to date a fact (the period end, the period end plus the filing deadline, the "
        "latest restated value, and both of the first and the last) against what had been filed on "
        "each month end of the window of the command in the README.",
    ),
    "backtest": (
        "Back-test",
        "Walk-forward forecasts of the next quarter's revenue at {origins} quarterly origins, "
        "scored on the common sample of company-quarters where all five models have a forecast "
        "and the outcome is known.",
    ),
    "cohort": (
        "Cohorts",
        "{cohorts} cohorts, one per 30 September.",
    ),
}


def figure_json(chart: go.Figure) -> str:
    """Compact JSON with sorted keys; `</` is escaped so that it cannot end the script tag."""
    data = chart.to_plotly_json()
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return text.replace("</", "<\\/")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


STYLE = """
:root { color-scheme: light; --ink: #1f2933; --muted: #52606d; --line: #d9dee3; --bg: #f5f7fa; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 980px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h2 { font-size: 1.2rem; margin: 40px 0 4px; }
p { margin: 4px 0 12px; }
.lead, .note, figcaption { color: var(--muted); }
figure { margin: 16px 0 24px; padding: 12px; background: #fff; border: 1px solid var(--line);
  border-radius: 6px; }
.chart { width: 100%; height: 420px; }
figcaption { font-size: 0.9rem; margin-top: 8px; }
code { font-size: 0.85em; }
table { border-collapse: collapse; font-size: 0.85rem; }
td, th { border-bottom: 1px solid var(--line); padding: 2px 10px 2px 0; text-align: left; }
@media (max-width: 600px) { .chart { height: 360px; } }
"""

SCRIPT = """
for (const node of document.querySelectorAll('script[type="application/json"]')) {
  const spec = JSON.parse(node.textContent);
  const target = document.getElementById(node.dataset.target);
  Plotly.newPlot(target, spec.data, spec.layout, {responsive: true, displaylogo: false});
}
"""


def counts_in_text(reports: Path) -> dict[str, str]:
    """The numbers that the captions mention, read from the same tables."""
    leak = {row["clock"]: row for row in read_table(reports, "leak.csv")}
    origins = read_table(reports, "backtest_coverage.csv")[0]["n_origins"]
    dates = {row["cohort_date"] for row in read_table(reports, "cohort_counts.csv")}
    return {
        "cells": f"{int(leak['period_end']['cells']):,}",
        "origins": f"{int(origins):,}",
        "cohorts": f"{len(dates):,}",
    }


def render(reports: Path) -> str:
    """The page as text. Charts are built first, so that a missing file fails before any output."""
    words = counts_in_text(reports)
    built = [
        (section, chart, text.format(**words), files, make(reports))
        for section, chart, text, files, make in CHARTS
    ]
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Point-in-Time SEC Financials: results</title>",
        f"<style>{STYLE}</style>",
        "</head>",
        "<body>",
        "<main>",
        "<h1>Point-in-Time SEC Financials: results</h1>",
        '<p class="lead">Charts of the committed tables in <code>reports/</code>. Every plotted '
        "value is a cell of the named file; hover for the number.</p>",
    ]
    current = None
    for section, chart, text, files, fig in built:
        if section != current:
            title, intro = SECTIONS[section]
            intro = intro.format(**words)
            parts += [f"<h2>{html.escape(title)}</h2>", f'<p class="note">{html.escape(intro)}</p>']
            current = section
        label = html.escape(fig.layout.title.text)
        source = ", ".join(f"<code>reports/{name}</code>" for name in files)
        parts += [
            "<figure>",
            f'<div id="{chart}" class="chart" role="img" aria-label="{label}"></div>',
            f"<figcaption>{html.escape(text)} Source: {source}.</figcaption>",
            f'<script type="application/json" id="spec-{chart}" data-target="{chart}">'
            f"{figure_json(fig)}</script>",
            "</figure>",
        ]
    parts += ["<h2>Source files</h2>", "<table><tr><th>file</th><th>SHA-256</th></tr>"]
    for name in SOURCES:
        digest = sha256(reports / name)
        parts.append(f"<tr><td><code>reports/{name}</code></td><td><code>{digest}</code></td></tr>")
    parts += [
        "</table>",
        '<p class="note">Made by <code>uv run asfiled dashboard</code>. The same files give the '
        "same page, byte for byte.</p>",
        "</main>",
        f'<script src="{BUNDLE}"></script>',
        f"<script>{SCRIPT}</script>",
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(parts)


def bundle_path() -> Path:
    return Path(plotly.__file__).resolve().parent / "package_data" / BUNDLE


def build(reports: Path = REPORTS, out: Path = SITE) -> list[Path]:
    """Write index.html and the Plotly bundle into `out`; returns the paths written."""
    page = render(reports)
    out.mkdir(parents=True, exist_ok=True)
    index = out / "index.html"
    index.write_text(page, encoding="utf-8", newline="\n")
    bundle = out / BUNDLE
    bundle.write_bytes(bundle_path().read_bytes())
    return [index, bundle]


def run_dashboard(args: argparse.Namespace, config: Config) -> int:
    """`dashboard [--reports DIR] [--out DIR]`: the static site, nothing is published."""
    written = build(args.reports, args.out)
    for path in written:
        print(f"{path} {path.stat().st_size:,} bytes sha256 {sha256(path)[:16]}")
    return 0
