"""Spatial plug-in: geometry rules, fidelity, questions, ground truth (Phase 7)."""

from __future__ import annotations

import json
from collections import Counter
from functools import cache
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from reference_spatial import reference_spatial_answer
from test_charts_questions import _imports
from vtf.core import db
from vtf.core.pipeline import (
    SceneRequest,
    _with_factor,
    check_image_file,
    generate_group,
    validate_and_store_scene,
)
from vtf.core.schemas import (
    AnswerFormat,
    Difficulty,
    Family,
    ProfileSpec,
    ResponseStatus,
    SpatialSpec,
)
from vtf.evaluation.grading import grade
from vtf.groundtruth.engine import fill_ground_truth
from vtf.plugins.spatial import generator, geometry as geo, groundtruth, questions, renderer
from vtf.plugins.spatial.plugin import SpatialPlugin, seed_for_case
from vtf.questions.engine import build_dataset_questions, yes_no_shares

BACKEND = Path(__file__).resolve().parents[1]
DIFFICULTIES = list(Difficulty)


@pytest.fixture
def spatial(tmp_path: Path) -> SpatialPlugin:
    return SpatialPlugin(image_dir=tmp_path / "images")


@cache
def specs(subtype: str, count: int) -> tuple[tuple[int, SpatialSpec], ...]:
    return tuple(
        (seed, generator.sample_spec(subtype, DIFFICULTIES[seed % 3], ProfileSpec(), seed))
        for seed in range(count))


def pair(spec: SpatialSpec):
    shapes = {s.id: geo.polygon(s) for s in spec.shapes}
    return shapes["t-inner"], shapes["t-outer"]


def test_palette_and_primitives() -> None:
    assert len(set(geo.PALETTE.values())) == 10
    for kind in geo.KINDS:
        assert geo.polygon(geo.make_shape("s", kind, "red", 100, 100, 60, 50)).is_valid


def test_containment_scenes_follow_the_margin_rules_and_referents_are_unique() -> None:
    cases: Counter = Counter()
    for seed, spec in specs("containment", 500):
        case = generator.case_for(seed)
        inner, outer = pair(spec)
        if case == "inside":
            assert outer.contains(inner) and geo.clearance(inner, outer) >= 7.95
        elif case == "disjoint":
            assert not inner.intersects(outer) and inner.distance(outer) >= 7.95
        else:
            assert inner.intersects(outer) and geo.protrusion(inner, outer) >= 7.95
        assert len({(s.colour, s.shape) for s in spec.shapes}) == len(spec.shapes)
        assert generator.check_constraints(spec) == []
        cases[case] += 1
    assert cases["inside"] == cases["disjoint"] + cases["protrude"]


def test_counting_scenes_have_no_overlap_and_stay_in_range() -> None:
    for _, spec in specs("count_shape", 500):
        targets = [s for s in spec.shapes if s.id.startswith("t")]
        assert 1 <= len(targets) <= 15
        assert sum(s.shape == targets[0].shape for s in spec.shapes) == len(targets)
        for a, b in combinations([geo.polygon(s) for s in spec.shapes], 2):
            assert a.distance(b) >= geo.MIN_GAP - 0.05


@pytest.mark.parametrize("level", [40, 20, 7, 3])
@pytest.mark.parametrize("residue", [0, 1, 3])
def test_containment_knob_sets_the_exact_margin(level: int, residue: int) -> None:
    seed = seed_for_case(42, residue, "knob", level)
    spec = generator.sample_spec("containment", Difficulty.MEDIUM, ProfileSpec(), seed,
                                 {"containment_margin_px": level})
    inner, outer = pair(spec)
    case = generator.case_for(seed)
    if case == "inside":
        assert geo.clearance(inner, outer) == pytest.approx(level, abs=0.1)
    elif case == "protrude":
        assert geo.protrusion(inner, outer) == pytest.approx(level, abs=0.1)
    else:
        assert inner.distance(outer) >= max(level, generator.MIN_MARGIN) - 0.05
    assert generator.check_constraints(spec) == []


def test_same_seed_gives_the_same_spec() -> None:
    args = ("containment", Difficulty.HARD, ProfileSpec(), 11)
    assert generator.sample_spec(*args) == generator.sample_spec(*args)


@pytest.mark.parametrize("subtype", ["containment", "count_shape"])
def test_factor_variants_keep_the_answer_and_pass_fidelity(
    spatial: SpatialPlugin, subtype: str
) -> None:
    spec = generator.sample_spec(subtype, Difficulty.MEDIUM, ProfileSpec(), 4)
    template = questions.question_templates(spec)[0]
    clean = spatial.render(spec, {})
    assert check_image_file(clean) == []
    for factor in spatial.applicable_factors(subtype):
        variant = _with_factor(spec, factor)
        image = spatial.render(variant, {})
        assert image.sha256 != clean.sha256
        assert variant.shapes == spec.shapes
        assert spatial.compute_answer(variant, template) == spatial.compute_answer(spec, template)
        report = spatial.fidelity_check(variant, image.path)
        assert report.passed, (factor, report.notes)


def test_distractors_only_add_shapes() -> None:
    spec = generator.sample_spec("containment", Difficulty.EASY, ProfileSpec(), 5)
    drawn = generator.drawn_shapes(_with_factor(spec, ("distractors", "extra")))
    assert drawn[: len(spec.shapes)] == spec.shapes
    assert len(drawn) == len(spec.shapes) + generator.DISTRACTORS


