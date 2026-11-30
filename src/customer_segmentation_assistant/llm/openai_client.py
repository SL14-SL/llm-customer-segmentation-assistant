"""Generate structured model decisions using the OpenAI Responses API."""

import json
import math
import os

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    OpenAIError,
)

from customer_segmentation_assistant.llm.exceptions import (
    OpenAIConfigurationError,
    OpenAIConnectionError,
    OpenAIHTTPError,
    OpenAIProviderError,
    OpenAIResponseError,
    OpenAITimeoutError,
)

DEFAULT_OPENAI_MODEL = "gpt-5.4-2026-03-05"
DEFAULT_OPENAI_TIMEOUT = 180.0

OPENAI_BASE_URL = "https://api.openai.com/v1"


def get_openai_api_key() -> str:
    """Read and validate the configured API key."""
    key = os.getenv("OPENAI_API_KEY", "")

    if (
        not key
        or not key.isascii()
        or any(character.isspace() for character in key)
    ):
        raise OpenAIConfigurationError(
            "Set a valid OPENAI_API_KEY before using OpenAI."
        )

    return key


def get_openai_model() -> str:
    """Resolve the configured OpenAI model."""
    model = os.getenv(
        "OPENAI_MODEL",
        DEFAULT_OPENAI_MODEL,
    ).strip()

    if not model:
        raise OpenAIConfigurationError(
            "OPENAI_MODEL must not be empty."
        )

    return model


def get_openai_timeout() -> float:
    """Resolve a positive and finite API timeout."""
    value = os.getenv(
        "OPENAI_TIMEOUT_SECONDS",
        str(DEFAULT_OPENAI_TIMEOUT),
    )

    try:
        timeout = float(value)
    except ValueError as error:
        raise OpenAIConfigurationError(
            "OPENAI_TIMEOUT_SECONDS must be a number."
        ) from error

    if not math.isfinite(timeout) or timeout <= 0:
        raise OpenAIConfigurationError(
            "OPENAI_TIMEOUT_SECONDS must be positive and finite."
        )

    return timeout


def wrap_response_schema(
    schema: dict[str, object],
) -> dict[str, object]:
    """Wrap an existing decision schema in a supported root object."""
    return {
        "type": "object",
        "properties": {
            "decision": schema,
        },
        "required": ["decision"],
        "additionalProperties": False,
    }


def unwrap_response(raw: str) -> str:
    """Convert the OpenAI response into the existing decision format."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as error:
        raise OpenAIResponseError(
            "OpenAI returned invalid JSON."
        ) from error

    if (
        not isinstance(payload, dict)
        or set(payload) != {"decision"}
        or not isinstance(payload["decision"], dict)
    ):
        raise OpenAIResponseError(
            "OpenAI returned an invalid decision structure."
        )

    return json.dumps(
        payload["decision"],
        ensure_ascii=False,
    )


def generate_openai_structured_response(
    *,
    system: str,
    prompt: str,
    schema: dict[str, object],
    model: str | None = None,
    num_predict: int = 512,
) -> str:
    """Generate a structured decision without executing SQL."""
    api_key = get_openai_api_key()
    timeout = get_openai_timeout()

    selected_model = (
        get_openai_model()
        if model is None
        else model.strip()
    )

    if not selected_model:
        raise OpenAIConfigurationError(
            "The OpenAI model must not be empty."
        )

    wrapped_system = (
        f"{system}\n\n"
        "For this API response, place the complete JSON decision "
        "inside the required top-level 'decision' object."
    )

    payload = {
        "model": selected_model,
        "input": [
            {
                "role": "system",
                "content": wrapped_system,
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "temperature": 0,
        "reasoning": {
            "effort": "none",
        },
        "max_output_tokens": num_predict,
        "store": False,
        "text": {
            "format": {
                "type": "json_schema",
                "name": "sql_assistant_decision",
                "strict": True,
                "schema": wrap_response_schema(schema),
            },
        },
    }

    try:
        with OpenAI(
            api_key=api_key,
            base_url=OPENAI_BASE_URL,
            timeout=timeout,
            max_retries=0,
        ) as client:
            response = client.responses.create(**payload)

    except APITimeoutError as error:
        raise OpenAITimeoutError(
            "The OpenAI request timed out."
        ) from error

    except APIConnectionError as error:
        raise OpenAIConnectionError(
            "Could not connect to the OpenAI API."
        ) from error

    except APIStatusError as error:
        raise OpenAIHTTPError(
            error.status_code
        ) from error

    except OpenAIError as error:
        raise OpenAIProviderError(
            "The OpenAI request failed."
        ) from error

    if response.status != "completed":
        raise OpenAIResponseError(
            "OpenAI did not complete its response."
        )

    raw = response.output_text

    if not isinstance(raw, str) or not raw.strip():
        raise OpenAIResponseError(
            "OpenAI returned an empty or refused response."
        )

    return unwrap_response(raw)