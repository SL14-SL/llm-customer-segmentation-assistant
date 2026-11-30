"""Configure the Text-to-SQL interface for demo and customer use."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UIConfig:
    """Runtime configuration of the Text-to-SQL interface."""

    mode: str
    database: Path
    metadata_path: Path | None = None

    @property
    def is_customer(self) -> bool:
        return self.mode == "customer"


def load_ui_config(default_database: Path) -> UIConfig:
    """Load and validate the selected application mode."""
    mode = os.getenv(
        "SQL_ASSISTANT_MODE",
        "demo",
    ).strip().lower()

    if mode not in {"demo", "customer"}:
        raise ValueError(
            "SQL_ASSISTANT_MODE must be 'demo' or 'customer'."
        )

    database = os.getenv("CUSTOMER_DATABASE", "").strip()
    metadata = os.getenv("DATASET_METADATA", "").strip()

    if mode == "customer" and not database:
        raise ValueError(
            "CUSTOMER_DATABASE is required in customer mode."
        )

    if mode == "demo" and metadata:
        raise ValueError(
            "DATASET_METADATA requires customer mode."
        )

    return UIConfig(
        mode=mode,
        database=Path(database) if database else default_database,
        metadata_path=Path(metadata) if metadata else None,
    )