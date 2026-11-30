"""Verify dynamic prompts for independent business datasets."""

import json

import pytest

from customer_segmentation_assistant.storage.schema import (
    DatasetColumn,
    DatasetSchema,
)
from customer_segmentation_assistant.text_to_sql.dataset_prompt import (
    build_dataset_prompt,
)


@pytest.fixture
def sales_schema():
    return DatasetSchema(
        table_name="dataset",
        title="Retail Sales Assistant",
        description="Retail sales transactions.",
        row_count=100,
        columns=(
            DatasetColumn(
                "order_id",
                "BIGINT",
                "Unique order identifier",
            ),
            DatasetColumn(
                "Net Revenue",
                "DECIMAL(10,2)",
                "Net revenue in EUR",
            ),
            DatasetColumn(
                "order_date",
                "DATE",
            ),
        ),
        business_rules=(
            "Revenue excludes VAT.",
        ),
        example_questions=(
            "What is the total revenue?",
        ),
    )


def extract_context(prompt):
    return json.loads(
        prompt.split(
            "Available dataset metadata:\n",
            maxsplit=1,
        )[1]
    )


def test_contains_configured_table(sales_schema):
    context = extract_context(
        build_dataset_prompt(sales_schema)
    )

    assert context["table"] == "dataset"


def test_contains_column_names_and_types(sales_schema):
    context = extract_context(
        build_dataset_prompt(sales_schema)
    )

    assert context["columns"] == [
        {
            "name": "order_id",
            "data_type": "BIGINT",
            "description": "Unique order identifier",
        },
        {
            "name": "Net Revenue",
            "data_type": "DECIMAL(10,2)",
            "description": "Net revenue in EUR",
        },
        {
            "name": "order_date",
            "data_type": "DATE",
            "description": "",
        },
    ]


def test_contains_business_rules(sales_schema):
    context = extract_context(
        build_dataset_prompt(sales_schema)
    )

    assert context["business_rules"] == [
        "Revenue excludes VAT."
    ]


def test_contains_dataset_description(sales_schema):
    context = extract_context(
        build_dataset_prompt(sales_schema)
    )

    assert context["description"] == (
        "Retail sales transactions."
    )


def test_omits_unnecessary_metadata(sales_schema):
    context = extract_context(
        build_dataset_prompt(sales_schema)
    )

    assert "row_count" not in context
    assert "example_questions" not in context
    assert "title" not in context


def test_has_no_hardcoded_churn_schema(sales_schema):
    prompt = build_dataset_prompt(sales_schema)

    assert "churn_probability" not in prompt
    assert "MonthlyCharges" not in prompt
    assert "customerID" not in prompt


def test_contains_sql_restrictions(sales_schema):
    prompt = build_dataset_prompt(sales_schema)

    assert "exactly one SELECT" in prompt
    assert "Do not use joins" in prompt
    assert "Do not access files" in prompt
    assert "Never invent columns" in prompt


def test_contains_supported_decisions(sales_schema):
    prompt = build_dataset_prompt(sales_schema)

    assert '"kind": "query"' in prompt
    assert '"kind": "clarification"' in prompt
    assert '"kind": "unsupported"' in prompt


def test_supports_english_and_german(sales_schema):
    prompt = build_dataset_prompt(sales_schema)

    assert "English and German" in prompt