"""Verify generic dataset imports and import boundaries."""

import hashlib

import duckdb
import pytest

from customer_segmentation_assistant.storage.database import query_dataframe
from customer_segmentation_assistant.storage.import_data import (
    MAX_COLUMNS,
    MAX_ROWS,
    ImportedColumn,
    import_dataset,
)


@pytest.fixture
def csv_source(tmp_path):
    source = tmp_path / "sales.csv"
    source.write_text(
        "order_id,product,revenue\n"
        "1001,Product A,150\n"
        "1002,Product B,200\n"
        "1003,Product A,75\n",
        encoding="utf-8",
    )
    return source


@pytest.fixture
def duckdb_source(tmp_path):
    source = tmp_path / "source.duckdb"

    with duckdb.connect(str(source)) as connection:
        connection.execute("""
            CREATE TABLE sales (
                order_id BIGINT,
                product VARCHAR,
                revenue DECIMAL(10, 2)
            )
        """)

        connection.execute("""
            INSERT INTO sales VALUES
                (1001, 'Product A', 150.00),
                (1002, 'Product B', 200.00),
                (1003, 'Product A', 75.00)
        """)

        connection.execute("""
            CREATE TABLE private_data AS
            SELECT 'restricted' AS secret
        """)

        connection.execute("""
            CREATE VIEW product_a_sales AS
            SELECT * FROM sales WHERE product = 'Product A'
        """)

    return source


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_import_csv(csv_source, tmp_path):
    target = tmp_path / "customer.duckdb"
    original_checksum = checksum(csv_source)

    report = import_dataset(csv_source, target)

    assert target.is_file()
    assert report.source_format == "csv"
    assert report.table_name == "dataset"
    assert report.row_count == 3
    assert report.column_count == 3

    assert report.columns == (
        ImportedColumn("order_id", "BIGINT"),
        ImportedColumn("product", "VARCHAR"),
        ImportedColumn("revenue", "BIGINT"),
    )

    assert checksum(csv_source) == original_checksum

    result = query_dataframe(
        "SELECT SUM(revenue) AS total FROM dataset",
        database=target,
        table_name="dataset",
    )

    assert result["total"].item() == 425


