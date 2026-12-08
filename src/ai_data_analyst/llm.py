"""Provider-agnostic AI interface: structured outputs, token usage and safe errors."""

from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from ai_data_analyst.config import Settings

ChartType = Literal["bar", "line", "scatter", "pie", "kpi", "table"]


class QueryPlan(BaseModel):
    clarification_needed: bool
    clarification_question: str | None
    sql: str | None
    explanation: str | None
    chart_type: ChartType
    chart_x: str | None
    chart_y: str | None


class Insight(BaseModel):
    observations: list[str]
    recommendations: list[str]
    caveats: list[str]


class ProviderError(RuntimeError):
    """Configuration or request failure. The message is safe to display."""


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
        )

    def estimated_cost(self, settings: Settings) -> float | None:
        """USD estimate, or None when pricing is not configured."""
        if settings.input_price_per_million is None or settings.output_price_per_million is None:
            return None
        return (
            self.input_tokens * settings.input_price_per_million
            + self.output_tokens * settings.output_price_per_million
        ) / 1_000_000


@dataclass(frozen=True)
class Completion:
    parsed: Any
    usage: Usage


class LLMProvider(Protocol):
    name: str

    def plan_query(self, question: str, schema_text: str) -> Completion: ...

    def repair_query(
        self, question: str, schema_text: str, failed_sql: str, error_message: str
    ) -> Completion: ...

    def write_insights(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[tuple[Any, ...]],
        truncated: bool,
    ) -> Completion: ...


def create_provider(settings: Settings) -> LLMProvider:
    if settings.ai_provider == "openai":
        from ai_data_analyst.openai_provider import OpenAIProvider

        return OpenAIProvider(settings)
    from ai_data_analyst.mock_provider import MockProvider

    return MockProvider()
