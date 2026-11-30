"""Verify supported reference queries and rejected SQL."""

import json
from pathlib import Path

import pytest

from customer_segmentation_assistant.storage.sql_policy import validate_sql

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = PROJECT_ROOT / "evaluation" / "cases.json"
REFERENCE_CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "case",
    [case for case in REFERENCE_CASES if "expected_sql" in case],
    ids=lambda case: case["id"],
)
def test_accepts_reference_queries(case):
    validate_sql(case["expected_sql"])


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM other",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM main.customers",
        "SELECT * FROM read_csv_auto('/tmp/customers.csv')",
        "SELECT * FROM 'data/customer_segmentation.parquet'",
        "SELECT getenv('HOME') FROM customers",
        "SELECT * FROM customers; DROP TABLE customers",
        "SELECT * FROM customers JOIN customers AS other ON TRUE",
        "WITH x AS (SELECT * FROM customers) SELECT * FROM x",
        "SELECT (SELECT COUNT(*) FROM customers) FROM customers",
    ],
)
def test_rejects_unsupported_queries(sql):
    with pytest.raises(ValueError):
        validate_sql(sql)


def test_accepts_configured_table():
    validate_sql(
        "SELECT COUNT(*) FROM dataset",
        table_name="dataset",
    )


def test_accepts_configured_table_case_insensitively():
    validate_sql(
        "SELECT COUNT(*) FROM DATASET",
        table_name="dataset",
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM customers",
        "SELECT * FROM other",
        "SELECT * FROM main.dataset",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM read_parquet('/tmp/data.parquet')",
        "SELECT * FROM read_csv('/tmp/data.csv')",
        "SELECT * FROM dataset JOIN other ON TRUE",
        "SELECT * FROM dataset; SELECT * FROM other",
        "SELECT getenv('HOME') FROM dataset",
        "SELECT * FROM 'data/example.parquet'",
        "SELECT * FROM dataset UNION SELECT * FROM other",
    ],
)
def test_rejects_unauthorized_generic_queries(sql):
    with pytest.raises(ValueError):
        validate_sql(sql, table_name="dataset")


def test_rejects_empty_configured_table():
    with pytest.raises(ValueError, match="Table name"):
        validate_sql(
            "SELECT COUNT(*) FROM dataset",
            table_name=" ",
        )