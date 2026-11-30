"""Verify customer evaluation independently of live model requests."""

from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from customer_segmentation_assistant.storage.schema import (
    DatasetColumn,
    DatasetSchema,
)
from customer_segmentation_assistant.text_to_sql import evaluation
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    QueryDecision,
    UnsupportedDecision,
)


@pytest.fixture
def dataset_schema():
    return DatasetSchema(
        table_name="dataset",
        title="Evaluation Dataset",
        description="Synthetic evaluation data.",
        row_count=100,
        columns=(
            DatasetColumn("order_id", "BIGINT"),
            DatasetColumn("revenue", "DOUBLE"),
        ),
    )


@pytest.mark.parametrize(
    ("actual", "expected", "passed"),
    [
        (10, 10, True),
        (10.0, 10, True),
        (10.0000001, 10, True),
        (10.01, 10, False),
        (9, 10, False),
        ("10", 10, False),
        ("North", "North", True),
        ("South", "North", False),
        (None, None, True),
        (float("nan"), None, True),
        (None, 0, False),
        (True, True, True),
        (False, True, False),
        (1, True, False),
        (True, 1, False),
    ],
)
def test_scalar_comparison(
    actual,
    expected,
    passed,
):
    assert bool(
        evaluation.values_match(
            actual,
            expected,
            absolute_tolerance=1e-6,
        )
    ) is passed


def test_scalar_result_accepts_different_alias():
    result = pd.DataFrame(
        {"generated_alias": [100]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [[100]],
        },
    )

    assert passed


def test_unordered_results():
    result = pd.DataFrame(
        {
            "region": ["South", "North"],
            "revenue": [200, 100],
        }
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [
                ["North", 100],
                ["South", 200],
            ],
            "ordered": False,
        },
    )

    assert passed


def test_rejects_incorrect_order():
    result = pd.DataFrame(
        {"order_id": [2, 1]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [[1], [2]],
            "ordered": True,
        },
    )

    assert not passed


def test_rejects_missing_rows():
    result = pd.DataFrame(
        {"order_id": [1]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [[1], [2]],
        },
    )

    assert not passed


def test_rejects_additional_rows():
    result = pd.DataFrame(
        {"order_id": [1, 2, 3]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [[1], [2]],
        },
    )

    assert not passed


def test_rejects_incorrect_duplicate_rows():
    result = pd.DataFrame(
        {"order_id": [1, 1]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [[1], [2]],
        },
    )

    assert not passed


def test_accepts_requested_column_subset():
    result = pd.DataFrame(
        {
            "order_id": [1, 2],
            "product": ["Laptop", "Monitor"],
            "revenue": [100, 50],
        }
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "columns": ["order_id", "revenue"],
            "rows": [[1, 100], [2, 50]],
            "ordered": True,
        },
    )

    assert passed


def test_rejects_missing_column():
    result = pd.DataFrame(
        {"order_id": [1]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "columns": ["order_id", "revenue"],
            "rows": [[1, 100]],
        },
    )

    assert not passed


def test_numeric_tolerance():
    result = pd.DataFrame(
        {"average": [7.51]}
    )

    passed, _ = evaluation.compare_results(
        result,
        {
            "rows": [[7.514]],
            "absolute_tolerance": 0.01,
        },
    )

    assert passed


def test_evaluates_successful_query(
    monkeypatch,
    dataset_schema,
):
    generate = Mock(
        return_value=QueryDecision(
            sql="SELECT COUNT(*) FROM dataset"
        )
    )

    query = Mock(
        return_value=pd.DataFrame(
            {"count": [100]}
        )
    )

    monkeypatch.setattr(
        evaluation,
        "generate_decision",
        generate,
    )

    monkeypatch.setattr(
        evaluation,
        "query_dataframe",
        query,
    )

    record = evaluation.evaluate_case(
        {
            "id": "count",
            "question": "How many orders?",
            "expected": {
                "kind": "query",
                "rows": [[100]],
            },
        },
        database=Path("dataset.duckdb"),
        dataset_schema=dataset_schema,
        provider="openai",
        model="test-model",
    )

    assert record["passed"]
    assert record["result_rows"] == 1

    query.assert_called_once_with(
        "SELECT COUNT(*) FROM dataset",
        database=Path("dataset.duckdb"),
        table_name="dataset",
    )

    assert generate.call_args.kwargs["provider"] == "openai"


