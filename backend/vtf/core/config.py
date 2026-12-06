"""Project configuration loaded from `.env` and environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env", override=False)


def normalize_database_url(url: str) -> str:
    """Ensure Postgres URLs use the installed psycopg (v3) SQLAlchemy dialect."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned.removeprefix("postgres://")
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned.removeprefix("postgresql://")
    return cleaned


def _parse_models(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


DATABASE_URL: str = normalize_database_url(
    os.getenv("DATABASE_URL", f"sqlite:///{(ROOT_DIR / 'vtf.sqlite').as_posix()}")
)

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "")
NVIDIA_API_KEY: str = os.getenv("NVIDIA_API_KEY", "")
OLLAMA_HOST: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")

MODELS_RAW: str = os.getenv("MODELS", "")
MODELS: list[str] = _parse_models(MODELS_RAW)

DATA_DIR: Path = Path(os.getenv("VTF_DATA_DIR", str(ROOT_DIR / "data")))
RESULTS_DIR: Path = Path(os.getenv("VTF_RESULTS_DIR", str(ROOT_DIR / "results")))
LOGS_DIR: Path = Path(os.getenv("VTF_LOGS_DIR", str(ROOT_DIR / "logs")))
DOCS_DIR: Path = ROOT_DIR / "docs"
