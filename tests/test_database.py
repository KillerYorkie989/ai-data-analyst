import duckdb
import pandas as pd
import pytest

from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatabaseError, DatasetSession


def test_schema_row_count_and_preview(session: DatasetSession):
    schema = dict(session.schema())
    assert schema["revenue"].startswith("DOUBLE")
    assert schema["quantity"].startswith("BIGINT")
    assert session.row_count() == 1000
    columns, rows = session.preview(3)
    assert columns[0] == "order_id"
    assert len(rows) == 3


def test_sessions_are_isolated(sales_frame: pd.DataFrame, settings: Settings):
    first = DatasetSession(sales_frame.head(10), settings)
    second = DatasetSession(sales_frame.head(20), settings)
    try:
        assert first.row_count() == 10
        assert second.row_count() == 20
        first.close()
        assert second.row_count() == 20
    finally:
        second.close()


def test_registration_failure_raises_database_error(sales_frame: pd.DataFrame):
    with pytest.raises(DatabaseError):
        DatasetSession(sales_frame, Settings(table_name='bad"name'))


def test_external_access_is_disabled_at_engine_level(session: DatasetSession):
    with pytest.raises(duckdb.Error):
        session.fetch("SET enable_external_access = true")
    with pytest.raises(duckdb.Error):
        session.fetch("INSTALL httpfs")
    with pytest.raises(duckdb.Error):
        session.fetch("SELECT * FROM read_csv('/etc/hosts')")
