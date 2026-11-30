"""Verify actionable messages for Ollama communication errors."""

import pytest

from customer_segmentation_assistant.llm.error_messages import (
    format_ollama_error,
    format_openai_error,
)
from customer_segmentation_assistant.llm.exceptions import (
    OllamaConnectionError,
    OllamaError,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaTimeoutError,
    OpenAIConfigurationError,
    OpenAIConnectionError,
    OpenAIHTTPError,
    OpenAIProviderError,
    OpenAIResponseError,
    OpenAITimeoutError,
)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            OllamaTimeoutError("Technical timeout"),
            "OLLAMA_TIMEOUT_SECONDS",
        ),
        (
            OllamaConnectionError("Connection refused"),
            "Check whether the Ollama server is running",
        ),
        (
            OllamaHTTPError(404),
            "configured model is available",
        ),
        (
            OllamaHTTPError(400),
            "HTTP 400",
        ),
        (
            OllamaHTTPError(500),
            "server error (500)",
        ),
        (
            OllamaHTTPError(503),
            "server error (503)",
        ),
        (
            OllamaResponseError("Invalid response"),
            "incomplete or invalid response",
        ),
        (
            OllamaError("Unknown error"),
            "An error occurred while communicating with Ollama",
        ),
    ],
)
def test_formats_actionable_error_message(error, expected):
    assert expected in format_ollama_error(error)


def test_does_not_expose_internal_exception_details():
    error = OllamaConnectionError("Internal technical details: DO-NOT-DISPLAY")

    message = format_ollama_error(error)

    assert "DO-NOT-DISPLAY" not in message


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            OpenAIConfigurationError("Invalid OPENAI_API_KEY"),
            "OPENAI_API_KEY",
        ),
        (
            OpenAITimeoutError("Technical timeout"),
            "timed out",
        ),
        (
            OpenAIConnectionError("Technical error"),
            "Could not connect",
        ),
        (
            OpenAIHTTPError(401),
            "API credentials",
        ),
        (
            OpenAIHTTPError(403),
            "permissions",
        ),
        (
            OpenAIHTTPError(404),
            "OPENAI_MODEL",
        ),
        (
            OpenAIHTTPError(429),
            "usage limit",
        ),
        (
            OpenAIHTTPError(500),
            "server error",
        ),
        (
            OpenAIHTTPError(400),
            "HTTP 400",
        ),
        (
            OpenAIResponseError("Invalid response"),
            "No SQL query has been accepted",
        ),
        (
            OpenAIProviderError("Unknown error"),
            "OpenAI request failed",
        ),
    ],
)
def test_formats_openai_errors(error, expected):
    assert expected in format_openai_error(error)