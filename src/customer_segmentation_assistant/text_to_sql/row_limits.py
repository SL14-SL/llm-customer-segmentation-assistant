"""Apply explicit result limits independently of generated SQL."""

import re

from sqlglot import exp, parse_one

from customer_segmentation_assistant.storage.sql_policy import (
    DEFAULT_TABLE,
    validate_sql,
)
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    QueryDecision,
)

COUNT_PATTERNS = (
    r"\b(?:top|bottom|first|last)\s+([1-9]\d*)\b",
    (
        r"\b(?:show|return|list|give)(?:\s+me)?\s+(?:the\s+)?([1-9]\d*)"
        r"\s+(?:customers?|rows?|records?|results?)\b"
    ),
    r"\blimit(?:\s+(?:it|results?|customers?))?\s+(?:to\s+)?([1-9]\d*)\b",
)

ALL_PATTERN = (
    r"\b(?:all|every)\s+(?:(?:the|matching)\s+)*"
    r"(?:customers?|rows?|records?|results?)\b"
    r"|\b(?:no|without)\s+(?:a\s+)?limit\b"
)

GENERIC_COUNT_PATTERNS = (
    *COUNT_PATTERNS,
    (
        r"\b(?:show|return|list|give)(?:\s+me)?\s+(?:the\s+)?"
        r"([1-9]\d*)\s+"
        r"(?:products?|orders?|transactions?|items?|entries?)\b"
    ),
    r"\b(?:die\s+)?(?:ersten|letzten|besten)\s+([1-9]\d*)\b",
    (
        r"\b(?:zeige|liste|gib)(?:\s+mir)?\s+(?:die\s+)?"
        r"([1-9]\d*)\s+"
        r"(?:zeilen|ergebnisse|datensätze|produkte|bestellungen|kunden)\b"
    ),
    (
        r"\b(?:begrenze|beschränke)(?:\s+die)?"
        r"(?:\s+ergebnisse)?\s+auf\s+([1-9]\d*)\b"
    ),
)

GENERIC_ALL_PATTERN = (
    ALL_PATTERN
    + r"|\b(?:all|every)\s+(?:matching\s+)?"
    r"(?:products?|orders?|transactions?|items?|entries?)\b"
    + r"|\balle\s+(?:passenden\s+)?"
    r"(?:zeilen|ergebnisse|datensätze|produkte|bestellungen|kunden)\b"
    + r"|\bohne\s+(?:limit|begrenzung)\b"
)


def enforce_row_limit(
    decision: QueryDecision,
    customer_messages: list[str],
    *,
    table_name: str = DEFAULT_TABLE,
    generic: bool = False,
) -> QueryDecision | ClarificationDecision:
    """Enforce recognized result limits across clarification answers."""
    requested_limit = None
    explicit_request = False

    count_patterns = (
        GENERIC_COUNT_PATTERNS if generic else COUNT_PATTERNS
    )
    all_pattern = GENERIC_ALL_PATTERN if generic else ALL_PATTERN

    for message in customer_messages:
        counts = {
            int(match.group(1))
            for pattern in count_patterns
            for match in re.finditer(
                pattern,
                message,
                re.IGNORECASE,
            )
        }

        wants_all = (
            re.search(
                all_pattern,
                message,
                re.IGNORECASE,
            )
            is not None
        )

        if len(counts) > 1 or (counts and wants_all):
            return ClarificationDecision(
                question=(
                    "Please specify one result limit, such as 'top 5', "
                    "or request all matching rows."
                    if generic
                    else (
                        "Please specify one result limit, such as 'top 5', "
                        "or say 'all matching customers'."
                    )
                )
            )

        if wants_all:
            requested_limit = None
            explicit_request = True
        elif counts:
            requested_limit = counts.pop()
            explicit_request = True

    validate_sql(
        decision.sql,
        table_name=table_name,
    )

    query = parse_one(decision.sql, read="duckdb")

    if not isinstance(query, exp.Select):
        raise TypeError("Expected a SELECT query.")

    if query.args.get("offset") is not None:
        raise ValueError("Result offsets are not supported.")

    # Generic questions may use business-specific expressions
    # that are not covered by the deterministic count patterns.
    if generic and not explicit_request:
        return decision

    query.set("limit", None)

    if requested_limit is not None:
        query = query.limit(requested_limit)

    sql = query.sql(dialect="duckdb")

    validate_sql(
        sql,
        table_name=table_name,
    )

    return QueryDecision(sql=sql)