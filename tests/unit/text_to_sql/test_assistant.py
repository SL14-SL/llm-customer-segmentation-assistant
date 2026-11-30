"""Verify Text-to-SQL integration with the shared Ollama client."""

from unittest.mock import Mock

import pytest

from customer_segmentation_assistant.storage.schema import (
    DatasetColumn,
    DatasetSchema,
)
from customer_segmentation_assistant.text_to_sql import assistant
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    QueryDecision,
    UnsupportedDecision,
)


@pytest.mark.parametrize(
    ("response", "expected_type"),
    [
        (
            '{"kind":"query","sql":"SELECT COUNT(*) FROM customers"}',
            QueryDecision,
        ),
        (
            '{"kind":"clarification","question":"Which threshold?"}',
            ClarificationDecision,
        ),
        (
            '{"kind":"unsupported","message":"Historical data unavailable."}',
            UnsupportedDecision,
        ),
    ],
)
def test_generates_validated_decision(
    monkeypatch,
    response,
    expected_type,
):
    generate = Mock(return_value=response)

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        generate,
    )

    decision = assistant.generate_decision(
        "Test customer question",
        model="test-model",
    )

    assert isinstance(decision, expected_type)

    generate.assert_called_once_with(
        system=assistant.SYSTEM_PROMPT,
        prompt="Test customer question",
        schema=assistant.DECISION_SCHEMA,
        model="test-model",
        num_predict=512,
    )


def test_empty_question_does_not_call_model(monkeypatch):
    generate = Mock()

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        generate,
    )

    with pytest.raises(ValueError, match="Question must not be empty"):
        assistant.generate_decision("   ")

    generate.assert_not_called()


@pytest.fixture
def dataset_schema():
    return DatasetSchema(
        table_name="dataset",
        title="Sales Assistant",
        description="Retail sales transactions.",
        row_count=100,
        columns=(
            DatasetColumn("product", "VARCHAR"),
            DatasetColumn("revenue", "DOUBLE", "Net revenue in EUR"),
        ),
        business_rules=("Revenue excludes VAT.",),
    )


def test_generates_generic_query(monkeypatch, dataset_schema):
    generate = Mock(
        return_value=(
            '{"kind":"query",'
            '"sql":"SELECT SUM(revenue) FROM dataset"}'
        )
    )

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        generate,
    )

    decision = assistant.generate_decision(
        "What is the total revenue?",
        model="test-model",
        dataset_schema=dataset_schema,
    )

    assert decision == QueryDecision(
        sql="SELECT SUM(revenue) FROM dataset"
    )

    generate.assert_called_once()

    arguments = generate.call_args.kwargs

    assert arguments["system"] == assistant.build_dataset_prompt(
        dataset_schema
    )
    assert arguments["model"] == "test-model"
    assert arguments["schema"] == assistant.DECISION_SCHEMA
    assert arguments["prompt"] == "What is the total revenue?"


def test_generic_query_rejects_legacy_table(
    monkeypatch,
    dataset_schema,
):
    generate = Mock(
        return_value=(
            '{"kind":"query","sql":"SELECT * FROM customers"}'
        )
    )

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        generate,
    )

    with pytest.raises(ValueError):
        assistant.generate_decision(
            "Show all records.",
            dataset_schema=dataset_schema,
        )


def test_generic_query_enforces_requested_limit(
    monkeypatch,
    dataset_schema,
):
    generate = Mock(
        return_value=(
            '{"kind":"query",'
            '"sql":"SELECT product FROM dataset '
            'ORDER BY revenue DESC LIMIT 99"}'
        )
    )

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        generate,
    )

    decision = assistant.generate_decision(
        "Show the top 5 products.",
        dataset_schema=dataset_schema,
    )

    assert isinstance(decision, QueryDecision)
    assert decision.sql.endswith("LIMIT 5")


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (
            '{"kind":"clarification","question":"Which region?"}',
            ClarificationDecision(question="Which region?"),
        ),
        (
            '{"kind":"unsupported","message":"Data unavailable."}',
            UnsupportedDecision(message="Data unavailable."),
        ),
    ],
)
def test_generic_non_query_decisions(
    monkeypatch,
    dataset_schema,
    response,
    expected,
):
    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        Mock(return_value=response),
    )

    decision = assistant.generate_decision(
        "Test question",
        dataset_schema=dataset_schema,
    )

    assert decision == expected