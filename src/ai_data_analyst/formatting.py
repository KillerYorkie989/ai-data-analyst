"""Display labels and value formatting. Display only: raw values are used for CSV and SQL."""

import datetime as dt
from typing import Any

import pandas as pd

# Only these names are treated as currency. Other numeric columns are never assumed to be money.
CURRENCY_COLUMNS = frozenset(
    {
        "revenue", "cost", "profit", "unit_price", "total_revenue", "total_profit",
        "total_cost", "monthly_revenue", "monthly_profit", "avg_order_value",
    }
)  # fmt: skip
ACRONYMS = {"id": "ID", "pct": "%", "kpi": "KPI", "sql": "SQL"}


def display_label(name: str) -> str:
    """Map snake_case names to labels (total_revenue -> Total revenue)."""
    words = [w for w in name.split("_") if w]
    if not words:
        return name
    if words[-1].lower() == "pct":
        words = words[:-1] + ["(%)"]
    pieces = [ACRONYMS.get(w.lower(), w.lower()) for w in words]
    text = " ".join(pieces)
    return text[:1].upper() + text[1:]


def is_currency(column: str) -> bool:
    return column.lower() in CURRENCY_COLUMNS


def is_percent(column: str) -> bool:
    lowered = column.lower()
    return lowered.endswith("_pct") or "margin" in lowered or lowered.endswith("percent")


def format_period(value: dt.date) -> str:
    """Month-start dates read as 'Jan 2024'; other dates as ISO."""
    if isinstance(value, dt.datetime) and value.time() != dt.time(0):
        return value.strftime("%Y-%m-%d %H:%M")
    if value.day == 1:
        return value.strftime("%b %Y")
    return value.strftime("%Y-%m-%d")


def format_value(column: str, value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, dt.date):
        return format_period(value)
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        if is_percent(column):
            return f"{value:,.2f}%"
        if is_currency(column):
            sign = "-" if value < 0 else ""
            return f"{sign}${abs(value):,.2f}"
        if isinstance(value, float):
            return f"{value:,.2f}"
        return f"{value:,}"
    return str(value)


def format_table(columns: list[str], rows: list[tuple[Any, ...]]) -> pd.DataFrame:
    """Display frame with readable headers and formatted values (not used for CSV export)."""
    data = [
        [format_value(column, value) for column, value in zip(columns, row, strict=True)]
        for row in rows
    ]
    return pd.DataFrame(data, columns=[display_label(c) for c in columns])
