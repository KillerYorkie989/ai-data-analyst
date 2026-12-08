"""Deterministic offline provider. Makes no network calls and needs no credentials."""

import datetime as dt
from typing import Any

from ai_data_analyst.formatting import display_label, format_value
from ai_data_analyst.llm import Completion, Insight, QueryPlan, Usage

_DEMO_PLANS: list[tuple[tuple[str, ...], QueryPlan]] = [
    (
        ("margin",),
        QueryPlan(
            clarification_needed=False,
            clarification_question=None,
            sql=(
                "SELECT SUM(profit) AS total_profit, SUM(revenue) AS total_revenue, "
                "ROUND(SUM(profit) * 100.0 / SUM(revenue), 2) AS profit_margin_pct "
                "FROM dataset"
            ),
            explanation="Sums profit and revenue across all rows and divides for the margin.",
            chart_type="kpi",
            chart_x=None,
            chart_y="profit_margin_pct",
        ),
    ),
    (
        ("month",),
        QueryPlan(
            clarification_needed=False,
            clarification_question=None,
            sql=(
                "SELECT date_trunc('month', order_date) AS month, "
                "SUM(revenue) AS monthly_revenue FROM dataset GROUP BY 1 ORDER BY 1"
            ),
            explanation="Groups revenue by calendar month to show the trend over time.",
            chart_type="line",
            chart_x="month",
            chart_y="monthly_revenue",
        ),
    ),
    (
        ("customer",),
        QueryPlan(
            clarification_needed=False,
            clarification_question=None,
            sql=(
                "SELECT customer, SUM(revenue) AS total_revenue FROM dataset "
                "GROUP BY customer ORDER BY total_revenue DESC LIMIT 10"
            ),
            explanation="Ranks customers by total revenue and keeps the top ten.",
            chart_type="bar",
            chart_x="customer",
            chart_y="total_revenue",
        ),
    ),
    (
        ("profit", "categor"),
        QueryPlan(
            clarification_needed=False,
            clarification_question=None,
            sql=(
                "SELECT product_category, SUM(profit) AS total_profit FROM dataset "
                "GROUP BY product_category ORDER BY total_profit DESC"
            ),
            explanation="Sums profit by product category and ranks the categories.",
            chart_type="bar",
            chart_x="product_category",
            chart_y="total_profit",
        ),
    ),
    (
        ("region",),
        QueryPlan(
            clarification_needed=False,
            clarification_question=None,
            sql=(
                "SELECT region, SUM(revenue) AS total_revenue FROM dataset "
                "GROUP BY region ORDER BY total_revenue DESC"
            ),
            explanation="Sums revenue by region and ranks the regions.",
            chart_type="bar",
            chart_x="region",
            chart_y="total_revenue",
        ),
    ),
]

_CLARIFY = QueryPlan(
    clarification_needed=True,
    clarification_question=(
        "Mock mode only answers a fixed set of sample questions. Try one of the suggested "
        "questions about revenue, profit, regions, categories, customers, monthly trend, or "
        "profit margin."
    ),
    sql=None,
    explanation=None,
    chart_type="table",
    chart_x=None,
    chart_y=None,
)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _pct_change(current: float, previous: float) -> float | None:
    return (current - previous) / previous * 100 if previous else None


def _signed_pct(value: float) -> str:
    return f"{value:+.1f}%"


