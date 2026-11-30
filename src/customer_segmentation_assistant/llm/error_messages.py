"""Provide user-friendly messages for Ollama communication errors."""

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


def format_ollama_error(error: OllamaError) -> str:
    """Convert a technical Ollama error into an actionable message."""
    if isinstance(error, OllamaTimeoutError):
        return (
            "The model request timed out. "
            "Try again or increase OLLAMA_TIMEOUT_SECONDS. "
            "Avoid concurrent model requests on slower hardware."
        )

    if isinstance(error, OllamaConnectionError):
        return (
            "Could not connect to Ollama. "
            "Check whether the Ollama server is running and reachable."
        )

    if isinstance(error, OllamaHTTPError):
        if error.status_code == 404:
            return (
                "Ollama returned HTTP 404. "
                "Check whether the configured model is available "
                "and the Ollama endpoint is correct."
            )

        if error.status_code >= 500:
            return (
                f"Ollama returned a server error ({error.status_code}). "
                "Check the server logs and available system resources."
            )

        return (
            f"Ollama rejected the request (HTTP {error.status_code}). "
            "Check the model and server configuration."
        )

    if isinstance(error, OllamaResponseError):
        return (
            "The model returned an incomplete or invalid response. "
            "Please try again or rephrase your request."
        )

    return (
        "An error occurred while communicating with Ollama. "
        "Please try again or check the server configuration."
    )


def format_openai_error(
    error: OpenAIProviderError,
) -> str:
    """Convert an OpenAI error into an actionable message."""
    if isinstance(error, OpenAIConfigurationError):
        return str(error)

    if isinstance(error, OpenAITimeoutError):
        return (
            "The OpenAI request timed out. "
            "Try again or increase OPENAI_TIMEOUT_SECONDS."
        )

    if isinstance(error, OpenAIConnectionError):
        return (
            "Could not connect to OpenAI. "
            "Check your internet connection."
        )

    if isinstance(error, OpenAIHTTPError):
        if error.status_code == 401:
            return (
                "OpenAI rejected the API credentials. "
                "Check OPENAI_API_KEY."
            )

        if error.status_code == 403:
            return (
                "Access to the OpenAI API was denied. "
                "Check your project permissions and model access."
            )

        if error.status_code == 404:
            return (
                "The configured OpenAI model could not be accessed. "
                "Check OPENAI_MODEL and model availability."
            )

        if error.status_code == 429:
            return (
                "OpenAI returned a rate or usage limit error. "
                "Check your API usage limits and available credit."
            )

        if error.status_code >= 500:
            return (
                "OpenAI returned a server error. "
                "Please try again later."
            )

        return (
            f"OpenAI rejected the request "
            f"(HTTP {error.status_code}). "
            "Check the model and request configuration."
        )

    if isinstance(error, OpenAIResponseError):
        return (
            "OpenAI returned an incomplete or invalid response. "
            "No SQL query has been accepted. "
            "Please try again or rephrase your question."
        )

    return (
        "The OpenAI request failed. "
        "Check the provider configuration and try again."
    )