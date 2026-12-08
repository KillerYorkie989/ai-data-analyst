"""Chart validation against real result columns and types, and Plotly figure construction."""

import datetime as dt
from dataclasses import dataclass
from typing import Any

import pandas as pd
import plotly.express as px
from plotly.graph_objects import Figure

from ai_data_analyst.formatting import display_label, is_currency, is_percent
from ai_data_analyst.llm import ChartType

NUMERIC = "numeric"
TEMPORAL = "temporal"
CATEGORICAL = "categorical"
MAX_BAR_CATEGORIES = 50
MAX_PIE_SLICES = 8


@dataclass(frozen=True)
class ChartSpec:
    type: ChartType
    x: str | None = None
    y: str | None = None
    fallback_reason: str | None = None


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def column_kind(values: list[Any]) -> str:
    present = [v for v in values if v is not None]
    if not present:
        return CATEGORICAL
    if all(_is_number(v) for v in present):
        return NUMERIC
    if all(isinstance(v, dt.date) for v in present):
        return TEMPORAL
    return CATEGORICAL


def validate_chart(
    chart_type: ChartType,
    x: str | None,
    y: str | None,
    columns: list[str],
    rows: list[tuple[Any, ...]],
) -> ChartSpec:
    """Return the requested chart if it fits the data, otherwise a table fallback."""

    def fallback(reason: str) -> ChartSpec:
        return ChartSpec("table", fallback_reason=reason)

    if chart_type == "table":
        return ChartSpec("table")
    if not rows:
        return fallback("The query returned no rows to chart.")

    kinds = {col: column_kind([row[i] for row in rows]) for i, col in enumerate(columns)}

    if chart_type == "kpi":
        numeric = [c for c, k in kinds.items() if k == NUMERIC]
        if len(rows) == 1 and numeric:
            return ChartSpec("kpi", y=y if y in numeric else numeric[0])
        return fallback("A KPI needs a single row with a numeric value.")

    if x not in kinds or y not in kinds or x == y:
        return fallback("Chart columns do not exist in the query result.")
    if kinds[y] != NUMERIC:
        return fallback("The chart value column is not numeric.")

    if chart_type == "bar":
        if kinds[x] == NUMERIC:
            return fallback("A bar chart needs a category column on the x-axis.")
        if len(rows) > MAX_BAR_CATEGORIES:
            return fallback("Too many categories for a bar chart.")
        return ChartSpec("bar", x, y)
    if chart_type == "line":
        if kinds[x] == CATEGORICAL:
            return fallback("A line chart needs a date or numeric x-axis.")
        if len(rows) < 2:
            return fallback("A line chart needs at least two points.")
        return ChartSpec("line", x, y)
    if chart_type == "scatter":
        if kinds[x] != NUMERIC or len(rows) < 2:
            return fallback("A scatter plot needs two numeric columns and at least two rows.")
        return ChartSpec("scatter", x, y)
    if chart_type == "pie":
        values = [row[columns.index(y)] for row in rows]
        if kinds[x] == NUMERIC or not 2 <= len(rows) <= MAX_PIE_SLICES:
            return fallback("A pie chart needs categories and 2 to 8 slices.")
        if any(v < 0 for v in values) or sum(values) <= 0:
            return fallback("Pie slices must be non-negative with a positive total.")
        return ChartSpec("pie", x, y)
    return fallback("Unsupported chart type.")


def build_figure(spec: ChartSpec, columns: list[str], rows: list[tuple[Any, ...]]) -> Figure | None:
    """Build a Plotly figure from a validated spec. Never executes model-generated code.

    Returns None for kpi and table specs, which the UI renders without a figure.
    """
    if spec.type in ("kpi", "table"):
        return None
    frame = pd.DataFrame(rows, columns=columns)
    x_label = display_label(spec.x or "")
    y_label = display_label(spec.y or "")
    if spec.type == "bar":
        figure = px.bar(frame, x=spec.x, y=spec.y)
        title = f"{y_label} by {x_label}"
    elif spec.type == "line":
        figure = px.line(frame, x=spec.x, y=spec.y, markers=True)
        title = f"{y_label} over time"
    elif spec.type == "scatter":
        figure = px.scatter(frame, x=spec.x, y=spec.y)
        title = f"{y_label} vs {x_label}"
    elif spec.type == "pie":
        figure = px.pie(frame, names=spec.x, values=spec.y)
        title = f"Share of {y_label} by {x_label}"
    else:
        raise ValueError(f"No figure for chart type {spec.type!r}")

    figure.update_layout(
        title={"text": title, "x": 0},
        height=420,
        margin={"l": 20, "r": 20, "t": 60, "b": 20},
    )
    if spec.type != "pie":
        figure.update_xaxes(title_text=x_label)
        figure.update_yaxes(title_text=y_label)
        if is_currency(spec.y or ""):
            figure.update_yaxes(tickformat="$,.0f")
        elif is_percent(spec.y or ""):
            figure.update_yaxes(ticksuffix="%")
    return figure
