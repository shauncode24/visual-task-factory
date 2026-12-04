"""Tests for the M3 ground-truth engine and chart answers (steps 3.15-3.22)."""

from __future__ import annotations

from functools import cache

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from reference_answers import reference_answer
from vtf.core import db
from vtf.core.pipeline import generate_group
from vtf.core.schemas import AnswerFormat, ChartSpec, Difficulty, ProfileSpec, QuestionTemplate
from vtf.groundtruth.engine import answer_hash, fill_ground_truth
from vtf.plugins.charts import groundtruth as gt
from vtf.plugins.charts import questions as q
from vtf.plugins.charts.generator import TRENDS, sample_spec
from vtf.plugins.charts.plugin import ChartsPlugin
from vtf.questions.engine import build_dataset_questions, yes_no_shares

PROFILES = [[], ["near_identical_values"], ["one_extreme_value"], ["duplicate_value"]]


def template(question_type: str, **params) -> QuestionTemplate:
    return QuestionTemplate(
        question_type=question_type,
        question="?",
        answer_format=AnswerFormat.NUMERIC,
        params=params,
    )


def toy(**factors: str) -> ChartSpec:
    return ChartSpec(
        subtype="bar",
        title="t",
        x_label="Product",
        y_label="Units",
        categories=["A", "B", "C", "D"],
        series={"Units": [120.0, 250.0, 180.0, 310.0]},
        y_min=0,
        y_max=400,
        factors=factors,
    )


@pytest.mark.parametrize(
    ("question_type", "params", "expected"),
    [
        ("argmax", {}, "D"),
        ("argmin", {}, "A"),
        ("rank_k", {"k": 2}, "B"),
        ("rank_k", {"k": 3}, "C"),
        ("read_value", {"category": "C"}, 180),
        ("difference", {"category_a": "A", "category_b": "D"}, 190),
        ("percent_change", {"category_a": "A", "category_b": "C"}, 50),
        ("count_above", {"threshold": 200}, 2),
        ("trend_period", {}, "B to C"),
        ("control", {"template": "argmax"}, "D"),
        ("unanswerable", {"category": "Z"}, "NOT_ANSWERABLE"),
    ],
)
def test_compute_answer(question_type: str, params: dict, expected: object) -> None:
    answer = gt.compute_answer(toy(), template(question_type, series="Units", **params))
    assert answer.value == expected


def test_tolerance_rule_both_branches() -> None:
    shown = gt.compute_answer(toy(), template("read_value", series="Units", category="C"))
    assert shown.tolerance == 0
    hidden = gt.compute_answer(
        toy(value_labels="hidden"), template("read_value", series="Units", category="C")
    )
    # span 400 -> major tick 100 -> half a minor tick 10, versus 2% of span 8
    assert hidden.tolerance == 10
    assert gt.value_tolerance(toy(value_labels="hidden"), [1.0]) == max(
        gt.nice_step(400) / 10, 8
    )
    fractional = toy().model_copy(update={"series": {"Units": [1.5, 2.0, 3.0, 4.0]}})
    assert gt.value_tolerance(fractional, [1.5]) > 0
    pc = gt.compute_answer(
        toy(value_labels="hidden"),
        template("percent_change", series="Units", category_a="A", category_b="C"),
    )
    assert pc.tolerance > 10  # 10-unit reading error on a base of 120


def test_answer_hash_is_deterministic_and_type_aware() -> None:
    assert answer_hash("D") == answer_hash("D")
    assert answer_hash(3) != answer_hash("3")
    assert len(answer_hash(1.5)) == 64


def test_serialize_for_text() -> None:
    text = gt.serialize_for_text(toy())
    assert text.splitlines()[0] == "Chart: t"
    assert "A: 120" in text and "D: 310" in text
    grouped = sample_spec("grouped_bar", Difficulty.MEDIUM, ProfileSpec(), 2)
    lines = gt.serialize_for_text(grouped).splitlines()
    assert lines[4] == " | ".join([grouped.x_label, *grouped.series])
    assert len(lines) == 5 + len(grouped.categories)


@cache
def specs(subtype: str) -> tuple[ChartSpec, ...]:
    out = []
    for seed in range(1000):
        chars = [TRENDS[seed % 4]] if subtype == "line" else PROFILES[seed % 4]
        if subtype == "pie":
            chars = []
        difficulty = list(Difficulty)[seed % 3]
        out.append(sample_spec(subtype, difficulty, ProfileSpec(characteristics=chars), seed))
    return tuple(out)


ALL_TYPES = sorted({t for ts in q.QUESTION_TYPES.values() for t in ts} | {"unanswerable"})


@pytest.mark.parametrize("question_type", ALL_TYPES)
def test_cross_check_against_reference_on_1000_specs(question_type: str) -> None:
    checked = 0
    subtypes = [s for s, ts in q.QUESTION_TYPES.items() if question_type in ts]
    if question_type == "unanswerable":
        subtypes = ["bar", "grouped_bar", "line"]
    while checked < 1000:
        for subtype in subtypes:
            for chart in specs(subtype):
                if checked >= 1000:
                    break
                built = q.build_question(chart, question_type)
                if built is None:
                    continue
                mine = gt.compute_answer(chart, built).value
                theirs = reference_answer(chart.model_dump(), question_type, built.params)
                if isinstance(theirs, float):
                    assert mine == pytest.approx(theirs, abs=1e-3)
                else:
                    assert mine == theirs, (question_type, chart, built.params)
                checked += 1
        if checked == 0:
            pytest.fail(f"no {question_type} question could be built")


def test_ground_truth_rows_are_saved(
    db_session: Session, charts: ChartsPlugin
) -> None:
    for group in charts.dataset_plan("D-test", 3, 7)[:5]:
        generate_group(db_session, charts, "D-test", group)
    build_dataset_questions(db_session, charts, "D-test", seed=7)
    filled = fill_ground_truth(db_session, charts, "D-test")
    rows = db_session.scalars(select(db.Question)).all()
    assert filled == len(rows) > 0
    for row in rows:
        assert row.answer_hash == answer_hash(row.expected_answer_json)
        assert row.text_twin.startswith("Chart: ")
        if row.answer_format == "choice":
            assert row.expected_answer_json in row.options_json
    assert fill_ground_truth(db_session, charts, "D-test") == 0


def test_yes_no_balance_scaffolding() -> None:
    answers = [("containment", "easy", "yes"), ("containment", "easy", "no"),
               ("overlap", "hard", "yes"), ("overlap", "hard", "yes")]
    shares = yes_no_shares(answers)
    assert shares[("containment", "easy")] == 0.5
    assert shares[("overlap", "hard")] == 1.0
