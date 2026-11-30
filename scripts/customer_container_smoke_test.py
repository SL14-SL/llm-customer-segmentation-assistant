"""Verify the customer deployment without making LLM requests."""

import os
from pathlib import Path
from urllib.request import urlopen

from customer_segmentation_assistant.storage.database import (
    query_dataframe,
)
from customer_segmentation_assistant.storage.schema import (
    inspect_dataset,
)
from customer_segmentation_assistant.ui.config import (
    load_ui_config,
)

EXPECTED_ROWS = 100_000
EXPECTED_COLUMNS = 30

REFERENCE_QUERIES = (
    (
        "SELECT COUNT(*) FROM dataset",
        100_000,
    ),
    (
        "SELECT COUNT(DISTINCT customer_id) FROM dataset",
        19_866,
    ),
    (
        "SELECT COUNT(*) FROM dataset WHERE customer_rating IS NULL",
        4_911,
    ),
    (
        "SELECT COUNT(*) FROM dataset WHERE net_revenue >= 2000",
        22_851,
    ),
)


def main() -> None:
    """Verify container configuration and synthetic customer data."""
    config = load_ui_config(
        Path("/app/data/customers.duckdb")
    )

    if os.geteuid() == 0:
        raise RuntimeError(
            "Customer container must not run as root."
        )

    print("PASS: non-root container")

    if not config.is_customer:
        raise RuntimeError(
            "Expected customer configuration."
        )

    if config.provider not in {"openai", "ollama"}:
        raise RuntimeError(
            "Unexpected model provider."
        )

    print(
        "PASS: customer configuration "
        f"with provider {config.provider}"
    )

    with urlopen(
        "http://127.0.0.1:8502/_stcore/health",
        timeout=5,
    ) as response:
        if response.status != 200:
            raise RuntimeError(
                "Streamlit health check failed."
            )

    print("PASS: Streamlit health endpoint")

    protected_paths = (
        Path("/customer_data"),
        config.database,
        config.metadata_path,
    )

    for path in protected_paths:
        if path is None:
            raise RuntimeError(
                "Smoke test requires dataset metadata."
            )

        if not os.access(path, os.R_OK):
            raise RuntimeError(
                f"Path is not readable: {path}"
            )

        if os.access(path, os.W_OK):
            raise RuntimeError(
                f"Path must be read-only: {path}"
            )

    print("PASS: read-only customer data")

    schema = inspect_dataset(
        config.database,
        config.metadata_path,
    )

    if (
        schema.row_count != EXPECTED_ROWS
        or schema.column_count != EXPECTED_COLUMNS
    ):
        raise RuntimeError(
            "Unexpected customer dataset dimensions."
        )

    print(
        "PASS: persisted dataset with "
        f"{schema.row_count:,} rows and "
        f"{schema.column_count} columns"
    )

    for sql, expected in REFERENCE_QUERIES:
        result = query_dataframe(
            sql,
            database=config.database,
            table_name=schema.table_name,
        )

        actual = result.iloc[0, 0]

        if actual != expected:
            raise RuntimeError(
                f"Unexpected result for {sql}: "
                f"expected {expected}, received {actual}"
            )

        print(f"PASS: {sql}")

    result = query_dataframe(
        "SELECT * FROM dataset ORDER BY order_id",
        database=config.database,
        table_name=schema.table_name,
    )

    if result.shape != (
        EXPECTED_ROWS,
        EXPECTED_COLUMNS,
    ):
        raise RuntimeError(
            "Unexpected full dataset result dimensions."
        )

    csv = result.to_csv(index=False).encode("utf-8")

    print(
        f"CSV export: {len(csv) / 1024**2:.2f} MiB"
    )

    print(
        "PASS: full dataset query and CSV serialization"
    )

    print("\nCustomer container smoke test passed.")
    print("No LLM requests were made.")


if __name__ == "__main__":
    main()