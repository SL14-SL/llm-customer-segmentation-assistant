"""Verify the Text-to-SQL interface without live model inference."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from customer_segmentation_assistant.demo.text_to_sql import (
    create_text_sql_demo,
)
from customer_segmentation_assistant.llm.exceptions import (
    OllamaConnectionError,
    OllamaTimeoutError,
    OpenAIConnectionError,
    OpenAIHTTPError,
    OpenAIResponseError,
)
from customer_segmentation_assistant.storage import database
from customer_segmentation_assistant.storage.import_data import (
    import_dataset,
)
from customer_segmentation_assistant.text_to_sql import assistant

PROJECT_ROOT = Path(__file__).resolve().parents[3]
APP_PATH = PROJECT_ROOT / "streamlit_app.py"


@pytest.fixture
def app(tmp_path, monkeypatch):
    """Start the interface with an isolated synthetic database."""
    monkeypatch.setenv("SQL_ASSISTANT_MODE", "demo")
    monkeypatch.delenv("CUSTOMER_DATABASE", raising=False)
    monkeypatch.delenv("DATASET_METADATA", raising=False)
    monkeypatch.setenv("SQL_PROVIDER", "ollama")
    database_path = tmp_path / "customers.duckdb"

    create_text_sql_demo(database_path)

    original_query = database.query_dataframe

    def query_test_database(sql, *args, **kwargs):
        kwargs["database"] = database_path
        return original_query(sql, *args, **kwargs)

    monkeypatch.setattr(
        database,
        "DEFAULT_DATABASE",
        database_path,
    )
    monkeypatch.setattr(
        database,
        "query_dataframe",
        query_test_database,
    )
    monkeypatch.setenv("SYNTHETIC_DEMO", "1")

    model = Mock(side_effect=AssertionError("Unexpected model request."))

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        model,
    )

    application = AppTest.from_file(
        str(APP_PATH),
        default_timeout=15,
    ).run()

    assert not application.exception

    return application, model


def submit_question(application, question):
    """Submit a chat message and complete the resulting rerun."""
    application.chat_input[0].set_value(question).run()

    assert not application.exception


def last_reply(application):
    """Return the latest rendered assistant message."""
    return application.chat_message[-1].markdown[0].value


def test_application_starts(app):
    application, model = app

    assert any(
        title.value == "Customer Segmentation Assistant" for title in application.title
    )

    assert len(application.chat_input) == 1

    assert any(
        "Synthetic demo: 300 fictional customers" in item.value
        for item in application.info
    )

    model.assert_not_called()


def test_successful_query(app):
    application, model = app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "query",
            "sql": "SELECT COUNT(*) AS customer_count FROM customers",
        }
    )

    submit_question(
        application,
        "How many customers are in the dataset?",
    )

    assert last_reply(application) == "Your query returned 1 row."

    assert len(application.dataframe) == 1
    assert application.dataframe[0].value.iloc[0, 0] == 300

    assert not application.session_state["pending_context"]
    assert application.session_state["clarification_count"] == 0

    model.assert_called_once()


def test_clarification_and_follow_up(app):
    application, model = app

    model.side_effect = [
        json.dumps(
            {
                "kind": "clarification",
                "question": "Which minimum churn probability should I use?",
            }
        ),
        json.dumps(
            {
                "kind": "query",
                "sql": (
                    "SELECT COUNT(*) AS customer_count FROM customers "
                    "WHERE churn_probability >= 0.7"
                ),
            }
        ),
    ]

    submit_question(
        application,
        "How many customers are high risk?",
    )

    assert last_reply(application) == "Which minimum churn probability should I use?"

    assert application.session_state["clarification_count"] == 1
    assert application.session_state["pending_context"]
    assert len(application.dataframe) == 0

    submit_question(application, "At least 70%.")

    assert last_reply(application) == "Your query returned 1 row."
    assert len(application.dataframe) == 1

    assert application.session_state["clarification_count"] == 0
    assert not application.session_state["pending_context"]

    assert model.call_count == 2

    second_prompt = model.call_args_list[1].kwargs["prompt"]

    assert "How many customers are high risk?" in second_prompt
    assert "At least 70%." in second_prompt


def test_unsupported_request(app):
    application, model = app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "unsupported",
            "message": "Historical churn outcomes are not available.",
        }
    )

    submit_question(
        application,
        "How many customers actually churned last year?",
    )

    assert last_reply(application) == "Historical churn outcomes are not available."

    assert len(application.dataframe) == 0
    assert not application.session_state["pending_context"]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            OllamaTimeoutError("Technical timeout"),
            "The model request timed out.",
        ),
        (
            OllamaConnectionError("Connection refused"),
            "Could not connect to Ollama.",
        ),
    ],
)
def test_displays_actionable_model_errors(app, error, expected):
    application, model = app

    model.side_effect = error

    submit_question(
        application,
        "How many customers are in the dataset?",
    )

    assert expected in last_reply(application)
    assert len(application.dataframe) == 0


def test_resets_conversation(app):
    application, model = app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "clarification",
            "question": "Which threshold should I use?",
        }
    )

    submit_question(application, "Show high-risk customers.")

    assert application.session_state["messages"]
    assert application.session_state["pending_context"]

    reset_button = next(
        button
        for button in application.sidebar.button
        if button.label == "New conversation"
    )

    reset_button.click().run()

    assert not application.exception
    assert not application.session_state["messages"]
    assert not application.session_state["pending_context"]
    assert application.session_state["clarification_count"] == 0

    assert model.call_count == 1



@pytest.fixture
def customer_app(tmp_path, monkeypatch):
    """Start the generic interface with independent sales data."""
    source = tmp_path / "sales.csv"
    database_path = tmp_path / "dataset.duckdb"
    metadata_path = tmp_path / "metadata.json"

    source.write_text(
        "order_id,product,revenue,region\n"
        "1001,Product A,150,North\n"
        "1002,Product B,200,South\n"
        "1003,Product A,75,North\n",
        encoding="utf-8",
    )

    import_dataset(source, database_path)

    metadata_path.write_text(
        json.dumps(
            {
                "title": "Retail Sales Assistant",
                "description": "Retail sales transactions.",
                "columns": {
                    "revenue": "Net revenue in EUR",
                },
                "business_rules": [
                    "Revenue excludes VAT.",
                ],
                "example_questions": [
                    "What is the total revenue?",
                    "Which region has the highest revenue?",
                ],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "customer",
    )
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        str(database_path),
    )
    monkeypatch.setenv(
        "DATASET_METADATA",
        str(metadata_path),
    )
    monkeypatch.setenv("SQL_PROVIDER", "ollama")

    # Customer mode must not display the legacy demo banner,
    # even if this flag is present.
    monkeypatch.setenv("SYNTHETIC_DEMO", "1")

    model = Mock(
        side_effect=AssertionError(
            "Unexpected model request."
        )
    )

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        model,
    )

    application = AppTest.from_file(
        str(APP_PATH),
        default_timeout=15,
    ).run()

    assert not application.exception

    return application, model


def test_customer_application_starts(customer_app):
    application, model = customer_app

    assert any(
        title.value == "Retail Sales Assistant"
        for title in application.title
    )

    assert len(application.chat_input) == 1

    assert not any(
        "Synthetic demo" in item.value
        for item in application.info
    )

    assert any(
        item.label == "Records" and item.value == "3"
        for item in application.sidebar.metric
    )

    assert any(
        item.label == "Columns" and item.value == "4"
        for item in application.sidebar.metric
    )

    assert any(
        "What is the total revenue?" in item.value
        for item in application.sidebar.markdown
    )

    model.assert_not_called()


def test_customer_application_executes_query(customer_app):
    application, model = customer_app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "query",
            "sql": (
                "SELECT SUM(revenue) AS total_revenue "
                "FROM dataset"
            ),
        }
    )

    submit_question(
        application,
        "What is the total revenue?",
    )

    assert last_reply(application) == (
        "Your query returned 1 row."
    )

    assert len(application.dataframe) == 1
    assert application.dataframe[0].value.iloc[0, 0] == 425

    prompt = model.call_args.kwargs["system"]

    assert "Revenue excludes VAT." in prompt
    assert "Net revenue in EUR" in prompt
    assert "churn_probability" not in prompt

    assert "Product A" not in prompt
    assert "Product B" not in prompt

    message = application.session_state["messages"][-1]

    assert message["filename"].startswith("result_")
    assert message["filename"].endswith(".csv")
    assert b"total_revenue" in message["csv"]
    assert b"425" in message["csv"]


def test_customer_application_clarification(customer_app):
    application, model = customer_app

    model.side_effect = [
        json.dumps(
            {
                "kind": "clarification",
                "question": "Which minimum revenue should I use?",
            }
        ),
        json.dumps(
            {
                "kind": "query",
                "sql": (
                    "SELECT COUNT(*) AS total "
                    "FROM dataset WHERE revenue >= 100"
                ),
            }
        ),
    ]

    submit_question(
        application,
        "How many high-value orders are there?",
    )

    assert last_reply(application) == (
        "Which minimum revenue should I use?"
    )

    assert application.session_state["pending_context"]
    assert len(application.dataframe) == 0

    submit_question(
        application,
        "At least 100 EUR.",
    )

    assert application.dataframe[0].value.iloc[0, 0] == 2
    assert not application.session_state["pending_context"]
    assert application.session_state["clarification_count"] == 0

    second_prompt = model.call_args_list[1].kwargs["prompt"]

    assert "How many high-value orders" in second_prompt
    assert "At least 100 EUR." in second_prompt


def test_customer_application_rejects_unauthorized_table(
    customer_app,
):
    application, model = customer_app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "query",
            "sql": "SELECT * FROM customers",
        }
    )

    submit_question(
        application,
        "Show all customers.",
    )

    assert "could not be completed" in last_reply(application)
    assert len(application.dataframe) == 0


def test_customer_application_handles_unsupported_request(
    customer_app,
):
    application, model = customer_app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "unsupported",
            "message": "Profit data is unavailable.",
        }
    )

    submit_question(
        application,
        "What is the total profit?",
    )

    assert last_reply(application) == (
        "Profit data is unavailable."
    )
    assert len(application.dataframe) == 0


def test_customer_application_handles_empty_results(customer_app):
    application, model = customer_app

    model.side_effect = None
    model.return_value = json.dumps(
        {
            "kind": "query",
            "sql": (
                "SELECT * FROM dataset WHERE revenue > 10000"
            ),
        }
    )

    submit_question(
        application,
        "Show orders with revenue above 10000.",
    )

    assert last_reply(application) == (
        "Your query returned 0 rows."
    )

    assert any(
        item.value == "No matching records."
        for item in application.info
    )


def test_customer_application_rejects_missing_configuration(
    monkeypatch,
):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "customer",
    )
    monkeypatch.delenv(
        "CUSTOMER_DATABASE",
        raising=False,
    )

    model = Mock()

    monkeypatch.setattr(
        assistant,
        "generate_structured_response",
        model,
    )

    application = AppTest.from_file(
        str(APP_PATH),
        default_timeout=15,
    ).run()

    assert not application.exception
    assert len(application.chat_input) == 0

    assert any(
        "CUSTOMER_DATABASE is required" in item.value
        for item in application.error
    )

    model.assert_not_called()


@pytest.fixture
def openai_customer_app(customer_app, monkeypatch):
    _, ollama_model = customer_app

    monkeypatch.setenv("SQL_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MODEL", "test-openai-model")

    openai_model = Mock(
        return_value=json.dumps(
            {
                "kind": "query",
                "sql": (
                    "SELECT SUM(revenue) AS total_revenue "
                    "FROM dataset"
                ),
            }
        )
    )

    monkeypatch.setattr(
        assistant,
        "generate_openai_structured_response",
        openai_model,
    )

    application = AppTest.from_file(
        str(APP_PATH),
        default_timeout=15,
    ).run()

    assert not application.exception

    return application, openai_model, ollama_model


def test_openai_customer_application_starts(
    openai_customer_app,
):
    application, openai_model, ollama_model = (
        openai_customer_app
    )

    assert any(
        item.value == "OpenAI"
        for item in application.sidebar.markdown
    )

    assert any(
        "dataset metadata are sent to OpenAI" in item.value
        for item in application.sidebar.caption
    )

    openai_model.assert_not_called()
    ollama_model.assert_not_called()


def test_openai_customer_application_executes_query(
    openai_customer_app,
):
    application, openai_model, ollama_model = (
        openai_customer_app
    )

    submit_question(
        application,
        "What is the total revenue?",
    )

    assert last_reply(application) == (
        "Your query returned 1 row."
    )

    assert len(application.dataframe) == 1
    assert application.dataframe[0].value.iloc[0, 0] == 425

    arguments = openai_model.call_args.kwargs

    assert arguments["model"] == "test-openai-model"
    assert "Revenue excludes VAT." in arguments["system"]

    assert "Product A" not in arguments["system"]
    assert "Product B" not in arguments["system"]

    message = application.session_state["messages"][-1]

    assert b"total_revenue" in message["csv"]
    assert b"425" in message["csv"]

    openai_model.assert_called_once()
    ollama_model.assert_not_called()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            OpenAIConnectionError("Technical error"),
            "Could not connect to OpenAI",
        ),
        (
            OpenAIHTTPError(401),
            "API credentials",
        ),
        (
            OpenAIHTTPError(429),
            "usage limit",
        ),
        (
            OpenAIResponseError("Invalid response"),
            "No SQL query has been accepted",
        ),
    ],
)
def test_openai_customer_application_handles_errors(
    openai_customer_app,
    error,
    expected,
):
    application, openai_model, ollama_model = (
        openai_customer_app
    )

    openai_model.side_effect = error

    submit_question(
        application,
        "What is the total revenue?",
    )

    assert expected in last_reply(application)
    assert len(application.dataframe) == 0

    ollama_model.assert_not_called()