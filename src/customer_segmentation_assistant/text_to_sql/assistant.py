"""Generate validated assistant decisions using local Ollama."""

from customer_segmentation_assistant.config import DEFAULT_MODEL
from customer_segmentation_assistant.llm.client import generate_structured_response
from customer_segmentation_assistant.llm.openai_client import (
    generate_openai_structured_response,
)
from customer_segmentation_assistant.storage.schema import DatasetSchema
from customer_segmentation_assistant.text_to_sql.dataset_prompt import (
    build_dataset_prompt,
)
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    QueryDecision,
    UnsupportedDecision,
    parse_decision,
)
from customer_segmentation_assistant.text_to_sql.prompts import SYSTEM_PROMPT
from customer_segmentation_assistant.text_to_sql.row_limits import enforce_row_limit

DECISION_SCHEMA = {
    "anyOf": [
        {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["query"]},
                "sql": {"type": "string"},
            },
            "required": ["kind", "sql"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["clarification"],
                },
                "question": {"type": "string"},
            },
            "required": ["kind", "question"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["unsupported"],
                },
                "message": {"type": "string"},
            },
            "required": ["kind", "message"],
            "additionalProperties": False,
        },
    ]
}


def generate_decision(
    question: str,
    *,
    model: str | None = None,
    customer_messages: list[str] | None = None,
    dataset_schema: DatasetSchema | None = None,
    provider: str = "ollama",
) -> QueryDecision | ClarificationDecision | UnsupportedDecision:
    """Generate one decision without executing SQL."""
    if not question.strip():
        raise ValueError("Question must not be empty.")

    system_prompt = (
        SYSTEM_PROMPT
        if dataset_schema is None
        else build_dataset_prompt(dataset_schema)
    )

    if provider == "ollama":
        raw = generate_structured_response(
            system=system_prompt,
            prompt=question,
            schema=DECISION_SCHEMA,
            model=DEFAULT_MODEL if model is None else model,
            num_predict=512,
        )

    elif provider == "openai":
        raw = generate_openai_structured_response(
            system=system_prompt,
            prompt=question,
            schema=DECISION_SCHEMA,
            model=model,
            num_predict=512,
        )

    else:
        raise ValueError(f"Unsupported model provider: {provider}")

    if dataset_schema is None:
        decision = parse_decision(raw)
    else:
        decision = parse_decision(
            raw,
            table_name=dataset_schema.table_name,
        )

    if isinstance(decision, QueryDecision):
        messages = (
            customer_messages
            if customer_messages is not None
            else [question]
        )

        if dataset_schema is None:
            return enforce_row_limit(
                decision,
                messages,
            )

        return enforce_row_limit(
            decision,
            messages,
            table_name=dataset_schema.table_name,
            generic=True,
        )

    return decision