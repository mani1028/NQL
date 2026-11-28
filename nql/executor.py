import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.sql.elements import TextClause


class QueryExecutor:
    def __init__(self, connection_url: str, max_rows: int = 1000, timeout: int = 5):
        url = make_url(connection_url)
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            if url.query.get("mode") != "memory" and url.database != "file::memory:":
                path = url.database if url.database.startswith("file:") else Path(url.database).resolve().as_uri()
                url = url.set(database=path, query={**url.query, "uri": "true", "mode": "ro"})
        self.engine = create_engine(url, pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":
            event.listen(self.engine, "connect", self._configure_sqlite)
        self.max_rows = max_rows
        self.timeout = timeout

    @staticmethod
    def _configure_sqlite(driver_conn, _record):
        driver_conn.execute("PRAGMA query_only = ON")
        driver_conn.execute("PRAGMA trusted_schema = OFF")

    def execute(
        self, sql: Union[str, TextClause], timeout: Optional[float] = None,
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        statement = sql if isinstance(sql, str) else sql.text
        tokens = statement.split(maxsplit=1)
        if not tokens:
            return [], []
        if tokens[0].upper() != "SELECT":
            raise ValueError("The query executor accepts SELECT statements only.")
        seconds = self.timeout if timeout is None else timeout
        if seconds <= 0:
            raise ValueError("Query timeout must be positive.")
        milliseconds = max(1, int(seconds * 1000))

        with self.engine.connect() as conn:
            dialect = conn.dialect.name
            driver_conn = None
            mysql_timeout = None
            try:
                if dialect == "sqlite":
                    driver_conn = conn.connection.driver_connection
                    deadline = time.monotonic() + seconds
                    driver_conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
                elif dialect == "postgresql":
                    conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                    conn.exec_driver_sql(f"SET LOCAL statement_timeout = {milliseconds}")
                elif dialect in ("mysql", "mariadb"):
                    maria = conn.dialect.is_mariadb
                    variable = "max_statement_time" if maria else "max_execution_time"
                    previous = conn.exec_driver_sql(f"SELECT @@SESSION.{variable}").scalar_one()
                    mysql_timeout = (variable, previous)
                    value = float(seconds) if maria else milliseconds
                    conn.exec_driver_sql(f"SET SESSION {variable} = {value}")
                    conn.exec_driver_sql("START TRANSACTION READ ONLY")
                else:
                    raise ValueError(f"Read-only execution is unsupported for dialect {dialect}.")

                result = conn.exec_driver_sql(sql) if isinstance(sql, str) else conn.execute(sql)
                with result:
                    columns = list(result.keys())
                    rows = [dict(zip(columns, row)) for row in result.fetchmany(self.max_rows)]
                    return rows, columns
            finally:
                if driver_conn is not None:
                    driver_conn.set_progress_handler(None, 0)
                if mysql_timeout and not conn.invalidated:
                    variable, previous = mysql_timeout
                    try:
                        conn.rollback()
                        conn.exec_driver_sql(f"SET SESSION {variable} = {float(previous) if maria else int(previous)}")
                    except Exception:
                        conn.invalidate()
                        raise