def _time_series_insight(
    columns: list[str], rows: list[tuple[Any, ...]], time_index: int, value_index: int
) -> tuple[list[str], list[str]]:
    """Period-over-period changes computed from the returned rows."""
    metric = display_label(columns[value_index])
    series = sorted(rows, key=lambda r: r[time_index])
    observations = []
    recommendations = []
    changes = []
    for previous, current in zip(series, series[1:], strict=False):
        change = _pct_change(current[value_index], previous[value_index])
        if change is not None:
            changes.append((change, current, previous))
    latest, prior = series[-1], series[-2] if len(series) > 1 else None
    observations.append(
        f"{metric} in {format_value(columns[time_index], latest[time_index])} was "
        f"{format_value(columns[value_index], latest[value_index])}."
    )
    if prior is not None:
        change = _pct_change(latest[value_index], prior[value_index])
        if change is not None:
            observations.append(
                f"That is {_signed_pct(change)} versus "
                f"{format_value(columns[time_index], prior[time_index])} "
                f"({format_value(columns[value_index], prior[value_index])})."
            )
    if changes:
        up = max(changes, key=lambda c: c[0])
        down = min(changes, key=lambda c: c[0])
        observations.append(
            f"Largest period-over-period increase: "
            f"{format_value(columns[time_index], up[1][time_index])} ({_signed_pct(up[0])})."
        )
        observations.append(
            f"Largest period-over-period decline: "
            f"{format_value(columns[time_index], down[1][time_index])} ({_signed_pct(down[0])})."
        )
        recommendations.append(
            "Investigate the decline period against the increase period before setting targets."
        )
    return observations, recommendations


def _find_time_index(columns: list[str], rows: list[tuple[Any, ...]]) -> int | None:
    for index in range(len(columns)):
        if rows and all(isinstance(r[index], dt.date) for r in rows):
            return index
    return None


def _find_numeric_index(columns: list[str], rows: list[tuple[Any, ...]]) -> int | None:
    return next(
        (i for i in range(len(columns)) if rows and all(_is_number(r[i]) for r in rows)),
        None,
    )


class MockProvider:
    name = "mock"

    def plan_query(self, question: str, schema_text: str) -> Completion:
        del schema_text  # the mock planner only matches known sample questions
        text = question.lower()
        for keywords, plan in _DEMO_PLANS:
            if all(keyword in text for keyword in keywords):
                return Completion(plan.model_copy(), Usage())
        return Completion(_CLARIFY.model_copy(), Usage())

    def repair_query(
        self, question: str, schema_text: str, failed_sql: str, error_message: str
    ) -> Completion:
        del question, schema_text, failed_sql, error_message
        return Completion(_CLARIFY.model_copy(), Usage())

    def write_insights(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[tuple[Any, ...]],
        truncated: bool,
    ) -> Completion:
        del question, sql
        caveats = ["Mock mode: statements are computed from the returned rows, not by a model."]
        observations: list[str] = []
        recommendations: list[str] = []
        time_index = _find_time_index(columns, rows)
        numeric_index = _find_numeric_index(columns, rows)

        if not rows:
            observations.append("The query returned no rows.")
        elif numeric_index is None:
            observations.append(f"The query returned {len(rows)} rows.")
        elif len(rows) == 1:
            observations.extend(
                f"{display_label(c)} is {format_value(c, v)}."
                for c, v in zip(columns, rows[0], strict=True)
            )
        elif time_index is not None and time_index != numeric_index:
            observations, recommendations = _time_series_insight(
                columns, rows, time_index, numeric_index
            )
        else:
            label_index = 0 if numeric_index != 0 else 1
            ranked = sorted(rows, key=lambda r: r[numeric_index], reverse=True)
            top, bottom = ranked[0], ranked[-1]
            metric = columns[numeric_index]
            metric_text = display_label(metric).lower()
            name = lambda row: format_value(columns[label_index], row[label_index])  # noqa: E731
            value = lambda row: format_value(metric, row[numeric_index])  # noqa: E731
            total = sum(r[numeric_index] for r in rows)
            observations.append(f"{name(top)} has the highest {metric_text} at {value(top)}.")
            observations.append(f"{name(bottom)} has the lowest {metric_text} at {value(bottom)}.")
            if total:
                share = top[numeric_index] / total * 100
                observations.append(
                    f"{name(top)} accounts for {share:.1f}% of the {metric_text} shown."
                )
            recommendations.append(
                f"Review what drives {name(top)} and compare it with {name(bottom)} "
                "before changing targets."
            )
        if truncated:
            caveats.append(f"Results were truncated; only the first {len(rows)} rows are shown.")

        insight = Insight(
            observations=observations,
            recommendations=recommendations,
            caveats=caveats,
        )
        return Completion(insight, Usage())
