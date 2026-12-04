"""JSONL stage logging: one timestamped line per event in `logs/<stage>.jsonl`."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from vtf.core import config

_STAGE_NAME = re.compile(r"[a-z0-9_]+")
_RESERVED = {"ts", "stage"}


def log_event(stage: str, /, *, logs_dir: Path | None = None, **fields: object) -> Path:
    """Append one event to the stage log and return the log file path.

    Values that are not JSON types (paths, datetimes) are stored as strings.
    Non-finite numbers are rejected, so every line stays valid JSON.
    """
    if not _STAGE_NAME.fullmatch(stage):
        raise ValueError(f"invalid stage name {stage!r}")
    if clash := _RESERVED & fields.keys():
        raise ValueError(f"reserved log fields: {sorted(clash)}")

    record = {"ts": datetime.now(UTC).isoformat(), "stage": stage, **fields}
    line = json.dumps(record, default=str, allow_nan=False)

    directory = logs_dir if logs_dir is not None else config.LOGS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{stage}.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    return path
