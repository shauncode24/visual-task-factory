"""Tests for vtf.core.schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vtf.core import schemas as s

SHA = "a" * 64


def bar_data(**overrides: object) -> dict:
    data = {
        "family": "charts",
        "subtype": "bar",
        "title": "Quarterly sales by product",
        "x_label": "Product",
        "y_label": "Sales",
        "categories": ["Product A", "Product B", "Product C"],
        "series": {"Sales": [120, 250, 180]},
        "y_min": 0,
        "y_max": 300,
        "factors": {"baseline": "zero"},
    }
    return data | overrides


def spatial_data() -> dict:
    return {
        "family": "spatial",
        "subtype": "containment",
        "shapes": [
            {"id": "s1", "shape": "circle", "colour": "red", "cx": 100, "cy": 100, "size": 40},
            {
                "id": "s2",
                "shape": "triangle",
                "colour": "blue",
                "cx": 300,
                "cy": 300,
                "vertices": [[300, 270], [270, 315], [330, 315]],
            },
        ],
    }


def question_data(**overrides: object) -> dict:
    data = {
        "question_id": "Q-000123",
        "scene_id": "S-000045",
        "family": "charts",
        "subtype": "bar",
        "question_type": "argmax",
        "difficulty": "medium",
        "question": "Which product has the highest sales?",
        "answer_format": "choice",
        "options": ["Product A", "Product B", "Product C", "Product D"],
        "role": "main",
    }
    return data | overrides


def response_data(**overrides: object) -> dict:
    data = {
        "response_id": "R-009812",
        "eval_run_id": "RUN-003",
        "question_id": "Q-000123",
        "model": "provider/model-id",
        "condition": "image",
        "raw_response": '{"answer": "Product C"}',
        "parsed_answer": "Product C",
        "expected_answer": "Product D",
        "is_correct": False,
        "status": "completed",
        "latency_ms": 1250,
        "tokens": {"input": 500, "output": 20},
    }
    return data | overrides


@pytest.mark.parametrize(
    ("enum", "values"),
    [
        (s.Family, {"charts", "spatial"}),
        (s.Difficulty, {"easy", "medium", "hard"}),
        (s.QuestionRole, {"main", "control", "unanswerable", "staircase"}),
        (s.AnswerFormat, {"choice", "yes_no", "integer", "numeric", "not_answerable"}),
        (s.Condition, {"image", "text_twin"}),
        (s.ResponseStatus, {"completed", "unparseable", "refused", "api_error"}),
        (s.AuditStatus, {"unreviewed", "keep", "fix", "remove"}),
        (
            s.FailureLabel,
            {
                "perception",
                "reasoning",
                "anomaly",
                "adjacent_confusion",
                "value_misread",
                "hallucination",
                "false_abstain",
                "unparseable",
                "refused",
                "api_error",
            },
        ),
    ],
)
def test_enum_values(enum: type, values: set[str]) -> None:
    assert {member.value for member in enum} == values


def test_knob_spec() -> None:
    knob = s.KnobSpec(name="category_load", levels=[4, 6, 8], unit="bars")
    assert knob.levels == [4, 6, 8]
    assert all(isinstance(v, int) for v in knob.levels)
    with pytest.raises(ValidationError):
        s.KnobSpec(name="x", levels=[4, 4], unit="bars")


def test_profile_spec_parses_spec_example() -> None:
    profile = s.ProfileSpec.model_validate_json(
        '{"distribution": "normal",'
        ' "characteristics": ["near_identical_values", "one_extreme_value"],'
        ' "relationships": ["percentage_difference"]}'
    )
    assert profile.distribution == "normal"
    assert len(profile.characteristics) == 2
    with pytest.raises(ValidationError):
        s.ProfileSpec(characteristics=["made_up"])


def test_chart_spec_valid_bar() -> None:
    spec = s.ChartSpec.model_validate(bar_data())
    assert spec.series["Sales"] == [120.0, 250.0, 180.0]


@pytest.mark.parametrize(
    "overrides",
    [
        {"series": {"Sales": [1, 2]}},
        {"categories": ["A", "A", "B"]},
        {"series": {"Sales": [1, 2, float("nan")]}},
        {"y_min": 10, "y_max": 10},
        {"series": {"a": [1, 2, 3], "b": [1, 2, 3]}},
        {"subtype": "grouped_bar"},
        {"subtype": "pie", "series": {"Sales": [0, 0, 0]}},
        {"subtype": "pie", "series": {"Sales": [5, -1, 3]}},
    ],
)
def test_chart_spec_rejects_inconsistent_data(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        s.ChartSpec.model_validate(bar_data(**overrides))


def test_spatial_spec_valid() -> None:
    spec = s.SpatialSpec.model_validate(spatial_data())
    assert (spec.canvas_width, spec.canvas_height) == (640, 640)
    assert len(spec.shapes) == 2


def test_spatial_spec_rejects_bad_geometry_and_duplicate_ids() -> None:
    with pytest.raises(ValidationError):
        s.SpatialShape(id="a", shape="circle", colour="red", cx=1, cy=1)
    with pytest.raises(ValidationError):
        s.SpatialShape(
            id="a", shape="rectangle", colour="red", cx=1, cy=1, vertices=[(0, 0), (1, 1)]
        )
    data = spatial_data()
    data["shapes"][1]["id"] = "s1"
    with pytest.raises(ValidationError):
        s.SpatialSpec.model_validate(data)


@pytest.mark.parametrize(
    ("data", "cls"), [(bar_data(), s.ChartSpec), (spatial_data(), s.SpatialSpec)]
)
def test_scene_spec_discriminates_and_round_trips(data: dict, cls: type) -> None:
    spec = s.parse_scene_spec(data)
    assert type(spec) is cls
    assert s.parse_scene_spec(spec.model_dump_json()) == spec


def test_scene_spec_rejects_unknown_family() -> None:
    with pytest.raises(ValidationError):
        s.parse_scene_spec(bar_data(family="tables"))


def test_fidelity_report() -> None:
    report = s.FidelityReport(
        passed=False,
        errors=[s.FidelityItemError(item="Product A", metric="value", expected=120)],
        tolerance={"value": 4.5},
        notes=["bar not detected"],
    )
    assert report.errors[0].measured is None


def test_rendered_image() -> None:
    assert s.RenderedImage(path="x.png", sha256=SHA, width=800, height=600).width == 800
    with pytest.raises(ValidationError):
        s.RenderedImage(path="x.png", sha256="nothex", width=800, height=600)


def test_question_record_matches_spec_and_has_no_answer() -> None:
    assert set(s.QuestionRecord.model_fields) == set(question_data())
    for model in (s.QuestionRecord, s.QuestionTemplate):
        assert not any("answer_hash" == f or "expected" in f for f in model.model_fields)
    s.QuestionRecord.model_validate(question_data())
    with pytest.raises(ValidationError):
        s.QuestionRecord.model_validate(question_data(expected_answer="Product D"))
    with pytest.raises(ValidationError):
        s.QuestionRecord.model_validate(question_data(options=None))


def test_ground_truth_record_preserves_answer_type() -> None:
    record = s.GroundTruthRecord(
        question_id="Q-1", expected_answer=3, answer_hash=SHA, text_twin="Chart: x"
    )
    assert type(record.expected_answer) is int
    with pytest.raises(ValidationError):
        s.GroundTruthRecord(
            question_id="Q-1", expected_answer=True, answer_hash=SHA, text_twin="Chart: x"
        )


def test_response_record_matches_spec_example() -> None:
    record = s.ResponseRecord.model_validate(response_data())
    assert record.tokens.input == 500


def test_response_record_api_error_is_never_graded() -> None:
    ok = response_data(status="api_error", is_correct=None, raw_response=None, parsed_answer=None)
    s.ResponseRecord.model_validate(ok)
    with pytest.raises(ValidationError):
        s.ResponseRecord.model_validate(ok | {"is_correct": False})
    with pytest.raises(ValidationError):
        s.ResponseRecord.model_validate(response_data(is_correct=None))
