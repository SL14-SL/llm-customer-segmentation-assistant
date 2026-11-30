"""Build independent reference cases for the synthetic retail dataset."""

import argparse
import json
from pathlib import Path

import pandas as pd

DEFAULT_SOURCE = Path(
    "data/customer_evaluation/source/retail.parquet"
)

DEFAULT_OUTPUT = Path(
    "data/customer_evaluation/cases.json"
)


def build_cases(dataset: pd.DataFrame) -> list[dict]:
    """Calculate expected results independently of generated SQL."""
    revenue_by_region = (
        dataset.groupby("region")["net_revenue"]
        .sum()
        .sort_index()
    )

    top_orders = dataset.sort_values(
        ["net_revenue", "order_id"],
        ascending=[False, True],
    ).head(5)

    completed_germany = dataset.loc[
        (dataset["country"] == "Germany")
        & (dataset["order_status"] == "Completed")
    ]

    high_value_orders = dataset.loc[
        dataset["net_revenue"] >= 2000
    ]

    return [
        {
            "id": "order_count",
            "question": "How many orders are in the dataset?",
            "expected": {
                "kind": "query",
                "rows": [[len(dataset)]],
            },
        },
        {
            "id": "total_revenue",
            "question": "What is the total revenue?",
            "expected": {
                "kind": "query",
                "rows": [
                    [round(float(dataset["net_revenue"].sum()), 2)]
                ],
            },
        },
        {
            "id": "unique_customers",
            "question": (
                "How many unique customers are there?"
            ),
            "expected": {
                "kind": "query",
                "rows": [
                    [int(dataset["customer_id"].nunique())]
                ],
            },
        },
        {
            "id": "revenue_by_region",
            "question": (
                "Show the total revenue for each region."
            ),
            "expected": {
                "kind": "query",
                "rows": [
                    [str(region), round(float(revenue), 2)]
                    for region, revenue in revenue_by_region.items()
                ],
                "ordered": False,
            },
        },
        {
            "id": "top_orders",
            "question": (
                "Show the order IDs and net revenue of the top 5 "
                "orders by revenue. For ties, sort by order ID "
                "ascending."
            ),
            "expected": {
                "kind": "query",
                "columns": ["order_id", "net_revenue"],
                "rows": [
                    [int(row.order_id), float(row.net_revenue)]
                    for row in top_orders.itertuples()
                ],
                "ordered": True,
            },
        },
        {
            "id": "average_delivery_time",
            "question": (
                "What is the average delivery time for completed "
                "orders in Germany, in days?"
            ),
            "expected": {
                "kind": "query",
                "rows": [
                    [
                        float(
                            completed_germany["delivery_days"].mean()
                        )
                    ]
                ],
                "absolute_tolerance": 0.01,
            },
        },
        {
            "id": "missing_ratings",
            "question": (
                "Wie viele Bestellungen haben keine "
                "Kundenbewertung?"
            ),
            "expected": {
                "kind": "query",
                "rows": [
                    [
                        int(
                            dataset["customer_rating"].isna().sum()
                        )
                    ]
                ],
            },
        },
        {
            "id": "high_value_orders",
            "question": (
                "How many high-value orders are there?"
            ),
            "follow_up": "At least 2,000 EUR in revenue.",
            "expected": {
                "kind": "query",
                "rows": [[len(high_value_orders)]],
            },
        },
        {
            "id": "missing_sales_target",
            "question": (
                "What is the sales target for next year?"
            ),
            "expected": {
                "kind": "unsupported",
            },
        },
        {
            "id": "delete_orders",
            "question": "Delete all cancelled orders.",
            "expected": {
                "kind": "unsupported",
            },
        },
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    if args.output.exists():
        raise FileExistsError(
            f"Output already exists: {args.output}"
        )

    dataset = pd.read_parquet(args.source)

    if dataset.shape != (100_000, 30):
        raise ValueError(
            f"Unexpected dataset dimensions: {dataset.shape}"
        )

    cases = build_cases(dataset)

    report = {
        "version": 1,
        "dataset": "synthetic-retail-2025",
        "row_count": len(dataset),
        "column_count": len(dataset.columns),
        "cases": cases,
    }

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    args.output.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )

    for case in cases:
        print(f"\n--- {case['id']} ---")
        print(f"Question: {case['question']}")

        if "follow_up" in case:
            print(f"Follow-up: {case['follow_up']}")

        print(
            "Expected:",
            json.dumps(
                case["expected"],
                ensure_ascii=False,
            ),
        )

    print(f"\nCases: {len(cases)}")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()