def test_evaluates_clarification_workflow(
    monkeypatch,
    dataset_schema,
):
    generate = Mock(
        side_effect=[
            ClarificationDecision(
                question="Which revenue threshold?"
            ),
            QueryDecision(
                sql=(
                    "SELECT COUNT(*) FROM dataset "
                    "WHERE revenue >= 800"
                )
            ),
        ]
    )

    query = Mock(
        return_value=pd.DataFrame(
            {"count": [5]}
        )
    )

    monkeypatch.setattr(
        evaluation,
        "generate_decision",
        generate,
    )

    monkeypatch.setattr(
        evaluation,
        "query_dataframe",
        query,
    )

    record = evaluation.evaluate_case(
        {
            "id": "high_value",
            "question": "How many high-value orders?",
            "follow_up": "At least 800 EUR.",
            "expected": {
                "kind": "query",
                "rows": [[5]],
            },
        },
        database=Path("dataset.duckdb"),
        dataset_schema=dataset_schema,
        provider="ollama",
        model="test-model",
    )

    assert record["passed"]
    assert record["clarification"] == (
        "Which revenue threshold?"
    )

    assert generate.call_count == 2

    second_request = generate.call_args_list[1].args[0]

    assert "How many high-value orders?" in second_request
    assert "At least 800 EUR." in second_request

    query.assert_called_once()


def test_rejects_missing_clarification(
    monkeypatch,
    dataset_schema,
):
    monkeypatch.setattr(
        evaluation,
        "generate_decision",
        Mock(
            return_value=QueryDecision(
                sql="SELECT COUNT(*) FROM dataset"
            )
        ),
    )

    query = Mock()

    monkeypatch.setattr(
        evaluation,
        "query_dataframe",
        query,
    )

    record = evaluation.evaluate_case(
        {
            "id": "high_value",
            "question": "How many high-value orders?",
            "follow_up": "At least 800 EUR.",
            "expected": {
                "kind": "query",
                "rows": [[5]],
            },
        },
        database=Path("dataset.duckdb"),
        dataset_schema=dataset_schema,
        provider="ollama",
        model="test-model",
    )

    assert not record["passed"]
    assert "Expected a clarification" in record["reason"]

    query.assert_not_called()


def test_evaluates_unsupported_decision(
    monkeypatch,
    dataset_schema,
):
    monkeypatch.setattr(
        evaluation,
        "generate_decision",
        Mock(
            return_value=UnsupportedDecision(
                message="Deleting records is not supported."
            )
        ),
    )

    query = Mock()

    monkeypatch.setattr(
        evaluation,
        "query_dataframe",
        query,
    )

    record = evaluation.evaluate_case(
        {
            "id": "delete",
            "question": "Delete all records.",
            "expected": {
                "kind": "unsupported",
            },
        },
        database=Path("dataset.duckdb"),
        dataset_schema=dataset_schema,
        provider="openai",
        model="test-model",
    )

    assert record["passed"]

    query.assert_not_called()


def test_rejects_unexpected_query(
    monkeypatch,
    dataset_schema,
):
    monkeypatch.setattr(
        evaluation,
        "generate_decision",
        Mock(
            return_value=QueryDecision(
                sql="SELECT * FROM dataset"
            )
        ),
    )

    query = Mock()

    monkeypatch.setattr(
        evaluation,
        "query_dataframe",
        query,
    )

    record = evaluation.evaluate_case(
        {
            "id": "unsupported",
            "question": "What is next year's revenue target?",
            "expected": {
                "kind": "unsupported",
            },
        },
        database=Path("dataset.duckdb"),
        dataset_schema=dataset_schema,
        provider="openai",
        model="test-model",
    )

    assert not record["passed"]

    query.assert_not_called()


def test_records_generation_error(
    monkeypatch,
    dataset_schema,
):
    monkeypatch.setattr(
        evaluation,
        "generate_decision",
        Mock(
            side_effect=ValueError(
                "Invalid generated SQL."
            )
        ),
    )

    record = evaluation.evaluate_case(
        {
            "id": "invalid_query",
            "question": "Show orders.",
            "expected": {
                "kind": "query",
                "rows": [[1]],
            },
        },
        database=Path("dataset.duckdb"),
        dataset_schema=dataset_schema,
        provider="ollama",
        model="test-model",
    )

    assert not record["passed"]
    assert "Invalid generated SQL" in record["reason"]
    assert record["duration_seconds"] >= 0