def test_import_parquet(tmp_path):
    source = tmp_path / "sales.parquet"
    target = tmp_path / "customer.duckdb"

    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE sales AS
            SELECT
                1001::BIGINT AS order_id,
                'Product A'::VARCHAR AS product,
                150.25::DECIMAL(10, 2) AS revenue,
                DATE '2026-01-15' AS order_date
        """)

        connection.table("sales").write_parquet(str(source))

    original_checksum = checksum(source)
    report = import_dataset(source, target)

    assert report.source_format == "parquet"
    assert report.row_count == 1
    assert report.column_count == 4

    assert ImportedColumn(
        "revenue",
        "DECIMAL(10,2)",
    ) in report.columns

    assert ImportedColumn("order_date", "DATE") in report.columns
    assert checksum(source) == original_checksum


def test_import_selected_duckdb_table(duckdb_source, tmp_path):
    target = tmp_path / "customer.duckdb"
    original_checksum = checksum(duckdb_source)

    report = import_dataset(
        duckdb_source,
        target,
        source_table="sales",
    )

    assert report.source_format == "duckdb"
    assert report.row_count == 3
    assert report.column_count == 3
    assert checksum(duckdb_source) == original_checksum

    with duckdb.connect(str(target), read_only=True) as connection:
        tables = connection.execute("SHOW TABLES").fetchall()

    assert tables == [("dataset",)]


def test_import_duckdb_view_as_physical_table(
    duckdb_source,
    tmp_path,
):
    target = tmp_path / "customer.duckdb"

    report = import_dataset(
        duckdb_source,
        target,
        source_table="product_a_sales",
    )

    assert report.row_count == 2

    with duckdb.connect(str(target), read_only=True) as connection:
        result = connection.execute("""
            SELECT table_type
            FROM information_schema.tables
            WHERE table_name = 'dataset'
        """).fetchone()

    assert result == ("BASE TABLE",)


def test_preserves_nonstandard_column_names(tmp_path):
    source = tmp_path / "sales.csv"
    target = tmp_path / "customer.duckdb"

    source.write_text(
        "Order ID,Net Revenue,Product Name\n"
        "1001,150,Product A\n",
        encoding="utf-8",
    )

    report = import_dataset(source, target)

    assert [column.name for column in report.columns] == [
        "Order ID",
        "Net Revenue",
        "Product Name",
    ]

    result = query_dataframe(
        'SELECT "Net Revenue" FROM dataset',
        database=target,
        table_name="dataset",
    )

    assert result["Net Revenue"].item() == 150


def test_accepts_maximum_supported_dimensions(tmp_path):
    source = tmp_path / "large.parquet"
    target = tmp_path / "customer.duckdb"

    expressions = ", ".join(
        f"i + {index} AS column_{index}"
        for index in range(MAX_COLUMNS)
    )

    with duckdb.connect() as connection:
        connection.execute(
            f"""
            CREATE TABLE source_data AS
            SELECT {expressions}
            FROM range({MAX_ROWS}) AS t(i)
            """
        )

        connection.table("source_data").write_parquet(str(source))

    report = import_dataset(source, target)

    assert report.row_count == MAX_ROWS
    assert report.column_count == MAX_COLUMNS


def test_rejects_too_many_rows(tmp_path):
    source = tmp_path / "large.parquet"
    target = tmp_path / "customer.duckdb"

    with duckdb.connect() as connection:
        connection.execute(
            f"""
            CREATE TABLE source_data AS
            SELECT i AS id
            FROM range({MAX_ROWS + 1}) AS t(i)
            """
        )

        connection.table("source_data").write_parquet(str(source))

    with pytest.raises(ValueError, match="maximum"):
        import_dataset(source, target)

    assert not target.exists()


def test_rejects_too_many_columns(tmp_path):
    source = tmp_path / "wide.csv"
    target = tmp_path / "customer.duckdb"

    column_names = ",".join(
        f"column_{index}"
        for index in range(MAX_COLUMNS + 1)
    )

    values = ",".join("1" for _ in range(MAX_COLUMNS + 1))

    source.write_text(
        f"{column_names}\n{values}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="columns"):
        import_dataset(source, target)

    assert not target.exists()


def test_rejects_empty_dataset(tmp_path):
    source = tmp_path / "empty.parquet"
    target = tmp_path / "customer.duckdb"

    with duckdb.connect() as connection:
        connection.execute(
            "CREATE TABLE source_data (id BIGINT)"
        )
        connection.table("source_data").write_parquet(str(source))

    with pytest.raises(ValueError, match="at least one row"):
        import_dataset(source, target)

    assert not target.exists()


def test_rejects_missing_source(tmp_path):
    source = tmp_path / "missing.csv"
    target = tmp_path / "customer.duckdb"

    with pytest.raises(FileNotFoundError):
        import_dataset(source, target)

    assert not target.exists()


def test_rejects_unsupported_format(tmp_path):
    source = tmp_path / "sales.txt"
    target = tmp_path / "customer.duckdb"

    source.write_text("example", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported source format"):
        import_dataset(source, target)

    assert not target.exists()


def test_rejects_existing_target(csv_source, tmp_path):
    target = tmp_path / "customer.duckdb"
    target.write_bytes(b"existing-content")

    original_checksum = checksum(target)

    with pytest.raises(FileExistsError):
        import_dataset(csv_source, target)

    assert checksum(target) == original_checksum


def test_rejects_invalid_target_extension(csv_source, tmp_path):
    target = tmp_path / "customer.db"

    with pytest.raises(ValueError, match="extension"):
        import_dataset(csv_source, target)

    assert not target.exists()


def test_duckdb_import_requires_source_table(
    duckdb_source,
    tmp_path,
):
    target = tmp_path / "customer.duckdb"

    with pytest.raises(ValueError, match="source table"):
        import_dataset(duckdb_source, target)

    assert not target.exists()


def test_rejects_unknown_source_table(duckdb_source, tmp_path):
    target = tmp_path / "customer.duckdb"

    with pytest.raises(duckdb.Error):
        import_dataset(
            duckdb_source,
            target,
            source_table="unknown",
        )

    assert not target.exists()


def test_csv_rejects_source_table_argument(csv_source, tmp_path):
    target = tmp_path / "customer.duckdb"

    with pytest.raises(ValueError, match="only supported"):
        import_dataset(
            csv_source,
            target,
            source_table="sales",
        )

    assert not target.exists()


def test_rejects_external_duckdb_view(tmp_path):
    external = tmp_path / "external.csv"
    external.write_text("value\n42\n", encoding="utf-8")

    source = tmp_path / "source.duckdb"
    target = tmp_path / "customer.duckdb"

    with duckdb.connect(str(source)) as connection:
        connection.from_csv_auto(str(external)).create_view("sales")

    with pytest.raises(duckdb.Error):
        import_dataset(
            source,
            target,
            source_table="sales",
        )

    assert not target.exists()


def test_rejects_source_path_with_glob_characters(tmp_path):
    source = tmp_path / "sales[1].csv"
    target = tmp_path / "customer.duckdb"

    source.write_text("id\n1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="glob characters"):
        import_dataset(source, target)

    assert not target.exists()