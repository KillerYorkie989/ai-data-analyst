"""Validated, bounded, time-limited query execution against a DatasetSession."""

import threading
import time
from dataclasses import dataclass
from typing import Any

import duckdb

from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatasetSession
from ai_data_analyst.sql_validation import UnsafeQueryError, validate_query

# Error types whose messages describe the user's own SQL and are safe to show.
_USER_SQL_ERRORS = (
    duckdb.ParserException,
    duckdb.BinderException,
    duckdb.CatalogException,
    duckdb.ConversionException,
)


class QueryError(Exception):
    """A query was rejected or failed; the message is safe to display."""


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]
    truncated: bool
    elapsed_ms: float


def run_query(session: DatasetSession, sql: str, settings: Settings) -> QueryResult:
    try:
        safe_sql = validate_query(sql, settings.table_name)
    except UnsafeQueryError as exc:
        raise QueryError(str(exc)) from exc

    limit = settings.result_row_limit
    # Engine-side LIMIT bounds memory; fetching limit+1 detects truncation.
    bounded_sql = f"SELECT * FROM ({safe_sql}) AS query_result LIMIT {limit + 1}"  # noqa: S608

    timed_out = threading.Event()

    def _interrupt() -> None:
        timed_out.set()
        session.interrupt()

    timer = threading.Timer(settings.query_timeout_seconds, _interrupt)
    started = time.perf_counter()
    timer.start()
    try:
        columns, rows = session.fetch(bounded_sql)
    except duckdb.Error as exc:
        if timed_out.is_set():
            raise QueryError(
                f"Query exceeded the {settings.query_timeout_seconds:g} second time limit."
            ) from exc
        if isinstance(exc, _USER_SQL_ERRORS):
            message = str(exc).splitlines()[0] if str(exc) else "Invalid query."
            raise QueryError(message) from exc
        raise QueryError("The query could not be completed.") from exc
    finally:
        timer.cancel()

    elapsed_ms = (time.perf_counter() - started) * 1000
    return QueryResult(
        columns=columns,
        rows=rows[:limit],
        truncated=len(rows) > limit,
        elapsed_ms=elapsed_ms,
    )
