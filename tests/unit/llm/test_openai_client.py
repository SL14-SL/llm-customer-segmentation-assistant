"""Verify OpenAI structured generation without live API requests."""

import json
from unittest.mock import MagicMock, Mock

import httpx2
import pytest
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
)

from customer_segmentation_assistant.llm import openai_client
from customer_segmentation_assistant.llm.exceptions import (
    OpenAIConfigurationError,
    OpenAIConnectionError,
    OpenAIHTTPError,
    OpenAIResponseError,
    OpenAITimeoutError,
)
from customer_segmentation_assistant.text_to_sql.assistant import (
    DECISION_SCHEMA,
)
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    QueryDecision,
    UnsupportedDecision,
    parse_decision,
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in (
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "OPENAI_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)

    monkeypatch.setenv(
        "OPENAI_API_KEY",
        "test-api-key",
    )


@pytest.fixture
def mocked_client(monkeypatch):
    constructor = MagicMock()

    client = constructor.return_value.__enter__.return_value

    client.responses.create.return_value = Mock(
        status="completed",
        output_text=json.dumps(
            {
                "decision": {
                    "kind": "query",
                    "sql": "SELECT COUNT(*) FROM dataset",
                }
            }
        ),
    )

    monkeypatch.setattr(
        openai_client,
        "OpenAI",
        constructor,
    )

    return constructor, client


def generate():
    return openai_client.generate_openai_structured_response(
        system="Generate a read-only SQL decision.",
        prompt="How many records are available?",
        schema=DECISION_SCHEMA,
    )


def test_successful_generation(mocked_client):
    raw = generate()

    assert json.loads(raw) == {
        "kind": "query",
        "sql": "SELECT COUNT(*) FROM dataset",
    }


def test_client_configuration(mocked_client):
    constructor, _ = mocked_client

    generate()

    constructor.assert_called_once_with(
        api_key="test-api-key",
        base_url="https://api.openai.com/v1",
        timeout=180.0,
        max_retries=0,
    )


def test_request_payload(mocked_client):
    _, client = mocked_client

    generate()

    payload = client.responses.create.call_args.kwargs

    assert payload["model"] == (
        openai_client.DEFAULT_OPENAI_MODEL
    )
    assert payload["temperature"] == 0
    assert payload["reasoning"] == {"effort": "none"}
    assert payload["max_output_tokens"] == 512
    assert payload["store"] is False

    assert payload["input"][0]["role"] == "system"
    assert "top-level 'decision'" in (
        payload["input"][0]["content"]
    )

    assert payload["input"][1] == {
        "role": "user",
        "content": "How many records are available?",
    }

    response_format = payload["text"]["format"]

    assert response_format["type"] == "json_schema"
    assert response_format["strict"] is True

    schema = response_format["schema"]

    assert schema["type"] == "object"
    assert schema["required"] == ["decision"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["decision"] == DECISION_SCHEMA
    assert "anyOf" not in schema


def test_configured_model_and_timeout(
    monkeypatch,
    mocked_client,
):
    constructor, client = mocked_client

    monkeypatch.setenv(
        "OPENAI_MODEL",
        "configured-model",
    )
    monkeypatch.setenv(
        "OPENAI_TIMEOUT_SECONDS",
        "45",
    )

    generate()

    assert constructor.call_args.kwargs["timeout"] == 45
    assert (
        client.responses.create.call_args.kwargs["model"]
        == "configured-model"
    )


def test_explicit_model_overrides_environment(
    monkeypatch,
    mocked_client,
):
    _, client = mocked_client

    monkeypatch.setenv(
        "OPENAI_MODEL",
        "configured-model",
    )

    openai_client.generate_openai_structured_response(
        system="Generate SQL.",
        prompt="Count records.",
        schema=DECISION_SCHEMA,
        model="explicit-model",
        num_predict=256,
    )

    payload = client.responses.create.call_args.kwargs

    assert payload["model"] == "explicit-model"
    assert payload["max_output_tokens"] == 256


@pytest.mark.parametrize(
    "key",
    [
        "",
        " ",
        "invalid key",
        "invalid\nkey",
        "ungültig",
    ],
)
def test_rejects_invalid_api_key(
    monkeypatch,
    mocked_client,
    key,
):
    constructor, _ = mocked_client

    monkeypatch.setenv("OPENAI_API_KEY", key)

    with pytest.raises(
        OpenAIConfigurationError,
        match="OPENAI_API_KEY",
    ):
        generate()

    constructor.assert_not_called()


def test_rejects_missing_api_key(
    monkeypatch,
    mocked_client,
):
    constructor, _ = mocked_client

    monkeypatch.delenv("OPENAI_API_KEY")

    with pytest.raises(OpenAIConfigurationError):
        generate()

    constructor.assert_not_called()


@pytest.mark.parametrize(
    "value",
    ["0", "-1", "nan", "inf", "invalid"],
)
def test_rejects_invalid_timeout(
    monkeypatch,
    mocked_client,
    value,
):
    constructor, _ = mocked_client

    monkeypatch.setenv(
        "OPENAI_TIMEOUT_SECONDS",
        value,
    )

    with pytest.raises(
        OpenAIConfigurationError,
        match="OPENAI_TIMEOUT_SECONDS",
    ):
        generate()

    constructor.assert_not_called()


def test_rejects_empty_model(
    monkeypatch,
    mocked_client,
):
    constructor, _ = mocked_client

    monkeypatch.setenv("OPENAI_MODEL", " ")

    with pytest.raises(OpenAIConfigurationError):
        generate()

    constructor.assert_not_called()


@pytest.mark.parametrize(
    ("status", "output_text"),
    [
        ("incomplete", "{}"),
        ("failed", "{}"),
        ("completed", ""),
        ("completed", " "),
        ("completed", None),
        ("completed", "invalid json"),
        ("completed", "[]"),
        ("completed", "{}"),
        ("completed", '{"decision": null}'),
        ("completed", '{"decision": "invalid"}'),
        (
            "completed",
            '{"decision": {}, "extra": true}',
        ),
    ],
)
def test_rejects_invalid_responses(
    mocked_client,
    status,
    output_text,
):
    _, client = mocked_client

    client.responses.create.return_value = Mock(
        status=status,
        output_text=output_text,
    )

    with pytest.raises(OpenAIResponseError):
        generate()


def test_timeout_error(mocked_client):
    _, client = mocked_client

    request = httpx2.Request(
        "POST",
        "https://api.openai.com/v1/responses",
    )

    client.responses.create.side_effect = APITimeoutError(
        request=request,
    )

    with pytest.raises(OpenAITimeoutError):
        generate()

    client.responses.create.assert_called_once()


def test_connection_error(mocked_client):
    _, client = mocked_client

    request = httpx2.Request(
        "POST",
        "https://api.openai.com/v1/responses",
    )

    client.responses.create.side_effect = APIConnectionError(
        request=request,
    )

    with pytest.raises(OpenAIConnectionError):
        generate()


@pytest.mark.parametrize(
    "status_code",
    [400, 401, 403, 404, 429, 500, 503],
)
def test_http_error(mocked_client, status_code):
    _, client = mocked_client

    request = httpx2.Request(
        "POST",
        "https://api.openai.com/v1/responses",
    )

    response = httpx2.Response(
        status_code,
        request=request,
    )

    client.responses.create.side_effect = APIStatusError(
        "Sensitive upstream error details",
        response=response,
        body=None,
    )

    with pytest.raises(OpenAIHTTPError) as captured:
        generate()

    assert captured.value.status_code == status_code
    assert "Sensitive" not in str(captured.value)


@pytest.mark.parametrize(
    ("decision", "expected"),
    [
        (
            {
                "kind": "query",
                "sql": "SELECT COUNT(*) FROM dataset",
            },
            QueryDecision(
                sql="SELECT COUNT(*) FROM dataset"
            ),
        ),
        (
            {
                "kind": "clarification",
                "question": "Which threshold?",
            },
            ClarificationDecision(
                question="Which threshold?"
            ),
        ),
        (
            {
                "kind": "unsupported",
                "message": "Data unavailable.",
            },
            UnsupportedDecision(
                message="Data unavailable."
            ),
        ),
    ],
)
def test_compatible_with_existing_decisions(
    mocked_client,
    decision,
    expected,
):
    _, client = mocked_client

    client.responses.create.return_value = Mock(
        status="completed",
        output_text=json.dumps(
            {"decision": decision}
        ),
    )

    raw = generate()

    parsed = parse_decision(
        raw,
        table_name="dataset",
    )

    assert parsed == expected


def test_openai_response_cannot_bypass_sql_policy(
    mocked_client,
):
    _, client = mocked_client

    client.responses.create.return_value = Mock(
        status="completed",
        output_text=json.dumps(
            {
                "decision": {
                    "kind": "query",
                    "sql": "DELETE FROM dataset",
                }
            }
        ),
    )

    raw = generate()

    with pytest.raises(ValueError):
        parse_decision(
            raw,
            table_name="dataset",
        )