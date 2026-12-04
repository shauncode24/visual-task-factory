"""On-disk response cache (spec §5.4.1), so a repeated call never reaches the API.

Key = (model, prompt version, image hash or text hash, question id, condition,
attempt index). Only successful calls are cached; API errors are retried later.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from vtf.core import config
from vtf.evaluation.adapters import RawResult


def cache_key(
    model: str,
    prompt_version: str,
    content_hash: str,
    question_id: str,
    condition: str,
    attempt_index: int,
) -> str:
    parts = [model, prompt_version, content_hash, question_id, condition, attempt_index]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


class ResponseCache:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or config.DATA_DIR / "cache" / "responses"

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> RawResult | None:
        path = self._path(key)
        if not path.exists():
            return None
        return RawResult(**json.loads(path.read_text(encoding="utf-8")))

    def put(self, key: str, result: RawResult) -> None:
        if not result.ok:
            return
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result.to_dict()), encoding="utf-8")