def test_adjacent_hues_leave_the_named_shapes_alone() -> None:
    spec = generator.sample_spec("containment", Difficulty.HARD, ProfileSpec(), 8)
    drawn = generator.drawn_shapes(_with_factor(spec, ("color_similarity", "adjacent")))
    assert drawn[:2] == spec.shapes[:2]
    assert drawn[2:] != spec.shapes[2:]


@pytest.mark.parametrize("damage", ["move", "remove"])
def test_fidelity_rejects_a_wrong_image(spatial: SpatialPlugin, damage: str) -> None:
    spec = generator.sample_spec("count_shape", Difficulty.MEDIUM, ProfileSpec(), 3)
    shapes = list(spec.shapes)
    if damage == "move":
        shapes[0] = geo.moved(shapes[0], shapes[0].cx + 6, shapes[0].cy)
    else:
        shapes = shapes[:-1]
    image = renderer.render(spec.model_copy(update={"shapes": shapes}), {}, spatial.image_dir)
    assert not spatial.fidelity_check(spec, image.path).passed


def test_image_uses_exact_palette_colours(spatial: SpatialPlugin) -> None:
    spec = generator.sample_spec("containment", Difficulty.EASY, ProfileSpec(), 2)
    pixels = np.asarray(Image.open(spatial.render(spec, {}).path))
    allowed = {renderer.WHITE, renderer.OUTLINE, *(geo.PALETTE[s.colour] for s in spec.shapes)}
    assert {tuple(int(v) for v in c) for c in np.unique(pixels.reshape(-1, 3), axis=0)} == allowed


@pytest.mark.parametrize("subtype", ["containment", "count_shape"])
def test_cross_check_against_reference_on_1000_specs(subtype: str) -> None:
    for _, spec in specs(subtype, 1000):
        template = questions.question_templates(spec)[0]
        expected = reference_spatial_answer(
            spec.model_dump(mode="json"), template.question_type, template.params)
        assert groundtruth.compute_answer(spec, template).value == expected


def test_unanswerable_names_an_absent_shape() -> None:
    for _, spec in specs("containment", 50):
        template = questions.build_unanswerable(spec)
        assert "hexagon" in template.question
        assert groundtruth.compute_answer(spec, template).value == "NOT_ANSWERABLE"


def test_text_twin_is_a_json_object_list() -> None:
    spec = specs("containment", 3)[0][1]
    objects = json.loads(groundtruth.serialize_for_text(spec))
    assert len(objects) == len(spec.shapes)
    assert {"shape", "colour", "centroid"} <= set(objects[0])


def test_plan_balances_yes_and_no_per_difficulty(spatial: SpatialPlugin) -> None:
    answers = []
    for group in spatial.dataset_plan("D-test", 30, 42):
        request = group.request
        if request.subtype != "containment" or request.role.value == "unanswerable":
            continue
        if request.role.value == "control":
            spec = spatial.sample_control_spec(request.seed)
        else:
            spec = spatial.sample_spec(
                request.subtype, request.difficulty, request.profile, request.seed)
        template = questions.build_containment(spec)
        answers.append((request.role.value, request.difficulty.value,
                        spatial.compute_answer(spec, template).value))
    assert set(yes_no_shares(answers).values()) == {0.5}


def test_groups_are_stored_with_questions_and_ground_truth(
    db_session: Session, spatial: SpatialPlugin
) -> None:
    plan = spatial.dataset_plan("D-test", 5, 42)
    for group in plan:
        rows = generate_group(db_session, spatial, "D-test", group)
        assert all(r.accepted for r in rows), [r.reject_reason for r in rows]
    build_dataset_questions(db_session, spatial, "D-test", 42)
    fill_ground_truth(db_session, spatial, "D-test")
    stored = db_session.scalars(select(db.Question)).all()
    assert len(stored) == db_session.query(db.Scene).count()
    assert all(q.answer_hash and q.text_twin for q in stored)


def test_staircase_level_passes_the_pipeline(db_session: Session, spatial: SpatialPlugin) -> None:
    request = SceneRequest(family=Family.SPATIAL, subtype="containment",
                           difficulty=Difficulty.MEDIUM, seed=seed_for_case(1, 0, "s"),
                           knobs={"containment_margin_px": 3}, role="staircase")
    row = validate_and_store_scene(db_session, spatial, "D-test", request, group_id="G-s")
    assert row.accepted, row.reject_reason


def test_module_boundaries() -> None:
    plugin = BACKEND / "vtf/plugins/spatial"
    assert not any("groundtruth" in n for n in _imports(plugin / "questions.py"))
    imported = _imports(plugin / "groundtruth.py")
    assert not any(
        word in n for n in imported for word in ("questions", "renderer", "fidelity", "evaluation"))


@pytest.mark.parametrize("raw", ['{"answer": "no"}', "No.", "yes, it is"])
def test_yes_or_no_to_an_unanswerable_question_is_a_wrong_answer(raw: str) -> None:
    graded = grade(raw, api_error=False, answer_format=AnswerFormat.NOT_ANSWERABLE,
                   options=None, expected="NOT_ANSWERABLE", tolerance=None)
    assert graded.status is ResponseStatus.COMPLETED
    assert graded.is_correct is False
