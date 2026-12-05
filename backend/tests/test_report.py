"""The result tables (Phase 10)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from test_audit import seed
from vtf.analysis.report import _difference_ci, analyze, export_responses
from vtf.plugins import load_plugins


def test_difference_interval_contains_the_difference() -> None:
    low, high = _difference_ci(90, 100, 60, 100)
    assert low < 0.30 < high
    assert low > 0


def test_analyze_and_export_write_traceable_files(db_session: Session, tmp_path: Path) -> None:
    load_plugins()
    seed(db_session, "main", {"m1": False, "m2": True}, "Q-1")
    seed(db_session, "control", {"m1": True, "m2": None}, "Q-2")
    out = tmp_path / "results"
    analyze(db_session, ["RUN-a"], out)
    controls = (out / "controls.csv").read_text()
    assert "control_pass_rate" in controls
    data = json.loads((out / "metrics.json").read_text())
    assert data["models"]["m2"]["api_errors"] == 1
    rows = json.loads(export_responses(db_session, ["RUN-a"], "json", out).read_text())
    assert len(rows) == 4
    with pytest.raises(ValueError):
        export_responses(db_session, ["RUN-a"], "xml", out)
