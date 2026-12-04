"""Tests for vtf.core.logging."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vtf.core.logging import log_event


def test_log_event_appends_valid_json_lines(tmp_path: Path) -> None:
    path = log_event("generate", logs_dir=tmp_path, accepted=3, image=Path("a.png"))
    log_event("generate", logs_dir=tmp_path, accepted=4)
    assert path == tmp_path / "generate.jsonl"
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [line["accepted"] for line in lines] == [3, 4]
    assert lines[0]["stage"] == "generate"
    assert lines[0]["ts"].endswith("+00:00")
    assert lines[0]["image"] == "a.png"


@pytest.mark.parametrize(
    ("stage", "fields"),
    [("../escape", {}), ("generate", {"ts": 1}), ("generate", {"x": float("nan")})],
)
def test_log_event_rejects_bad_input(tmp_path: Path, stage: str, fields: dict) -> None:
    with pytest.raises(ValueError):
        log_event(stage, logs_dir=tmp_path, **fields)
    assert not list(tmp_path.iterdir())
