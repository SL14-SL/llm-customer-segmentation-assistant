"""Generate a reproducible customer dataset for capacity evaluation."""

import argparse
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

SEED = 42
ROW_COUNT = 100_000
COLUMN_COUNT = 30

DEFAULT_OUTPUT = Path("data/customer_evaluation/source")


def build_dataset() -> pd.DataFrame:
    """Build a synthetic retail dataset with exactly 30 columns."""
    rng = np.random.default_rng(SEED)

    quantity = rng.integers(1, 11, ROW_COUNT)
    unit_price = rng.uniform(10, 500, ROW_COUNT).round(2)
    unit_cost = (unit_price * rng.uniform(0.4, 0.7, ROW_COUNT)).round(2)
    discount = rng.choice(
        [0.0, 0.05, 0.1, 0.15, 0.2],
        ROW_COUNT,
    )

    gross_revenue = (quantity * unit_price).round(2)
    net_revenue = (gross_revenue * (1 - discount)).round(2)
    total_cost = (quantity * unit_cost).round(2)
    profit = (net_revenue - total_cost).round(2)

    products = {
        "Laptop": "Electronics",
        "Monitor": "Electronics",
        "Keyboard": "Electronics",
        "Mouse": "Electronics",
        "Desk": "Furniture",
        "Chair": "Furniture",
        "Shelf": "Furniture",
        "Notebook": "Office Supplies",
        "Pen": "Office Supplies",
        "Folder": "Office Supplies",
    }

    product = rng.choice(list(products), ROW_COUNT)

    order_date = (
        pd.Timestamp("2025-01-01")
        + pd.to_timedelta(
            rng.integers(0, 365, ROW_COUNT),
            unit="D",
        )
    )

    delivery_days = rng.integers(1, 15, ROW_COUNT)

    ratings = pd.Series(
        rng.integers(1, 6, ROW_COUNT),
        dtype="Int64",
    )
    ratings.loc[rng.random(ROW_COUNT) < 0.05] = pd.NA

    dataset = pd.DataFrame(
        {
            "order_id": np.arange(1, ROW_COUNT + 1),
            "order_date": order_date.date,
            "customer_id": rng.integers(1, 20_001, ROW_COUNT),
            "product": product,
            "category": [products[name] for name in product],
            "region": rng.choice(
                ["North", "South", "East", "West"],
                ROW_COUNT,
            ),
            "country": rng.choice(
                ["Germany", "France", "Spain"],
                ROW_COUNT,
            ),
            "sales_channel": rng.choice(
                ["Online", "Store", "Marketplace"],
                ROW_COUNT,
            ),
            "customer_segment": rng.choice(
                ["Consumer", "Business", "Enterprise"],
                ROW_COUNT,
            ),
            "quantity": quantity,
            "unit_price": unit_price,
            "unit_cost": unit_cost,
            "discount": discount,
            "gross_revenue": gross_revenue,
            "net_revenue": net_revenue,
            "total_cost": total_cost,
            "profit": profit,
            "payment_method": rng.choice(
                ["Card", "Invoice", "PayPal"],
                ROW_COUNT,
            ),
            "shipping_method": rng.choice(
                ["Standard", "Express", "Pickup"],
                ROW_COUNT,
            ),
            "shipping_cost": rng.choice(
                [0.0, 4.99, 9.99, 19.99],
                ROW_COUNT,
            ),
            "delivery_days": delivery_days,
            "delivery_date": (
                order_date
                + pd.to_timedelta(delivery_days, unit="D")
            ).date,
            "returned": rng.random(ROW_COUNT) < 0.08,
            "is_repeat_customer": rng.random(ROW_COUNT) < 0.6,
            "customer_rating": ratings,
            "promotion": rng.random(ROW_COUNT) < 0.25,
            "warehouse": rng.choice(
                ["WH-01", "WH-02", "WH-03"],
                ROW_COUNT,
            ),
            "sales_rep": rng.choice(
                ["REP-01", "REP-02", "REP-03", "REP-04"],
                ROW_COUNT,
            ),
            "currency": "EUR",
            "order_status": rng.choice(
                ["Completed", "Pending", "Cancelled"],
                ROW_COUNT,
                p=[0.9, 0.07, 0.03],
            ),
        }
    )

    if dataset.shape != (ROW_COUNT, COLUMN_COUNT):
        raise ValueError(
            f"Unexpected dataset dimensions: {dataset.shape}"
        )

    return dataset


