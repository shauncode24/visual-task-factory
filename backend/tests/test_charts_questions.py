"""Tests for the M2 question engine and chart question builders (steps 3.1-3.14)."""

from __future__ import annotations

import ast
import json
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.pipeline import generate_group
from vtf.core.schemas import (
    AnswerFormat,
    ChartSpec,
    Difficulty,
    ProfileSpec,
    QuestionRole,
)
from vtf.groundtruth.engine import answer_hash, fill_ground_truth
from vtf.plugins.charts import questions as q
from vtf.plugins.charts.generator import TRENDS, sample_spec
from vtf.plugins.charts.groundtruth import compute_answer
from vtf.plugins.charts.plugin import ChartsPlugin
from vtf.questions.engine import (
    build_dataset_questions,
    position_balance_pvalue,
    stratified_types,
)

BACKEND = Path(__file__).resolve().parents[1]


def spec(subtype: str, seed: int, difficulty=Difficulty.MEDIUM, chars=None) -> ChartSpec:
    return sample_spec(subtype, difficulty, ProfileSpec(characteristics=chars or []), seed)


def test_templates_exist_for_every_chart_type() -> None:
    covered = set()
    for subtype, types in q.QUESTION_TYPES.items():
        for seed in range(20):
            covered |= {t.question_type for t in q.question_templates(spec(subtype, seed))}
        assert set(types) <= covered, subtype
    assert q.build_question(spec("bar", 1), "unanswerable") is not None
    for template in q.question_templates(spec("grouped_bar", 1)):
        assert "{" not in template.question and "}" not in template.question


def test_options_are_all_categories_in_varying_order() -> None:
    orders = set()
    for seed in range(20):
        chart = spec("bar", seed)
        template = q.build_question(chart, "argmax")
        assert sorted(template.options) == sorted(chart.categories)
        orders.add(tuple(chart.categories.index(o) for o in template.options))
    assert len(orders) > 10


def test_siblings_get_the_same_question() -> None:
    chart = spec("line", 3)
    variant = chart.model_copy(update={"factors": {"gridlines": "off"}})
    for question_type in q.QUESTION_TYPES["line"]:
        assert q.build_question(chart, question_type) == q.build_question(variant, question_type)


def test_rank_k_skips_ties() -> None:
    assert q._rank_is_unique([90, 80, 80, 10], 2) is False
    assert q._rank_is_unique([90, 80, 70, 70], 3) is False
    assert q._rank_is_unique([90, 80, 70, 70], 2) is True
    for seed in range(200):
        chart = spec("bar", seed, chars=["duplicate_value"])
        template = q.build_question(chart, "rank_k")
        if template is not None:
            values = sorted(chart.series[template.params["series"]], reverse=True)
            k = template.params["k"]
            assert values[k - 1] not in (values[k - 2], *values[k : k + 1])


@pytest.mark.parametrize("subtype", ["bar", "grouped_bar", "line"])
def test_read_value_and_difference(subtype: str) -> None:
    for seed in range(10):
        chart = spec(subtype, seed)
        read = q.build_question(chart, "read_value")
        assert read.params["category"] in chart.categories
        assert read.answer_format is AnswerFormat.NUMERIC
        diff = q.build_question(chart, "difference")
        assert diff.params["category_a"] != diff.params["category_b"]


def test_percent_change_on_line_only() -> None:
    assert q.build_question(spec("bar", 1), "percent_change") is None
    for seed in range(30):
        chart = spec("line", seed)
        template = q.build_question(chart, "percent_change")
        if template is None:
            continue
        a = chart.categories.index(template.params["category_a"])
        b = chart.categories.index(template.params["category_b"])
        assert a < b
        assert chart.series[template.params["series"]][a] >= 0.1 * chart.y_max


def test_count_above_threshold_keeps_its_margin() -> None:
    for subtype in ("bar", "grouped_bar", "line"):
        for seed in range(100):
            chart = spec(subtype, seed, Difficulty.HARD)
            template = q.build_question(chart, "count_above")
            if template is None:
                continue
            t = template.params["threshold"]
            span = chart.y_max - chart.y_min
            values = chart.series[template.params["series"]]
            assert min(values) < t < max(values)
            assert all(abs(v - t) >= 0.03 * max(t, span) for v in values)


