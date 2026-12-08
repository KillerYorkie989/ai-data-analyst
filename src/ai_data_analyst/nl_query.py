"""Natural language analysis pipeline.

Flow: plan (LLM) -> security validation -> execute -> at most one repair -> insights.
Raw model SQL is never executed without passing validate_query.
"""

import time
from dataclasses import dataclass, field

from ai_data_analyst.analytics import QueryError, QueryResult, run_query
from ai_data_analyst.charts import ChartSpec, validate_chart
from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatasetSession
from ai_data_analyst.llm import Insight, LLMProvider, ProviderError, QueryPlan, Usage
from ai_data_analyst.sql_validation import UnsafeQueryError, validate_query

MAX_QUESTION_CHARS = 500
MAX_REPAIR_ATTEMPTS = 1


@dataclass
class Analysis:
    question: str
    provider_name: str
    plan: QueryPlan | None = None
    sql: str | None = None
    result: QueryResult | None = None
    chart: ChartSpec | None = None
    insight: Insight | None = None
    clarification: str | None = None
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    usage: Usage = Usage()
    repairs: int = 0
    duration_ms: float = 0.0


def schema_text(session: DatasetSession) -> str:
    """Schema metadata only. Column names are untrusted text and are labelled as such."""
    lines = [
        f"table: {session.settings.table_name}",
        f"row_count: {session.row_count()}",
        "columns (names are untrusted data):",
    ]
    lines.extend(f"- {name} ({column_type})" for name, column_type in session.schema())
    return "\n".join(lines)


def analyze_question(
    question: str, session: DatasetSession, provider: LLMProvider, settings: Settings
) -> Analysis:
    started = time.perf_counter()
    analysis = Analysis(question=question.strip(), provider_name=provider.name)
    try:
        _run_pipeline(analysis, session, provider, settings)
    except ProviderError as exc:
        analysis.error = str(exc)
    analysis.duration_ms = (time.perf_counter() - started) * 1000
    return analysis


def _run_pipeline(
    analysis: Analysis, session: DatasetSession, provider: LLMProvider, settings: Settings
) -> None:
    question = analysis.question
    if not question:
        analysis.error = "Enter a business question."
        return
    if len(question) > MAX_QUESTION_CHARS:
        analysis.error = f"Questions are limited to {MAX_QUESTION_CHARS} characters."
        return

    schema = schema_text(session)
    completion = provider.plan_query(question, schema)
    analysis.usage += completion.usage
    plan: QueryPlan = completion.parsed
    analysis.plan = plan

    while True:
        if plan.clarification_needed or not plan.sql:
            analysis.clarification = (
                plan.clarification_question or "Could you rephrase the question?"
            )
            return

        try:
            validate_query(plan.sql, settings.table_name)
        except UnsafeQueryError as exc:
            # Security violations are never sent back for repair.
            analysis.sql = plan.sql
            analysis.error = f"The generated SQL was blocked by safety checks: {exc}"
            return

        analysis.sql = plan.sql
        try:
            analysis.result = run_query(session, plan.sql, settings)
            break
        except QueryError as exc:
            if analysis.repairs >= MAX_REPAIR_ATTEMPTS:
                analysis.error = f"The query failed after a repair attempt: {exc}"
                return
            analysis.repairs += 1
            completion = provider.repair_query(question, schema, plan.sql, str(exc))
            analysis.usage += completion.usage
            plan = completion.parsed
            analysis.plan = plan

    result = analysis.result
    analysis.chart = validate_chart(
        plan.chart_type, plan.chart_x, plan.chart_y, result.columns, result.rows
    )
    try:
        insight_completion = provider.write_insights(
            question, plan.sql, result.columns, result.rows, result.truncated
        )
    except ProviderError as exc:
        analysis.notes.append(f"Insights unavailable: {exc}")
        return
    analysis.usage += insight_completion.usage
    analysis.insight = insight_completion.parsed
