"""Exceptions raised by the shared Ollama client."""


class OllamaError(RuntimeError):
    """Base exception for Ollama communication failures."""


class OllamaConnectionError(OllamaError):
    """Raised when the Ollama server cannot be reached."""


class OllamaTimeoutError(OllamaError):
    """Raised when an Ollama request exceeds its network timeout."""


class OllamaHTTPError(OllamaError):
    """Raised when the Ollama API returns an HTTP error."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Ollama returned HTTP status {status_code}.")


class OllamaResponseError(OllamaError):
    """Raised when Ollama returns an invalid or incomplete response."""


class OpenAIProviderError(RuntimeError):
    """Base exception for OpenAI provider failures."""


class OpenAIConfigurationError(OpenAIProviderError):
    """Raised when the OpenAI configuration is invalid."""


class OpenAIConnectionError(OpenAIProviderError):
    """Raised when the OpenAI API cannot be reached."""


class OpenAITimeoutError(OpenAIProviderError):
    """Raised when an OpenAI request exceeds its timeout."""


class OpenAIHTTPError(OpenAIProviderError):
    """Raised when the OpenAI API returns an HTTP error."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(
            f"OpenAI returned HTTP status {status_code}."
        )


class OpenAIResponseError(OpenAIProviderError):
    """Raised when OpenAI returns an invalid or incomplete response."""