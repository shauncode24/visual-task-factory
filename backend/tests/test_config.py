"""Tests for vtf.core.config."""

from __future__ import annotations

from vtf.core import config


def test_config_exposes_paths_and_env_fields() -> None:
    assert config.ROOT_DIR.name == "visual-task-factory"
    assert config.DATA_DIR == config.ROOT_DIR / "data"
    assert config.RESULTS_DIR == config.ROOT_DIR / "results"
    assert config.LOGS_DIR == config.ROOT_DIR / "logs"
    assert isinstance(config.DATABASE_URL, str) and config.DATABASE_URL
    assert isinstance(config.MODELS, list)


def test_normalize_database_url_maps_neon_postgres_to_psycopg3() -> None:
    raw = "postgresql://user:secret@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require"
    assert config.normalize_database_url(raw) == (
        "postgresql+psycopg://user:secret@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require"
    )
    assert config.normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert config.normalize_database_url("postgresql+psycopg://u:p@h/db") == (
        "postgresql+psycopg://u:p@h/db"
    )
    assert config.normalize_database_url("sqlite:///./vtf.sqlite") == "sqlite:///./vtf.sqlite"
