"""Execute validated read-only queries against local DuckDB data."""

import os
from pathlib import Path

import duckdb
import pandas as pd

from customer_segmentation_assistant.storage.sql_policy import (
    DEFAULT_TABLE,
    validate_sql,
)

DEFAULT_DATABASE = Path(
    os.environ.get("CUSTOMER_DATABASE", "data/customers.duckdb")
)

READ_ONLY_CONFIG = {
    "enable_external_access": "false",
    "autoinstall_known_extensions": "false",
    "autoload_known_extensions": "false",
    "allow_community_extensions": "false",
}


def query_dataframe(
    sql: str,
    parameters: list[object] | None = None,
    *,
    database: Path = DEFAULT_DATABASE,
    table_name: str = DEFAULT_TABLE,
) -> pd.DataFrame:
    """Execute one permitted query using a restricted connection."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")

    validate_sql(sql, table_name=table_name)

    with duckdb.connect(
        str(database),
        read_only=True,
        config=READ_ONLY_CONFIG,
    ) as connection:
        return connection.execute(
            sql,
            parameters if parameters is not None else [],
        ).fetchdf()