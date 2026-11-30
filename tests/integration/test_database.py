"""Verify the query contract against an isolated test database."""

import duckdb
import pytest

from customer_segmentation_assistant.storage.database import query_dataframe


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "customers.duckdb"

    with duckdb.connect(str(path)) as connection:
        connection.execute("""
            CREATE TABLE customers (
                customerID VARCHAR,
                churn_probability DOUBLE
            )
        """)
        connection.execute("""
            INSERT INTO customers VALUES
                ('customer-a', 0.2),
                ('customer-b', 0.8)
        """)

    return path


def test_parameterized_segment_query(database):
    result = query_dataframe(
        """
        SELECT customerID
        FROM customers
        WHERE churn_probability >= ?
        ORDER BY customerID
        """,
        [0.5],
        database=database,
    )

    assert result["customerID"].tolist() == ["customer-b"]


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM customers",
        "DROP TABLE customers",
        "CREATE TABLE other (id INTEGER)",
        "UPDATE customers SET churn_probability = 0",
    ],
)
def test_rejects_write_statements(database, sql):
    with pytest.raises(ValueError, match="Only SELECT"):
        query_dataframe(sql, database=database)

    result = query_dataframe(
        "SELECT COUNT(*) AS total FROM customers",
        database=database,
    )
    assert result["total"].item() == 2


def test_rejects_multiple_statements(database):
    with pytest.raises(ValueError, match="Exactly one"):
        query_dataframe(
            "SELECT * FROM customers; SELECT 1",
            database=database,
        )


def test_rejects_empty_query(database):
    with pytest.raises(ValueError, match="Exactly one"):
        query_dataframe("", database=database)


def test_missing_database_does_not_create_file(tmp_path):
    path = tmp_path / "missing.duckdb"

    with pytest.raises(FileNotFoundError):
        query_dataframe("SELECT 1", database=path)

    assert not path.exists()


@pytest.fixture
def generic_database(tmp_path):
    path = tmp_path / "sales.duckdb"

    with duckdb.connect(str(path)) as connection:
        connection.execute("""
            CREATE TABLE dataset (
                product VARCHAR,
                revenue DOUBLE
            )
        """)
        connection.execute("""
            INSERT INTO dataset VALUES
                ('Product A', 100.0),
                ('Product B', 200.0),
                ('Product A', 50.0)
        """)
        connection.execute("""
            CREATE TABLE private_data (
                secret VARCHAR
            )
        """)
        connection.execute("""
            INSERT INTO private_data VALUES ('restricted')
        """)

    return path


def test_query_configured_table(generic_database):
    result = query_dataframe(
        """
        SELECT product, SUM(revenue) AS total
        FROM dataset
        GROUP BY product
        ORDER BY total DESC
        """,
        database=generic_database,
        table_name="dataset",
    )

    assert result["product"].tolist() == [
        "Product B",
        "Product A",
    ]
    assert result["total"].tolist() == [200.0, 150.0]


def test_rejects_access_to_other_physical_table(generic_database):
    with pytest.raises(ValueError):
        query_dataframe(
            "SELECT * FROM private_data",
            database=generic_database,
            table_name="dataset",
        )


def test_default_policy_rejects_generic_table(generic_database):
    with pytest.raises(ValueError):
        query_dataframe(
            "SELECT * FROM dataset",
            database=generic_database,
        )


def test_restricted_connection_blocks_external_view(tmp_path):
    source = tmp_path / "external.csv"
    source.write_text("value\n42\n", encoding="utf-8")

    database = tmp_path / "external.duckdb"

    with duckdb.connect(str(database)) as connection:
        connection.from_csv_auto(str(source)).create_view("dataset")

    with pytest.raises(duckdb.Error):
        query_dataframe(
            "SELECT * FROM dataset",
            database=database,
            table_name="dataset",
        )