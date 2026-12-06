"""Shared helpers of the API: database session, safe JSON and image links."""

from __future__ import annotations

import math
import time
from collections.abc import Iterator
from functools import lru_cache

import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from vtf.analysis.data import load_responses
from vtf.core import config, db
from vtf.plugins import load_plugins
from vtf.staircase_run import KNOBS  # noqa: F401  (re-exported for routers)

FRAME_TTL_S = 15.0
_FRAMES: dict[tuple, tuple[float, pd.DataFrame]] = {}

MODEL_LABELS = {
    "gemini/gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
    "ollama/gemma3:4b": "Gemma 3 4B",
    "groq/qwen/qwen3.8-27b": "Groq Qwen 3.8 27B",
    "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b": "NVIDIA Nemotron 3.5 VL",
}


@lru_cache(maxsize=4)
def _factory(url: str) -> sessionmaker[Session]:
    engine = db.make_engine(url)
    db.init_db(engine)
    return db.make_session_factory(engine)


def session_factory() -> sessionmaker[Session]:
    load_plugins()
    return _factory(config.DATABASE_URL)


def get_session() -> Iterator[Session]:
    with session_factory()() as session:
        yield session


def responses(session: Session, run_ids: list[str]) -> pd.DataFrame:
    """The graded frame of these runs (no staircase trials), cached briefly."""
    key = (config.DATABASE_URL, *run_ids)
    cached = _FRAMES.get(key)
    if cached and time.monotonic() - cached[0] < FRAME_TTL_S:
        return cached[1]
    frame = load_responses(session, run_ids)
    if not frame.empty:
        frame = frame[frame["role"] != "staircase"].reset_index(drop=True)
    _FRAMES[key] = (time.monotonic(), frame)
    return frame


def forget_cached_frames() -> None:
    _FRAMES.clear()


def clean(value: object) -> object:
    """Make pandas and NumPy values safe for JSON: NaN and infinity become null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [clean(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, str | bytes):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def records(table: pd.DataFrame) -> list[dict]:
    return [] if table.empty else clean(table.to_dict(orient="records"))


def model_label(model: str) -> str:
    return MODEL_LABELS.get(model, model.split("/", 1)[-1])


def image_url(sha256: str | None) -> str | None:
    return f"/api/images/{sha256}.png" if sha256 else None
