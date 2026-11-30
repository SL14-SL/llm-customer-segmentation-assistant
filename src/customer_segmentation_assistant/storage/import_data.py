"""Import customer datasets into an isolated DuckDB database."""

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from customer_segmentation_assistant.storage.database import READ_ONLY_CONFIG

DATASET_TABLE = "dataset"
MAX_ROWS = 100_000
MAX_COLUMNS = 30

SUPPORTED_SUFFIXES = frozenset({".csv", ".parquet", ".duckdb"})

IMPORT_CONFIG = {
    "autoinstall_known_extensions": "false",
    "autoload_known_extensions": "false",
    "allow_community_extensions": "false",
}


@dataclass(frozen=True)
class ImportedColumn:
    """Technical metadata of one imported column."""

    name: str
    data_type: str


@dataclass(frozen=True)
class ImportReport:
    """Summary of a successfully imported dataset."""

    source_format: str
    table_name: str
    row_count: int
    column_count: int
    columns: tuple[ImportedColumn, ...]


def quote_identifier(value: str) -> str:
    """Safely quote a DuckDB identifier."""
    if not value.strip() or "\x00" in value:
        raise ValueError("Invalid SQL identifier.")

    escaped = value.replace('"', '""')
    return f'"{escaped}"'


def validate_dimensions(
    row_count: int,
    column_count: int,
) -> None:
    """Enforce the supported dataset dimensions."""
    if row_count == 0:
        raise ValueError("The dataset must contain at least one row.")

    if row_count > MAX_ROWS:
        raise ValueError(
            f"The dataset exceeds the maximum of {MAX_ROWS:,} rows."
        )

    if not 1 <= column_count <= MAX_COLUMNS:
        raise ValueError(
            f"The dataset must contain between 1 and {MAX_COLUMNS} columns."
        )


def import_duckdb_table(
    source: Path,
    target: duckdb.DuckDBPyConnection,
    source_table: str,
) -> None:
    """Copy one selected source table or view into the target database."""
    identifier = quote_identifier(source_table)

    with duckdb.connect(
        str(source),
        read_only=True,
        config=READ_ONLY_CONFIG,
    ) as connection:
        relation = connection.sql(
            f'SELECT * FROM "main".{identifier} LIMIT {MAX_ROWS + 1}'
        )

        if len(relation.columns) > MAX_COLUMNS:
            raise ValueError(
                f"The dataset exceeds the maximum of {MAX_COLUMNS} columns."
            )

        imported_rows = relation.to_arrow_table()

    validate_dimensions(
        imported_rows.num_rows,
        imported_rows.num_columns,
    )

    target.register("imported_rows", imported_rows)

    try:
        target.execute(
            f"CREATE TABLE {DATASET_TABLE} AS SELECT * FROM imported_rows"
        )
    finally:
        target.unregister("imported_rows")


def import_file(
    source: Path,
    target: duckdb.DuckDBPyConnection,
    *,
    source_table: str | None = None,
) -> None:
    """Import one supported source into the internal dataset table."""
    suffix = source.suffix.lower()

    if suffix == ".csv":
        target.execute(
            f"""
            CREATE TABLE {DATASET_TABLE} AS
            SELECT *
            FROM read_csv(?, header = true, sample_size = -1)
            LIMIT {MAX_ROWS + 1}
            """,
            [str(source)],
        )

    elif suffix == ".parquet":
        target.execute(
            f"""
            CREATE TABLE {DATASET_TABLE} AS
            SELECT *
            FROM read_parquet(?)
            LIMIT {MAX_ROWS + 1}
            """,
            [str(source)],
        )

    elif suffix == ".duckdb":
        if source_table is None:
            raise ValueError("A DuckDB source table or view is required.")

        import_duckdb_table(
            source,
            target,
            source_table,
        )

    else:
        raise ValueError(f"Unsupported source format: {suffix}")


def build_import_report(
    connection: duckdb.DuckDBPyConnection,
    source_format: str,
) -> ImportReport:
    """Inspect the materialized dataset and validate its dimensions."""
    schema_rows = connection.execute(
        f"DESCRIBE {DATASET_TABLE}"
    ).fetchall()

    columns = tuple(
        ImportedColumn(
            name=row[0],
            data_type=row[1],
        )
        for row in schema_rows
    )

    row_count = connection.execute(
        f"SELECT COUNT(*) FROM {DATASET_TABLE}"
    ).fetchone()[0]

    validate_dimensions(row_count, len(columns))

    return ImportReport(
        source_format=source_format,
        table_name=DATASET_TABLE,
        row_count=row_count,
        column_count=len(columns),
        columns=columns,
    )


def import_dataset(
    source: Path,
    database: Path,
    *,
    source_table: str | None = None,
) -> ImportReport:
    """Create a validated database without modifying the source."""
    source = source.resolve()
    database = database.resolve()

    if not source.is_file():
        raise FileNotFoundError(f"Source file not found: {source}")

    suffix = source.suffix.lower()

    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported source format: {suffix}")

    if any(character in str(source) for character in "*?[]"):
        raise ValueError("Source paths must not contain glob characters.")

    if database.suffix.lower() != ".duckdb":
        raise ValueError("Target database must have a .duckdb extension.")

    if database.exists():
        raise FileExistsError(f"Database already exists: {database}")

    if suffix == ".duckdb":
        if source_table is None or not source_table.strip():
            raise ValueError("A DuckDB source table or view is required.")

    elif source_table is not None:
        raise ValueError(
            "A source table is only supported for DuckDB imports."
        )

    database.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=database.parent) as temporary:
        temporary_database = Path(temporary) / "import.duckdb"

        with duckdb.connect(
            str(temporary_database),
            config=IMPORT_CONFIG,
        ) as connection:
            import_file(
                source,
                connection,
                source_table=source_table,
            )

            report = build_import_report(
                connection,
                source_format=suffix.removeprefix("."),
            )

        # Publish only a successfully imported and validated database.
        # A hard link also prevents overwriting an existing destination.
        database.hardlink_to(temporary_database)

    return report


def main() -> None:
    """Import a customer dataset from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="CSV, Parquet or DuckDB source file.",
    )

    parser.add_argument(
        "--database",
        type=Path,
        required=True,
        help="Destination DuckDB database.",
    )

    parser.add_argument(
        "--source-table",
        help="Table or view name for DuckDB imports.",
    )

    args = parser.parse_args()

    report = import_dataset(
        args.source,
        args.database,
        source_table=args.source_table,
    )

    print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    main()