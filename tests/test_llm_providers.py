import pytest

from ai_data_analyst.config import Settings
from ai_data_analyst.llm import Insight, ProviderError, QueryPlan, Usage, create_provider
from ai_data_analyst.mock_provider import MockProvider
from ai_data_analyst.openai_provider import OpenAIProvider, format_rows
from tests.fakes import FakeOpenAI, openai_error

PLAN = QueryPlan(
    clarification_needed=False,
    clarification_question=None,
    sql="SELECT 1",
    explanation="x",
    chart_type="table",
    chart_x=None,
    chart_y=None,
)


def test_default_provider_is_mock_and_needs_no_credentials(settings: Settings):
    assert settings.ai_provider == "mock"
    assert isinstance(create_provider(settings), MockProvider)


def test_mock_plans_demo_questions_and_clarifies_unknown():
    provider = MockProvider()
    plan = provider.plan_query("Which region generates the most revenue?", "").parsed
    assert plan.sql and "region" in plan.sql and plan.chart_type == "bar"
    unknown = provider.plan_query("Tell me a joke about penguins", "").parsed
    assert unknown.clarification_needed and unknown.sql is None


def test_usage_cost_uses_configured_pricing_only():
    usage = Usage(input_tokens=1_000_000, output_tokens=500_000)
    priced = Settings(input_price_per_million=2.0, output_price_per_million=8.0)
    assert usage.estimated_cost(priced) == pytest.approx(6.0)
    assert usage.estimated_cost(Settings()) is None
    assert (Usage(1, 2) + Usage(3, 4)) == Usage(4, 6)


def test_openai_mode_requires_model_and_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="ADA_OPENAI_MODEL"):
        create_provider(Settings(ai_provider="openai"))
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        create_provider(Settings(ai_provider="openai", openai_model="model-x"))


def test_openai_structured_plan_uses_store_false_and_reports_usage():
    client = FakeOpenAI([PLAN])
    provider = OpenAIProvider(Settings(ai_provider="openai", openai_model="model-x"), client)
    completion = provider.plan_query("question?", "table: dataset")
    call = client.responses.calls[0]
    assert call["store"] is False
    assert call["model"] == "model-x"
    assert call["text_format"] is QueryPlan
    assert completion.parsed == PLAN
    assert completion.usage == Usage(120, 40)


def test_openai_errors_are_generic_and_do_not_leak_details():
    client = FakeOpenAI([openai_error("invalid key sk-secret-123 in request body")])
    provider = OpenAIProvider(Settings(ai_provider="openai", openai_model="m"), client)
    with pytest.raises(ProviderError) as excinfo:
        provider.plan_query("q", "s")
    assert "sk-secret" not in str(excinfo.value)


def test_openai_empty_parse_result_is_a_provider_error():
    client = FakeOpenAI([None])
    provider = OpenAIProvider(Settings(ai_provider="openai", openai_model="m"), client)
    with pytest.raises(ProviderError, match="no usable"):
        provider.write_insights("q", "SELECT 1", ["a"], [(1,)], False)


def test_insight_prompt_contains_only_bounded_excerpt():
    rows = [(f"row{i}", i) for i in range(500)]
    client = FakeOpenAI([Insight(observations=[], recommendations=[], caveats=[])])
    provider = OpenAIProvider(Settings(ai_provider="openai", openai_model="m"), client)
    provider.write_insights("q", "SELECT 1", ["name", "n"], rows, True)
    payload = client.responses.calls[0]["input"]
    assert "row24" in payload and "row25" not in payload
    assert "475 more rows not sent" in payload


def test_format_rows_truncates_long_cells():
    text = format_rows(["a"], [("x" * 500,)])
    assert "x" * 80 in text and "x" * 81 not in text
