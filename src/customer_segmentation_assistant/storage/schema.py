"""Inspect imported datasets and load customer-specific metadata."""

import json
from dataclasses import dataclass
from pathlib import Path

import duckdb

from customer_segmentation_assistant.storage.database import READ_ONLY_CONFIG
from customer_segmentation_assistant.storage.import_data import (
    DATASET_TABLE,
    validate_dimensions,
)


@dataclass(frozen=True)
class DatasetColumn:
    """Technical and optional business metadata for one column."""

    name: str
    data_type: str
    description: str = ""


@dataclass(frozen=True)
class DatasetSchema:
    """Validated schema and business context for a customer dataset."""

    table_name: str
    title: str
    description: str
    row_count: int
    columns: tuple[DatasetColumn, ...]
    business_rules: tuple[str, ...] = ()
    example_questions: tuple[str, ...] = ()

    @property
    def column_count(self) -> int:
        return len(self.columns)

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)


ALLOWED_METADATA_FIELDS = frozenset(
    {
        "title",
        "description",
        "columns",
        "business_rules",
        "example_questions",
    }
)


def parse_text(value: object, field: str) -> str:
    """Validate a non-empty text field."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")

    return value.strip()


def parse_text_list(
    value: object,
    field: str,
) -> tuple[str, ...]:
    """Validate a list of non-empty strings."""
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list.") # noqa: TRY004

    return tuple(
        parse_text(item, field)
        for item in value
    )


def load_metadata(path: Path | None) -> dict:
    """Load optional business metadata from a JSON file."""
    if path is None:
        return {}

    if not path.is_file():
        raise FileNotFoundError(f"Metadata file not found: {path}")

    try:
        metadata = json.loads(
            path.read_text(encoding="utf-8")
        )
    except json.JSONDecodeError as error:
        raise ValueError("Metadata must contain valid JSON.") from error

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a JSON object.") # noqa: TRY004

    unknown_fields = set(metadata) - ALLOWED_METADATA_FIELDS

    if unknown_fields:
        raise ValueError(
            f"Unknown metadata fields: {sorted(unknown_fields)}"
        )

    return metadata


def parse_column_descriptions(
    value: object,
    column_names: tuple[str, ...],
) -> dict[str, str]:
    """Validate descriptions against the actual database schema."""
    if not isinstance(value, dict):
        raise ValueError("columns must be a JSON object.") # noqa: TRY004

    unknown_columns = set(value) - set(column_names)

    if unknown_columns:
        raise ValueError(
            f"Unknown metadata columns: {sorted(unknown_columns)}"
        )

    return {
        name: parse_text(
            description,
            f"Description of {name}",
        )
        for name, description in value.items()
    }


def inspect_dataset(
    database: Path,
    metadata_path: Path | None = None,
) -> DatasetSchema:
    """Inspect a materialized dataset and validate its business metadata."""
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")

    metadata = load_metadata(metadata_path)

    with duckdb.connect(
        str(database),
        read_only=True,
        config=READ_ONLY_CONFIG,
    ) as connection:
        table = connection.execute(
            """
            SELECT table_type
            FROM information_schema.tables
            WHERE table_schema = 'main'
              AND table_name = ?
            """,
            [DATASET_TABLE],
        ).fetchone()

        if table is None or table[0] != "BASE TABLE":
            raise ValueError(
                "The database must contain a physical dataset table."
            )

        schema_rows = connection.execute(
            f"DESCRIBE {DATASET_TABLE}"
        ).fetchall()

        row_count = connection.execute(
            f"SELECT COUNT(*) FROM {DATASET_TABLE}"
        ).fetchone()[0]

    validate_dimensions(row_count, len(schema_rows))

    column_names = tuple(row[0] for row in schema_rows)

    descriptions = parse_column_descriptions(
        metadata.get("columns", {}),
        column_names,
    )

    columns = tuple(
        DatasetColumn(
            name=row[0],
            data_type=row[1],
            description=descriptions.get(row[0], ""),
        )
        for row in schema_rows
    )

    return DatasetSchema(
        table_name=DATASET_TABLE,
        title=parse_text(
            metadata.get("title", "Data Assistant"),
            "title",
        ),
        description=parse_text(
            metadata.get(
                "description",
                "Structured business dataset.",
            ),
            "description",
        ),
        row_count=row_count,
        columns=columns,
        business_rules=parse_text_list(
            metadata.get("business_rules", []),
            "business_rules",
        ),
        example_questions=parse_text_list(
            metadata.get("example_questions", []),
            "example_questions",
        ),
    )