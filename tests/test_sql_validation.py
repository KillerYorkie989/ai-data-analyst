import pytest

from ai_data_analyst.sql_validation import UnsafeQueryError, validate_query


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM dataset",
        "SELECT region, SUM(revenue) AS total FROM dataset GROUP BY region ORDER BY total DESC",
        "SELECT round(avg(profit), 2) FROM dataset WHERE quantity BETWEEN 1 AND 5",
        "WITH t AS (SELECT region, revenue FROM dataset) SELECT region FROM t",
        "SELECT order_id, row_number() OVER (PARTITION BY region ORDER BY revenue) FROM dataset",
        "SELECT extract(year FROM order_date) AS y, count(DISTINCT customer) "
        "FROM dataset GROUP BY 1",
        "SELECT region FROM dataset UNION SELECT region FROM dataset",
        "SELECT * FROM dataset LIMIT 5 -- trailing comment",
    ],
)  # fmt: skip
def test_safe_queries_are_accepted(sql: str):
    assert "dataset" in validate_query(sql, "dataset").lower()


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE dataset",
        "DELETE FROM dataset",
        "UPDATE dataset SET revenue = 0",
        "INSERT INTO dataset VALUES (1)",
        "CREATE TABLE x AS SELECT 1",
        "COPY dataset TO 'out.csv'",
        "ATTACH 'other.db' AS other",
        "PRAGMA database_list",
        "SET enable_external_access = true",
        "INSTALL httpfs",
        "LOAD httpfs",
        "SHOW TABLES",
        "SELECT * FROM dataset; DROP TABLE dataset",
        "SELECT 1; SELECT 2",
        "SELECT * FROM dataset WHERE region = 'x' OR 1=1; --",
        "",
        "   ",
    ],
)
def test_mutations_ddl_and_multi_statements_are_rejected(sql: str):
    with pytest.raises(UnsafeQueryError):
        validate_query(sql, "dataset")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_csv_auto('data.csv')",
        "SELECT * FROM read_parquet('x.parquet')",
        "SELECT * FROM read_text('x.txt')",
        "SELECT * FROM 'data.csv'",
        "SELECT * FROM range(1000000000)",
        "SELECT * FROM glob('*')",
        "SELECT * FROM 'https://example.com/data.csv'",
        "SELECT * FROM dataset, read_csv('x.csv')",
        "SELECT read_text('/etc/hosts') FROM dataset",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM duckdb_settings()",
        "SELECT * FROM main.dataset",
        "SELECT * FROM other_table",
        "SELECT * FROM dataset AS d JOIN secret ON true",
        "SELECT query('SELECT 1') FROM dataset",
        "SELECT current_setting('enable_external_access') FROM dataset",
        "SELECT * FROM dataset WHERE httpfs_x(1) = 1",
        "SELECT columns('.*') FROM dataset",
    ],
)
def test_external_access_and_unauthorized_tables_are_rejected(sql: str):
    with pytest.raises(UnsafeQueryError):
        validate_query(sql, "dataset")


def test_rejection_messages_are_specific():
    with pytest.raises(UnsafeQueryError, match="Only read-only SELECT"):
        validate_query("DELETE FROM dataset", "dataset")
    with pytest.raises(UnsafeQueryError, match="Unknown table"):
        validate_query("SELECT * FROM other", "dataset")