def test_trend_period_skips_ties_and_lists_consecutive_periods() -> None:
    for seed in range(40):
        chart = spec("line", seed, chars=[TRENDS[seed % 4]])
        template = q.build_question(chart, "trend_period")
        if TRENDS[seed % 4] == "increasing":
            assert template is None  # no decline to ask about
            continue
        if template is None:
            continue
        assert len(template.options) == len(chart.categories) - 1
        assert compute_answer(chart, template).value in template.options


def test_unanswerable_category_is_truly_absent() -> None:
    for subtype in ("bar", "grouped_bar", "line"):
        for seed in range(30):
            chart = spec(subtype, seed)
            template = q.build_question(chart, "unanswerable")
            assert template.params["category"] not in chart.categories
            assert template.params["category"] in template.question
            assert template.role is QuestionRole.UNANSWERABLE


def test_stratified_assignment_hits_equal_counts() -> None:
    subtypes = ["bar"] * 12 + ["line"] * 6
    assigned = stratified_types(subtypes, q.QUESTION_TYPES, seed=1)
    bar = Counter(t for s, t in zip(subtypes, assigned) if s == "bar")
    line = Counter(t for s, t in zip(subtypes, assigned) if s == "line")
    assert set(bar.values()) == {2} and set(bar) == set(q.QUESTION_TYPES["bar"])
    assert set(line.values()) == {1}


def test_correct_option_position_is_balanced() -> None:
    positions, sizes = [], []
    for subtype in ("bar", "grouped_bar", "pie", "line"):
        for seed in range(150):
            chart = spec(subtype, seed)
            for question_type in ("argmax", "argmin", "rank_k", "trend_period"):
                if question_type not in q.QUESTION_TYPES[subtype]:
                    continue
                template = q.build_question(chart, question_type)
                if template is None:
                    continue
                answer = compute_answer(chart, template).value
                positions.append(template.options.index(answer))
                sizes.append(len(template.options))
    assert len(positions) > 1000
    assert position_balance_pvalue(positions, sizes) > 0.001
    # The check itself detects a bias towards the first option.
    assert position_balance_pvalue([0] * len(sizes), sizes) < 1e-6


@pytest.fixture
def dataset(db_session: Session, charts: ChartsPlugin) -> Session:
    for group in charts.dataset_plan("D-test", 6, 42):
        generate_group(db_session, charts, "D-test", group)
    return db_session


def test_dataset_questions_are_stored_without_answers_and_deduped(
    dataset: Session, charts: ChartsPlugin, temp_logs: Path
) -> None:
    stats = build_dataset_questions(dataset, charts, "D-test", seed=42)
    questions = dataset.scalars(select(db.Question)).all()
    accepted = dataset.scalars(select(db.Scene).where(db.Scene.accepted)).all()
    assert stats.created == len(questions) == len(accepted)
    assert all(row.expected_answer_json is None and row.answer_hash is None for row in questions)
    roles = Counter(row.role for row in questions)
    assert roles["control"] == 2 and roles["unanswerable"] == 2

    # Every sibling of a group carries the same question.
    by_group: dict[str, set] = {}
    for row in questions:
        scene = dataset.get(db.Scene, row.scene_id)
        by_group.setdefault(scene.group_id, set()).add(
            (row.question_text, json.dumps(row.options_json))
        )
    assert all(len(v) == 1 for v in by_group.values())

    again = build_dataset_questions(dataset, charts, "D-test", seed=42)
    assert again.created == 0 and again.duplicates == stats.created

    # M2 output never contains the answer or its hash.
    fill_ground_truth(dataset, charts, "D-test")
    for row in dataset.scalars(select(db.Question)):
        leaked = [str(row.expected_answer_json), row.answer_hash]
        public = json.dumps([row.question_text, row.options_json, row.params_json])
        assert row.answer_hash not in public
        if row.answer_format != "choice":
            assert f" {row.expected_answer_json}?" not in row.question_text
        assert answer_hash(row.expected_answer_json) == leaked[1]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_module_boundaries() -> None:
    m2 = [BACKEND / "vtf/questions/engine.py", BACKEND / "vtf/plugins/charts/questions.py"]
    m3 = [BACKEND / "vtf/groundtruth/engine.py", BACKEND / "vtf/plugins/charts/groundtruth.py"]
    for path in m2:
        assert not any("groundtruth" in name for name in _imports(path)), path
    for path in m3:
        imported = _imports(path)
        assert not any("questions" in n or "renderer" in n or "fidelity" in n for n in imported)
        assert not any("evaluation" in n for n in imported)
