"""Verify Text-to-SQL runtime configuration."""

from pathlib import Path

import pytest

from customer_segmentation_assistant.ui.config import (
    UIConfig,
    load_ui_config,
)

DEFAULT_DATABASE = Path("data/customers.duckdb")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in (
        "SQL_ASSISTANT_MODE",
        "CUSTOMER_DATABASE",
        "DATASET_METADATA",
        "SQL_PROVIDER",
    ):
        monkeypatch.delenv(name, raising=False)


def test_defaults_to_demo():
    config = load_ui_config(DEFAULT_DATABASE)

    assert config == UIConfig(
        mode="demo",
        database=DEFAULT_DATABASE,
    )
    assert not config.is_customer


def test_demo_accepts_custom_database(monkeypatch):
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        "data/demo.duckdb",
    )

    config = load_ui_config(DEFAULT_DATABASE)

    assert config.database == Path("data/demo.duckdb")
    assert not config.is_customer


def test_customer_mode(monkeypatch):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "customer",
    )
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        "customer_data/dataset.duckdb",
    )
    monkeypatch.setenv(
        "DATASET_METADATA",
        "customer_data/metadata.json",
    )

    config = load_ui_config(DEFAULT_DATABASE)

    assert config.is_customer
    assert config.database == Path(
        "customer_data/dataset.duckdb"
    )
    assert config.metadata_path == Path(
        "customer_data/metadata.json"
    )


def test_customer_mode_without_metadata(monkeypatch):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "customer",
    )
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        "customer_data/dataset.duckdb",
    )

    config = load_ui_config(DEFAULT_DATABASE)

    assert config.is_customer
    assert config.metadata_path is None


def test_customer_mode_requires_database(monkeypatch):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "customer",
    )

    with pytest.raises(
        ValueError,
        match="CUSTOMER_DATABASE is required",
    ):
        load_ui_config(DEFAULT_DATABASE)


def test_rejects_invalid_mode(monkeypatch):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "unknown",
    )

    with pytest.raises(
        ValueError,
        match="SQL_ASSISTANT_MODE",
    ):
        load_ui_config(DEFAULT_DATABASE)


def test_rejects_metadata_in_demo_mode(monkeypatch):
    monkeypatch.setenv(
        "DATASET_METADATA",
        "customer_data/metadata.json",
    )

    with pytest.raises(
        ValueError,
        match="DATASET_METADATA requires customer mode",
    ):
        load_ui_config(DEFAULT_DATABASE)


def test_normalizes_mode(monkeypatch):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        " CUSTOMER ",
    )
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        "customer_data/dataset.duckdb",
    )

    assert load_ui_config(DEFAULT_DATABASE).is_customer


def test_demo_defaults_to_ollama():
    config = load_ui_config(DEFAULT_DATABASE)

    assert config.provider == "ollama"


def test_customer_defaults_to_openai(monkeypatch):
    monkeypatch.setenv(
        "SQL_ASSISTANT_MODE",
        "customer",
    )
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        "data/dataset.duckdb",
    )

    config = load_ui_config(DEFAULT_DATABASE)

    assert config.provider == "openai"


@pytest.mark.parametrize(
    ("mode", "provider"),
    [
        ("demo", "ollama"),
        ("demo", "openai"),
        ("customer", "ollama"),
        ("customer", "openai"),
    ],
)
def test_explicit_provider_selection(
    monkeypatch,
    mode,
    provider,
):
    monkeypatch.setenv("SQL_ASSISTANT_MODE", mode)
    monkeypatch.setenv(
        "CUSTOMER_DATABASE",
        "data/dataset.duckdb",
    )
    monkeypatch.setenv("SQL_PROVIDER", provider)

    config = load_ui_config(DEFAULT_DATABASE)

    assert config.provider == provider


@pytest.mark.parametrize(
    "provider",
    ["", "unknown", "both"],
)
def test_rejects_invalid_provider(monkeypatch, provider):
    monkeypatch.setenv("SQL_PROVIDER", provider)

    with pytest.raises(ValueError, match="SQL_PROVIDER"):
        load_ui_config(DEFAULT_DATABASE)


def test_normalizes_provider(monkeypatch):
    monkeypatch.setenv("SQL_PROVIDER", " OPENAI ")

    config = load_ui_config(DEFAULT_DATABASE)

    assert config.provider == "openai"