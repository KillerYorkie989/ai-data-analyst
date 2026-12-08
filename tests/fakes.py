"""Test doubles. No test in this suite makes a network request."""

from types import SimpleNamespace

import openai


class ScriptedProvider:
    """Returns queued plans in order and records calls."""

    name = "scripted"

    def __init__(self, plans, insight=None):
        self.plans = list(plans)
        self.insight = insight
        self.plan_calls = 0
        self.repair_calls = 0
        self.insight_calls = 0

    def _next_plan(self):
        from ai_data_analyst.llm import Completion, Usage

        return Completion(self.plans.pop(0), Usage(10, 5))

    def plan_query(self, question, schema_text):
        self.plan_calls += 1
        return self._next_plan()

    def repair_query(self, question, schema_text, failed_sql, error_message):
        self.repair_calls += 1
        return self._next_plan()

    def write_insights(self, question, sql, columns, rows, truncated):
        from ai_data_analyst.llm import Completion, Insight, Usage

        self.insight_calls += 1
        if isinstance(self.insight, Exception):
            raise self.insight
        insight = self.insight or Insight(observations=["ok"], recommendations=[], caveats=[])
        return Completion(insight, Usage())


class FakeResponses:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        item = self.outputs.pop(0)
        if isinstance(item, BaseException):
            raise item
        usage = SimpleNamespace(input_tokens=120, output_tokens=40)
        return SimpleNamespace(output_parsed=item, usage=usage)


class FakeOpenAI:
    def __init__(self, outputs):
        self.responses = FakeResponses(outputs)


def openai_error(message: str) -> openai.OpenAIError:
    return openai.OpenAIError(message)