def build_metadata() -> dict:
    """Define the business meaning of the generated dataset."""
    return {
        "title": "Retail Analytics Assistant",
        "description": (
            "Synthetic retail orders from 2025, including sales, "
            "costs, discounts, delivery and customer information."
        ),
        "columns": {
            "order_id": "Unique order identifier.",
            "order_date": "Date when the order was placed.",
            "customer_id": "Customer identifier; customers may repeat.",
            "product": "Product name.",
            "category": "Product category.",
            "region": "Sales region: North, South, East or West.",
            "country": "Country of the order.",
            "sales_channel": "Online, Store or Marketplace.",
            "customer_segment": "Consumer, Business or Enterprise.",
            "quantity": "Number of units ordered.",
            "unit_price": "Gross selling price per unit in EUR.",
            "unit_cost": "Product cost per unit in EUR.",
            "discount": "Discount rate between 0 and 1.",
            "gross_revenue": "Order revenue before discounts.",
            "net_revenue": "Order revenue after discounts, excluding VAT.",
            "total_cost": "Total product cost for the order.",
            "profit": "Net revenue minus total product cost.",
            "payment_method": "Payment method used for the order.",
            "shipping_method": "Standard, Express or Pickup.",
            "shipping_cost": "Shipping charge in EUR.",
            "delivery_days": "Number of days until delivery.",
            "delivery_date": "Recorded delivery date.",
            "returned": "Whether the order was returned.",
            "is_repeat_customer": "Whether the customer is a repeat customer.",
            "customer_rating": "Rating from 1 to 5; may be missing.",
            "promotion": "Whether a promotion applied.",
            "warehouse": "Warehouse identifier.",
            "sales_rep": "Sales representative identifier.",
            "currency": "Currency of all monetary amounts.",
            "order_status": "Completed, Pending or Cancelled.",
        },
        "business_rules": [
            "Each row represents exactly one order.",
            "Order IDs are unique.",
            "Revenue means net_revenue unless explicitly stated otherwise.",
            "All monetary amounts are in EUR.",
            "Revenue and profit columns already contain order totals.",
            "Do not multiply revenue or profit by quantity again.",
            "Profit excludes shipping costs and overhead.",
            "Include all order statuses unless a filter is requested.",
            "Returned orders remain in the dataset.",
            "Missing customer ratings are represented by NULL.",
            "There is no predefined threshold for high-value orders.",
            "No revenue targets or sales forecasts are available.",
        ],
        "example_questions": [
            "What is the total revenue?",
            "How many unique customers are in the dataset?",
            "Which category generated the highest profit?",
            "Show the top 10 orders by revenue.",
        ],
    }


def write_dataset(
    dataset: pd.DataFrame,
    output: Path,
) -> None:
    """Export identical source data in all supported formats."""
    output.mkdir(parents=True, exist_ok=True)

    paths = {
        "csv": output / "retail.csv",
        "parquet": output / "retail.parquet",
        "duckdb": output / "retail.duckdb",
        "metadata": output / "metadata.json",
    }

    for path in paths.values():
        if path.exists():
            raise FileExistsError(
                f"Output already exists: {path}"
            )

    dataset.to_csv(paths["csv"], index=False)
    dataset.to_parquet(paths["parquet"], index=False)

    with duckdb.connect(str(paths["duckdb"])) as connection:
        connection.register("source_data", dataset)

        connection.execute(
            "CREATE TABLE retail_orders AS "
            "SELECT * FROM source_data"
        )

    paths["metadata"].write_text(
        json.dumps(
            build_metadata(),
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    for name, path in paths.items():
        size_mb = path.stat().st_size / (1024 * 1024)

        print(f"{name}: {path} ({size_mb:.2f} MiB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    dataset = build_dataset()

    print(f"Seed: {SEED}")
    print(f"Rows: {len(dataset):,}")
    print(f"Columns: {len(dataset.columns)}")
    print(
        "Missing customer ratings: "
        f"{dataset['customer_rating'].isna().sum():,}"
    )
    print(
        "Dataset memory: "
        f"{dataset.memory_usage(deep=True).sum() / 1024**2:.2f} MiB"
    )

    write_dataset(dataset, args.output)


if __name__ == "__main__":
    main()