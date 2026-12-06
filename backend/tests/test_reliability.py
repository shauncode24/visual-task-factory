"""The reliability card rules (a skill is rated from its 95% interval, never its point value)."""

from __future__ import annotations

import pandas as pd
import pytest

from vtf.analysis.reliability import MIN_N, skill_table, verdict
from vtf.api.card import build


@pytest.mark.parametrize("k, n, expected", [
    (10, 10, "reliable"),       # interval 72-100%
    (18, 18, "reliable"),
    (9, 10, "mixed"),           # interval starts at 60%
    (6, 20, "unreliable"),      # interval ends at 52%
    (1, 12, "unreliable"),
    (4, 10, "mixed"),           # interval ends at 69%
    (10 - 1, MIN_N - 1, "too_few"),
    (0, 0, "too_few"),
])
def test_verdict_follows_the_interval(k: int, n: int, expected: str) -> None:
    assert verdict(k, n) == expected


def test_a_small_perfect_sample_is_never_rated_reliable() -> None:
    assert verdict(9, 9) == "too_few"


def frame(rows: list[tuple]) -> pd.DataFrame:
    """(model, family, subtype, question_type, correct) -> the columns the rules read."""
    return pd.DataFrame([{
        "model": m, "family": f, "subtype": s, "question_type": q, "role": "main",
        "factor_name": "clean", "factor_level": "clean", "condition": "image", "status": "completed",
        "is_correct": c, "chance": 0.25, "group_id": f"g{i}", "question_id": f"q{i}",
    } for i, (m, f, s, q, c) in enumerate(rows)])


def test_skill_table_rates_each_scene_type_and_chart_question() -> None:
    rows = [("a", "charts", "bar", "argmax", True)] * 10 + [
        ("a", "charts", "pie", "argmax", False)] * 10 + [
        ("a", "spatial", "containment", "containment", True)] * 3
    table = skill_table(frame(rows))
    by = {(r.kind, r.key): r.verdict for r in table.itertuples()}
    assert by[("scene type", "bar")] == "reliable"
    assert by[("scene type", "pie")] == "unreliable"
    assert by[("scene type", "containment")] == "too_few"
    # question types are listed for charts only; for shape scenes they repeat the scene type
    assert ("question", "containment") not in by
    assert by[("question", "argmax")] == "mixed"  # 10 of 20 right


def test_api_errors_are_not_counted_as_wrong() -> None:
    rows = frame([("a", "charts", "bar", "argmax", True)] * 10)
    failed = rows.iloc[:1].assign(status="api_error", is_correct=False, question_id="x")
    table = skill_table(pd.concat([rows, failed], ignore_index=True))
    bar = table[(table["kind"] == "scene type") & (table["key"] == "bar")].iloc[0]
    assert (bar["k"], bar["n"], bar["api_errors"]) == (10, 10, 1)
    assert bar["verdict"] == "reliable"


def test_a_partial_model_gets_no_ratings_and_cards_list_every_model() -> None:
    rows = ([("a", "charts", "bar", "argmax", True)] * 10
            + [("b", "charts", "bar", "argmax", True)] * 10)
    cards = {c["model"]: c for c in build(frame(rows), pd.DataFrame(), partial={"b"})}
    assert [s["area"] for s in cards["a"]["use_for"]] == [
        "Bar chart", "Finding the largest (charts)"]
    assert cards["b"]["partial"] and not any(
        cards["b"][k] for k in ("use_for", "avoid", "mixed", "not_rated"))
    assert cards["a"]["breakpoints"] == [] and cards["a"]["seeing"] is None


def test_no_answers_gives_no_cards() -> None:
    assert build(pd.DataFrame(), pd.DataFrame(), set()) == []


def test_the_read_the_numbers_caveat_goes_when_a_hidden_label_twin_was_run() -> None:
    rows = frame([("a", "charts", "bar", "argmax", True)] * 10)
    def stairs(*knobs: str) -> pd.DataFrame:
        return pd.DataFrame([{
            "model": "a", "knob": k, "trials": 30, "correct": 30, "threshold": None,
            "status": "never failed: beyond the hardest level", "hardest_level": 1.0}
            for k in knobs])
    only = build(rows, stairs("top2_gap_pct"), set())[0]["breakpoints"]
    both = build(rows, stairs("top2_gap_pct", "top2_gap_pct_nolabels"), set())[0]["breakpoints"]
    assert [b["may_read_numbers"] for b in only] == [True]
    assert [b["may_read_numbers"] for b in both] == [False, False]
