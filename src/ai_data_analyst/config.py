"""Application configuration. Limits can be overridden with ADA_<FIELD> environment variables."""

import os
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_upload_mb: float = 25
    max_rows: int = 200_000
    max_columns: int = 100
    result_row_limit: int = 1000
    query_timeout_seconds: float = 10
    memory_limit_mb: int = 512
    threads: int = 2
    table_name: str = "dataset"

    # AI provider. "mock" needs no credentials. "openai" also needs OPENAI_API_KEY and
    # ADA_OPENAI_MODEL (no default model is assumed). Pricing is optional, USD per 1M tokens.
    ai_provider: Literal["mock", "openai"] = "mock"
    openai_model: str = ""
    openai_timeout_seconds: float = 30
    openai_max_retries: int = 2
    input_price_per_million: float | None = None
    output_price_per_million: float | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        overrides = {
            field: os.environ[f"ADA_{field.upper()}"]
            for field in cls.model_fields
            if os.environ.get(f"ADA_{field.upper()}")
        }
        return cls(**overrides)
