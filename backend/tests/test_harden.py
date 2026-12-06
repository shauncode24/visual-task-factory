"""Planning of the hard set: aim just below a breakpoint, and at unreliable skills."""

from __future__ import annotations

import pandas as pd
import pytest

from vtf.analysis.harden import knob_targets, levels_near, skill_targets

GAP = [50, 35, 25, 18, 12, 8, 5, 3, 2, 1]  # easy to hard, falling
BARS = [4, 6, 8, 10, 12, 14, 16, 20]  # easy to hard, rising


@pytest.mark.parametrize("levels, threshold, status, expected", [
    (GAP, 8.8, "ok", (12, 8, 5, 3)),                 # the level just easier, then harder ones
    (BARS, 10.3, "ok", (10, 12, 14, 16)),            # works for rising levels too
    (GAP, 8.8, "weak: fewer than 6 reversals", (12, 8, 5, 3)),
    (GAP, None, "never failed: beyond the hardest level", (5, 3, 2, 1)),
    (GAP, None, "indistinguishable from chance", ()),  # no breakpoint to sit below
    (GAP, None, "ok", ()),
    (GAP, 1, "ok", (1,)),                            # at the hardest level
    (GAP, 0.5, "ok", (1,)),                          # beyond the levels: the nearest end
    (GAP, 60, "ok", (50, 35, 25, 18)),
])
def test_levels_near(levels, threshold, status, expected) -> None:
    assert levels_near(levels, threshold, status) == expected


def test_knob_targets_skip_what_has_no_breakpoint_and_say_why() -> None:
    table = pd.DataFrame([
        {"model": "m", "knob": "top2_gap_pct", "threshold": 8.8, "status": "ok"},
        {"model": "m", "knob": "containment_margin_px", "threshold": None,
         "status": "indistinguishable from chance"},
        {"model": "other", "knob": "category_load", "threshold": 10.0, "status": "ok"},
    ])
    targets, skipped = knob_targets(table, "m", lambda k: GAP)
    assert [t.knob for t in targets] == ["top2_gap_pct"]
    assert [s.what for s in skipped] == ["containment_margin_px"]
    assert "indistinguishable" in skipped[0].reason


def test_knob_targets_with_no_breakpoints() -> None:
    assert knob_targets(pd.DataFrame(), "m", lambda k: GAP) == ([], [])


def frame(rows: list[tuple]) -> pd.DataFrame:
    return pd.DataFrame([{
        "model": m, "family": f, "subtype": s, "question_type": q, "role": "main",
        "factor_name": "clean", "factor_level": "clean", "condition": "image",
        "status": "completed", "is_correct": c, "chance": 0.25, "group_id": f"g{i}",
        "question_id": f"q{i}",
    } for i, (m, f, s, q, c) in enumerate(rows)])


def test_skill_targets_are_the_models_unreliable_skills_only() -> None:
    rows = ([("a", "charts", "pie", "argmax", False)] * 12
            + [("a", "charts", "bar", "argmax", True)] * 12
            + [("b", "charts", "bar", "argmax", False)] * 12)
    weak = skill_targets(frame(rows), "a", {"pie": "Pie chart"})
    scene = [t for t in weak if t.subtype]
    assert [(t.family, t.subtype, t.label) for t in scene] == [("charts", "pie", "Pie chart")]
    assert all(t.subtype != "bar" for t in weak)  # reliable skills are not targeted
    assert any(t.question_type == "argmax" for t in weak) is False  # argmax is 12 of 24: mixed


def test_no_answers_no_skill_targets() -> None:
    assert skill_targets(pd.DataFrame(), "a") == []
