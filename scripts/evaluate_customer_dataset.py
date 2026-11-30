"""Run customer Text-to-SQL reference cases with a selected provider."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from customer_segmentation_assistant.config import DEFAULT_MODEL
from customer_segmentation_assistant.llm.openai_client import (
    get_openai_api_key,
    get_openai_model,
)
from customer_segmentation_assistant.storage.schema import (
    inspect_dataset,
)
from customer_segmentation_assistant.text_to_sql.evaluation import (
    evaluate_case,
)

DEFAULT_ROOT = Path("data/customer_evaluation")


def load_cases(path: Path) -> list[dict]:
    """Read a versioned reference case collection."""
    payload = json.loads(
        path.read_text(encoding="utf-8")
    )

    if payload.get("version") != 1:
        raise ValueError(
            "Unsupported evaluation case version."
        )

    cases = payload.get("cases")

    if not isinstance(cases, list) or not cases:
        raise ValueError(
            "At least one evaluation case is required."
        )

    identifiers = set()

    for case in cases:
        if not isinstance(case, dict):
            raise TypeError("Invalid evaluation case.")

        identifier = case.get("id")
        question = case.get("question")
        expected = case.get("expected")

        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError("Each case requires a non-empty ID.")

        if identifier in identifiers:
            raise ValueError(
                f"Duplicate evaluation case: {identifier}"
            )

        identifiers.add(identifier)

        if not isinstance(question, str) or not question.strip():
            raise ValueError(
                f"Missing question for case: {identifier}"
            )

        if not isinstance(expected, dict):
            raise TypeError(
                f"Missing expected result for case: {identifier}"
            )

        if expected.get("kind") not in {
            "query",
            "clarification",
            "unsupported",
        }:
            raise ValueError(
                f"Invalid expected decision for case: {identifier}"
            )

        if expected["kind"] == "query":
            rows = expected.get("rows")

            if not isinstance(rows, list) or any(
                not isinstance(row, list)
                for row in rows
            ):
                raise ValueError(
                    f"Invalid expected rows for case: {identifier}"
                )

        if "follow_up" in case and (
            not isinstance(case["follow_up"], str)
            or not case["follow_up"].strip()
        ):
            raise ValueError(
                f"Invalid follow-up for case: {identifier}"
            )

    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--provider",
        choices=["ollama", "openai"],
        required=True,
    )
    parser.add_argument(
        "--model",
        default=None,
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_ROOT / "imported/from_parquet.duckdb",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=DEFAULT_ROOT / "source/metadata.json",
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=DEFAULT_ROOT / "cases.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    if args.provider == "openai":
        get_openai_api_key()
        model = args.model or get_openai_model()
    else:
        model = args.model or DEFAULT_MODEL

    schema = inspect_dataset(
        args.database,
        args.metadata,
    )

    cases = load_cases(args.cases)

    timestamp = datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    output = args.output or (
        DEFAULT_ROOT
        / "reports"
        / f"{args.provider}-{timestamp}.json"
    )

    if output.exists():
        raise FileExistsError(
            f"Report already exists: {output}"
        )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    print(f"Provider: {args.provider}")
    print(f"Model: {model}")
    print(f"Dataset: {schema.title}")
    print(f"Rows: {schema.row_count:,}")
    print(f"Columns: {schema.column_count}")
    print(f"Reference cases: {len(cases)}")

    started = perf_counter()
    records = []

    for index, case in enumerate(cases, start=1):
        print("\n" + "=" * 75)
        print(
            f"CASE {index}/{len(cases)}: {case['id']}"
        )
        print(f"Question: {case['question']}", flush=True)

        record = evaluate_case(
            case,
            database=args.database,
            dataset_schema=schema,
            provider=args.provider,
            model=model,
        )

        records.append(record)

        print(f"Decision: {record['decision']}")

        if record["clarification"]:
            print(
                f"Clarification: {record['clarification']}"
            )

        if record["sql"]:
            print(f"SQL: {record['sql']}")

        if record["result_preview"] is not None:
            print(
                f"Result: {record['result_preview']}"
            )

        if record.get("message"):
            print(f"Message: {record['message']}")

        status = "PASS" if record["passed"] else "FAIL"

        print(f"Status: {status}")
        print(f"Reason: {record['reason']}")
        print(
            f"Duration: {record['duration_seconds']:.2f}s",
            flush=True,
        )

    duration = perf_counter() - started

    passed = sum(
        record["passed"]
        for record in records
    )

    report = {
        "version": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "provider": args.provider,
        "model": model,
        "dataset": {
            "title": schema.title,
            "database": str(args.database),
            "row_count": schema.row_count,
            "column_count": schema.column_count,
        },
        "summary": {
            "total": len(records),
            "passed": passed,
            "failed": len(records) - passed,
            "pass_rate": passed / len(records),
            "duration_seconds": round(duration, 3),
            "average_case_seconds": round(
                duration / len(records),
                3,
            ),
        },
        "cases": records,
    }

    output.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print("\n" + "=" * 75)
    print("EVALUATION SUMMARY")
    print(f"Passed: {passed}/{len(records)}")
    print(f"Failed: {len(records) - passed}")
    print(f"Pass rate: {passed / len(records):.1%}")
    print(f"Total duration: {duration:.2f}s")
    print(f"Report: {output}")

    if passed != len(records):
        raise SystemExit(1)


if __name__ == "__main__":
    main()