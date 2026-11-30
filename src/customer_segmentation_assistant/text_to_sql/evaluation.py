"""Evaluate Text-to-SQL decisions against independent reference results."""

import math
from numbers import Real
from pathlib import Path
from time import perf_counter

import duckdb
import pandas as pd

from customer_segmentation_assistant.llm.exceptions import (
    OllamaError,
    OpenAIProviderError,
)
from customer_segmentation_assistant.storage.database import (
    query_dataframe,
)
from customer_segmentation_assistant.storage.schema import DatasetSchema
from customer_segmentation_assistant.text_to_sql.assistant import (
    generate_decision,
)
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    QueryDecision,
    UnsupportedDecision,
)

DEFAULT_ABSOLUTE_TOLERANCE = 1e-6
MAX_RESULT_PREVIEW_ROWS = 10


def values_match(
    actual: object,
    expected: object,
    *,
    absolute_tolerance: float,
) -> bool:
    """Compare scalar values while allowing numeric rounding differences."""
    if expected is None:
        return bool(pd.isna(actual))

    if pd.isna(actual):
        return False

    if isinstance(expected, bool):
        return (
            not isinstance(actual, str)
            and actual == expected
            and str(actual) in {"True", "False"}
        )

    if isinstance(expected, Real):
        if isinstance(actual, bool) or not isinstance(actual, Real):
            return False

        return math.isclose(
            float(actual),
            float(expected),
            rel_tol=0,
            abs_tol=absolute_tolerance,
        )

    return actual == expected


def rows_match(
    actual: list,
    expected: list,
    *,
    absolute_tolerance: float,
) -> bool:
    """Compare two result rows."""
    if len(actual) != len(expected):
        return False

    return all(
        values_match(
            actual_value,
            expected_value,
            absolute_tolerance=absolute_tolerance,
        )
        for actual_value, expected_value in zip(
            actual,
            expected,
            strict=True,
        )
    )


def compare_results(
    result: pd.DataFrame,
    expected: dict,
) -> tuple[bool, str]:
    """Compare returned data with the independently calculated reference."""
    expected_rows = expected["rows"]

    tolerance = float(
        expected.get(
            "absolute_tolerance",
            DEFAULT_ABSOLUTE_TOLERANCE,
        )
    )

    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError(
            "Absolute tolerance must be finite and non-negative."
        )

    expected_columns = expected.get("columns")

    if expected_columns is not None:
        missing = [
            column
            for column in expected_columns
            if column not in result.columns
        ]

        if missing:
            return False, f"Missing result columns: {missing}"

        result = result.loc[:, expected_columns]

    if len(result) != len(expected_rows):
        return (
            False,
            (
                f"Expected {len(expected_rows)} rows, "
                f"received {len(result)}."
            ),
        )

    actual_rows = result.to_numpy(dtype=object).tolist()

    if expected.get("ordered", False):
        for index, (actual_row, expected_row) in enumerate(
            zip(
                actual_rows,
                expected_rows,
                strict=True,
            )
        ):
            if not rows_match(
                actual_row,
                expected_row,
                absolute_tolerance=tolerance,
            ):
                return (
                    False,
                    f"Result mismatch at row {index + 1}.",
                )

        return True, "Ordered result matches the reference."

    remaining = list(actual_rows)

    for expected_row in expected_rows:
        matching_index = next(
            (
                index
                for index, actual_row in enumerate(remaining)
                if rows_match(
                    actual_row,
                    expected_row,
                    absolute_tolerance=tolerance,
                )
            ),
            None,
        )

        if matching_index is None:
            return (
                False,
                f"No matching result row for {expected_row!r}.",
            )

        remaining.pop(matching_index)

    return True, "Result matches the reference."


def build_request(context: list[str]) -> str:
    """Reproduce the clarification context used by the application."""
    return (
        "\n\n".join(context)
        + "\n\nResolve the current request using all customer "
        "answers above. Generate SQL if the missing information "
        "has been supplied."
    )


def evaluate_case(
    case: dict,
    *,
    database: Path,
    dataset_schema: DatasetSchema,
    provider: str,
    model: str,
) -> dict:
    """Evaluate one independent reference case."""
    started = perf_counter()

    question = case["question"]
    expected = case["expected"]

    record = {
        "id": case["id"],
        "question": question,
        "expected": expected,
        "passed": False,
        "reason": None,
        "decision": None,
        "clarification": None,
        "sql": None,
        "result_rows": None,
        "result_columns": None,
        "result_preview": None,
    }

    context = [
        f"Original customer question: {question}"
    ]

    customer_messages = [question]

    try:
        decision = generate_decision(
            build_request(context),
            dataset_schema=dataset_schema,
            customer_messages=customer_messages,
            provider=provider,
            model=model,
        )

        if "follow_up" in case:
            if not isinstance(
                decision,
                ClarificationDecision,
            ):
                record["decision"] = type(decision).__name__
                record["reason"] = (
                    "Expected a clarification before executing SQL."
                )

                return record

            record["clarification"] = decision.question

            follow_up = case["follow_up"]

            context.extend(
                [
                    f"Assistant clarification: {decision.question}",
                    f"Customer answer: {follow_up}",
                ]
            )

            customer_messages.append(follow_up)

            decision = generate_decision(
                build_request(context),
                dataset_schema=dataset_schema,
                customer_messages=customer_messages,
                provider=provider,
                model=model,
            )

        record["decision"] = type(decision).__name__

        if isinstance(decision, QueryDecision):
            record["sql"] = decision.sql

            if expected["kind"] != "query":
                record["reason"] = (
                    "Generated a query instead of the expected "
                    f"{expected['kind']} decision."
                )

                return record

            result = query_dataframe(
                decision.sql,
                database=database,
                table_name=dataset_schema.table_name,
            )

            record["result_rows"] = len(result)
            record["result_columns"] = list(result.columns)

            record["result_preview"] = (
                result.head(MAX_RESULT_PREVIEW_ROWS)
                .to_json(
                    orient="records",
                    date_format="iso",
                )
            )

            passed, reason = compare_results(
                result,
                expected,
            )

            record["passed"] = passed
            record["reason"] = reason

        elif isinstance(decision, UnsupportedDecision):
            record["message"] = decision.message
            record["passed"] = (
                expected["kind"] == "unsupported"
            )
            record["reason"] = (
                "Correctly returned unsupported."
                if record["passed"]
                else "Unexpected unsupported decision."
            )

        elif isinstance(decision, ClarificationDecision):
            record["clarification"] = decision.question
            record["passed"] = (
                expected["kind"] == "clarification"
            )
            record["reason"] = (
                "Correctly requested clarification."
                if record["passed"]
                else "Unexpected clarification decision."
            )

    except (
        OllamaError,
        OpenAIProviderError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        duckdb.Error,
    ) as error:
        record["reason"] = (
            f"{type(error).__name__}: {error}"
        )

    finally:
        record["duration_seconds"] = round(
            perf_counter() - started,
            3,
        )

    return record