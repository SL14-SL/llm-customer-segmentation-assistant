"""Verify dataset inspection and customer metadata validation."""

import json

import duckdb
import pytest

from customer_segmentation_assistant.storage.import_data import (
    import_dataset,
)
from customer_segmentation_assistant.storage.schema import (
    DatasetColumn,
    inspect_dataset,
)


@pytest.fixture
def database(tmp_path):
    source = tmp_path / "sales.csv"
    target = tmp_path / "customer.duckdb"

    source.write_text(
        "order_id,product,revenue\n"
        "1001,Product A,150\n"
        "1002,Product B,200\n"
        "1003,Product A,75\n",
        encoding="utf-8",
    )

    import_dataset(source, target)

    return target


def write_metadata(tmp_path, payload):
    path = tmp_path / "metadata.json"

    path.write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    return path


def test_inspects_dataset_without_metadata(database):
    schema = inspect_dataset(database)

    assert schema.table_name == "dataset"
    assert schema.title == "Data Assistant"
    assert schema.description == "Structured business dataset."
    assert schema.row_count == 3
    assert schema.column_count == 3

    assert schema.column_names == (
        "order_id",
        "product",
        "revenue",
    )

    assert schema.columns == (
        DatasetColumn("order_id", "BIGINT"),
        DatasetColumn("product", "VARCHAR"),
        DatasetColumn("revenue", "BIGINT"),
    )

    assert schema.business_rules == ()
    assert schema.example_questions == ()


def test_loads_customer_metadata(database, tmp_path):
    metadata = write_metadata(
        tmp_path,
        {
            "title": "Retail Sales Assistant",
            "description": "Retail sales transactions.",
            "columns": {
                "order_id": "Unique order identifier",
                "revenue": "Net revenue in EUR",
            },
            "business_rules": [
                "Revenue excludes VAT.",
                "Cancelled orders are excluded.",
            ],
            "example_questions": [
                "What is the total revenue?",
                "Which product has the highest revenue?",
            ],
        },
    )

    schema = inspect_dataset(database, metadata)

    assert schema.title == "Retail Sales Assistant"
    assert schema.description == "Retail sales transactions."

    assert schema.columns == (
        DatasetColumn(
            "order_id",
            "BIGINT",
            "Unique order identifier",
        ),
        DatasetColumn("product", "VARCHAR"),
        DatasetColumn(
            "revenue",
            "BIGINT",
            "Net revenue in EUR",
        ),
    )

    assert schema.business_rules == (
        "Revenue excludes VAT.",
        "Cancelled orders are excluded.",
    )

    assert schema.example_questions == (
        "What is the total revenue?",
        "Which product has the highest revenue?",
    )


def test_accepts_partial_metadata(database, tmp_path):
    metadata = write_metadata(
        tmp_path,
        {
            "title": "Sales Assistant",
        },
    )

    schema = inspect_dataset(database, metadata)

    assert schema.title == "Sales Assistant"
    assert schema.column_count == 3
    assert schema.business_rules == ()


def test_preserves_nonstandard_column_names(tmp_path):
    source = tmp_path / "sales.csv"
    database = tmp_path / "customer.duckdb"

    source.write_text(
        "Order ID,Net Revenue\n"
        "1001,150\n",
        encoding="utf-8",
    )

    import_dataset(source, database)

    metadata = write_metadata(
        tmp_path,
        {
            "columns": {
                "Net Revenue": "Revenue excluding VAT",
            },
        },
    )

    schema = inspect_dataset(database, metadata)

    assert schema.column_names == (
        "Order ID",
        "Net Revenue",
    )

    assert schema.columns[1] == DatasetColumn(
        "Net Revenue",
        "BIGINT",
        "Revenue excluding VAT",
    )


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "JSON object"),
        ({"unknown": True}, "Unknown metadata fields"),
        ({"title": ""}, "title"),
        ({"title": 123}, "title"),
        ({"description": " "}, "description"),
        ({"columns": []}, "columns"),
        (
            {"columns": {"unknown": "Unknown column"}},
            "Unknown metadata columns",
        ),
        (
            {"columns": {"Revenue": "Incorrect column case"}},
            "Unknown metadata columns",
        ),
        (
            {"columns": {"revenue": ""}},
            "Description of revenue",
        ),
        (
            {"columns": {"revenue": 123}},
            "Description of revenue",
        ),
        (
            {"business_rules": "Revenue excludes VAT."},
            "business_rules",
        ),
        (
            {"business_rules": [""]},
            "business_rules",
        ),
        (
            {"example_questions": [123]},
            "example_questions",
        ),
    ],
)
def test_rejects_invalid_metadata(
    database,
    tmp_path,
    payload,
    message,
):
    metadata = write_metadata(tmp_path, payload)

    with pytest.raises(ValueError, match=message):
        inspect_dataset(database, metadata)


def test_rejects_invalid_json(database, tmp_path):
    metadata = tmp_path / "metadata.json"
    metadata.write_text("{invalid", encoding="utf-8")

    with pytest.raises(ValueError, match="valid JSON"):
        inspect_dataset(database, metadata)


def test_rejects_missing_metadata_file(database, tmp_path):
    metadata = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError, match="Metadata"):
        inspect_dataset(database, metadata)


def test_rejects_missing_database(tmp_path):
    database = tmp_path / "missing.duckdb"

    with pytest.raises(FileNotFoundError, match="Database"):
        inspect_dataset(database)

    assert not database.exists()


def test_rejects_database_without_dataset_table(tmp_path):
    database = tmp_path / "customer.duckdb"

    with duckdb.connect(str(database)) as connection:
        connection.execute(
            "CREATE TABLE other (id BIGINT)"
        )

    with pytest.raises(ValueError, match="physical dataset table"):
        inspect_dataset(database)


def test_rejects_view_instead_of_physical_table(tmp_path):
    database = tmp_path / "customer.duckdb"

    with duckdb.connect(str(database)) as connection:
        connection.execute(
            "CREATE VIEW dataset AS SELECT 1 AS id"
        )

    with pytest.raises(ValueError, match="physical dataset table"):
        inspect_dataset(database)


def test_rejects_empty_dataset(tmp_path):
    database = tmp_path / "customer.duckdb"

    with duckdb.connect(str(database)) as connection:
        connection.execute(
            "CREATE TABLE dataset (id BIGINT)"
        )

    with pytest.raises(ValueError, match="at least one row"):
        inspect_dataset(database)


def test_inspection_does_not_modify_database(database):
    original_content = database.read_bytes()

    inspect_dataset(database)

    assert database.read_bytes() == original_content