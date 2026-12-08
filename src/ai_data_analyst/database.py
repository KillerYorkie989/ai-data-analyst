"""Per-session, isolated in-memory DuckDB database holding one registered dataset."""

from typing import Any

import duckdb
import pandas as pd

from ai_data_analyst.config import Settings


class DatabaseError(RuntimeError):
    """Raised when a dataset cannot be registered in DuckDB."""


class DatasetSession:
    """Owns a private in-memory DuckDB connection. Never shared between user sessions."""

    def __init__(self, frame: pd.DataFrame, settings: Settings) -> None:
        self.settings = settings
        self._table = settings.table_name
        self._conn = duckdb.connect(
            database=":memory:",
            config={
                "enable_external_access": False,
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
                "allow_community_extensions": False,
                "allow_unsigned_extensions": False,
                "threads": settings.threads,
                "memory_limit": f"{settings.memory_limit_mb}MB",
            },
        )
        try:
            self._conn.register("_upload", frame)
            # Table name comes from trusted settings, never from user input.
            self._conn.execute(f'CREATE TABLE "{self._table}" AS SELECT * FROM _upload')  # noqa: S608
            self._conn.unregister("_upload")
            # Prevent user SQL from re-enabling external access or extensions.
            self._conn.execute("SET lock_configuration = true")
        except duckdb.Error as exc:
            self._conn.close()
            raise DatabaseError("The dataset could not be registered for analysis.") from exc

    def schema(self) -> list[tuple[str, str]]:
        rows = self._conn.execute(f'DESCRIBE "{self._table}"').fetchall()  # noqa: S608
        return [(name, column_type) for name, column_type, *_ in rows]

    def row_count(self) -> int:
        return int(self._conn.execute(f'SELECT count(*) FROM "{self._table}"').fetchone()[0])  # noqa: S608

    def preview(self, limit: int = 10) -> tuple[list[str], list[tuple[Any, ...]]]:
        return self.fetch(f'SELECT * FROM "{self._table}" LIMIT {int(limit)}')  # noqa: S608

    def fetch(self, sql: str) -> tuple[list[str], list[tuple[Any, ...]]]:
        cursor = self._conn.execute(sql)
        columns = [description[0] for description in cursor.description]
        return columns, cursor.fetchall()

    def interrupt(self) -> None:
        self._conn.interrupt()

    def close(self) -> None:
        self._conn.close()
