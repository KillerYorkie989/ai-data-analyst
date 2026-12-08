import duckdb
import pytest

from ai_data_analyst.analytics import QueryError, run_query
from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatasetSession


def test_aggregation_executes(session: DatasetSession, settings: Settings):
    result = run_query(
        session,
        "SELECT region, SUM(revenue) AS total_revenue FROM dataset GROUP BY region",
        settings,
    )
    assert result.columns == ["region", "total_revenue"]
    assert len(result.rows) == 5
    assert result.truncated is False
    assert result.elapsed_ms >= 0
    total = sum(row[1] for row in result.rows)
    assert total == pytest.approx(session.fetch("SELECT SUM(revenue) FROM dataset")[1][0][0])


def test_results_are_bounded_and_flagged(session: DatasetSession):
    result = run_query(session, "SELECT * FROM dataset", Settings(result_row_limit=100))
    assert len(result.rows) == 100
    assert result.truncated is True


def test_exact_limit_is_not_flagged_as_truncated(session: DatasetSession):
    result = run_query(session, "SELECT * FROM dataset", Settings(result_row_limit=1000))
    assert len(result.rows) == 1000
    assert result.truncated is False


def test_user_sql_errors_are_safe_messages(session: DatasetSession, settings: Settings):
    with pytest.raises(QueryError, match="Unknown table"):
        run_query(session, "SELECT * FROM nope", settings)
    with pytest.raises(QueryError, match="Function not allowed"):
        run_query(session, "SELECT read_csv('x') FROM dataset", settings)
    with pytest.raises(QueryError) as excinfo:
        run_query(session, "SELECT no_such_column FROM dataset", settings)
    assert "/" not in str(excinfo.value)


def test_timeout_interrupts_long_query(session: DatasetSession):
    slow = (
        "SELECT count(*) FROM dataset a CROSS JOIN dataset b CROSS JOIN dataset c "
        "CROSS JOIN dataset d WHERE a.order_id <> b.order_id"
    )
    with pytest.raises(QueryError, match="time limit"):
        run_query(session, slow, Settings(query_timeout_seconds=0.5))


def test_validator_bypass_is_still_blocked_by_engine(session: DatasetSession):
    # Even if validation were skipped, DuckDB refuses file and network access.
    with pytest.raises(duckdb.Error):
        session.fetch("SELECT * FROM read_csv('/etc/hosts')")
    with pytest.raises(duckdb.Error):
        session.fetch("SELECT * FROM read_csv('https://example.com/x.csv')")
    with pytest.raises(duckdb.Error):
        session.fetch("COPY dataset TO '/tmp/leak.csv'")
