import pytest

from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatasetSession
from ai_data_analyst.llm import Insight, QueryPlan
from ai_data_analyst.mock_provider import MockProvider
from ai_data_analyst.nl_query import analyze_question
from tests.fakes import ScriptedProvider

DEMO_QUESTIONS = [
    "Which region generates the most revenue?",
    "What are the most profitable product categories?",
    "How does monthly revenue trend over time?",
    "Who are the top 10 customers by revenue?",
    "What is the overall profit margin?",
]


def make_plan(sql, chart_type="table", x=None, y=None, clarify=False):
    return QueryPlan(
        clarification_needed=clarify,
        clarification_question="Which region?" if clarify else None,
        sql=sql,
        explanation="test",
        chart_type=chart_type,
        chart_x=x,
        chart_y=y,
    )


@pytest.mark.parametrize("question", DEMO_QUESTIONS)
def test_demo_questions_execute_in_mock_mode(session: DatasetSession, settings, question):
    analysis = analyze_question(question, session, MockProvider(), settings)
    assert analysis.error is None and analysis.clarification is None
    assert analysis.sql and "dataset" in analysis.sql
    assert analysis.result.rows
    assert analysis.insight.observations
    assert analysis.chart is not None


def test_mock_demo_charts_match_question_shape(session: DatasetSession, settings):
    provider = MockProvider()
    types = {q: analyze_question(q, session, provider, settings).chart.type for q in DEMO_QUESTIONS}
    assert types[DEMO_QUESTIONS[0]] == "bar"
    assert types[DEMO_QUESTIONS[2]] == "line"
    assert types[DEMO_QUESTIONS[4]] == "kpi"


def test_margin_kpi_is_consistent_with_profit_and_revenue(session: DatasetSession, settings):
    analysis = analyze_question(DEMO_QUESTIONS[4], session, MockProvider(), settings)
    profit, revenue, margin = analysis.result.rows[0]
    assert margin == pytest.approx(round(profit * 100 / revenue, 2))


def test_security_violation_is_blocked_and_never_repaired(session: DatasetSession, settings):
    provider = ScriptedProvider([make_plan("DROP TABLE dataset")])
    analysis = analyze_question("drop it", session, provider, settings)
    assert "blocked by safety checks" in analysis.error
    assert provider.repair_calls == 0
    assert session.row_count() == 1000


def test_external_access_plan_is_blocked(session: DatasetSession, settings):
    provider = ScriptedProvider([make_plan("SELECT * FROM read_csv('/etc/passwd')")])
    analysis = analyze_question("read a file", session, provider, settings)
    assert analysis.error and "blocked" in analysis.error
    assert analysis.result is None and provider.repair_calls == 0


def test_recoverable_sql_error_gets_one_repair(session: DatasetSession, settings):
    provider = ScriptedProvider(
        [
            make_plan("SELECT no_such_column FROM dataset"),
            make_plan(
                "SELECT region, COUNT(*) AS n FROM dataset GROUP BY region", "bar", "region", "n"
            ),
        ],
        insight=Insight(observations=["fine"], recommendations=[], caveats=[]),
    )
    analysis = analyze_question("count by region", session, provider, settings)
    assert analysis.error is None
    assert analysis.repairs == 1 and provider.repair_calls == 1
    assert analysis.result is not None and analysis.chart.type == "bar"
    assert analysis.usage.input_tokens == 20  # plan + repair; scripted insight is free


def test_repair_is_capped_at_one_attempt(session: DatasetSession, settings):
    provider = ScriptedProvider(
        [make_plan("SELECT bad_a FROM dataset"), make_plan("SELECT bad_b FROM dataset")]
    )
    analysis = analyze_question("q", session, provider, settings)
    assert analysis.error and "after a repair attempt" in analysis.error
    assert provider.repair_calls == 1 and analysis.repairs == 1
    assert analysis.result is None


def test_clarification_skips_execution(session: DatasetSession, settings):
    provider = ScriptedProvider([make_plan(None, clarify=True)])
    analysis = analyze_question("which one?", session, provider, settings)
    assert analysis.clarification == "Which region?"
    assert analysis.result is None and provider.insight_calls == 0


def test_insight_failure_keeps_results(session: DatasetSession, settings):
    from ai_data_analyst.llm import ProviderError

    provider = ScriptedProvider(
        [make_plan("SELECT region FROM dataset GROUP BY region")],
        insight=ProviderError("down"),
    )
    analysis = analyze_question("regions", session, provider, settings)
    assert analysis.result is not None and analysis.insight is None
    assert analysis.notes and "Insights unavailable" in analysis.notes[0]


def test_empty_and_oversized_questions_are_rejected(session: DatasetSession, settings):
    provider = ScriptedProvider([])
    assert "Enter a business question" in analyze_question("  ", session, provider, settings).error
    long_question = "x" * 501
    assert "limited to 500" in analyze_question(long_question, session, provider, settings).error
    assert provider.plan_calls == 0


def test_truncation_is_reported_in_result(session: DatasetSession):
    small = Settings(result_row_limit=3)
    provider = ScriptedProvider([make_plan("SELECT * FROM dataset")], insight=None)
    analysis = analyze_question("everything", session, provider, small)
    assert analysis.result.truncated is True and len(analysis.result.rows) == 3
