"""M2 hook for spatial scenes: what to ask. Never computes the answer."""

from __future__ import annotations

from vtf.core.schemas import AnswerFormat, QuestionRole, QuestionTemplate, SpatialShape, SpatialSpec
from vtf.core.seeding import derive_seed, make_rng
from vtf.plugins.spatial.generator import spec_seed

QUESTION_TYPES: dict[str, tuple[str, ...]] = {
    "containment": ("containment",),
    "count_shape": ("count_shape",),
}
_PLURALS = {"circle": "circles", "rectangle": "rectangles", "triangle": "triangles"}


def _name(shape: SpatialShape) -> str:
    return f"{shape.colour} {shape.shape}"


def _shapes(spec: SpatialSpec) -> dict[str, SpatialShape]:
    return {s.id: s for s in spec.shapes}


def build_containment(spec: SpatialSpec) -> QuestionTemplate | None:
    if spec.subtype != "containment":
        return None
    shapes = _shapes(spec)
    inner, outer = shapes["t-inner"], shapes["t-outer"]
    return QuestionTemplate(
        question_type="containment",
        question=f"Is the {_name(inner)} completely inside the {_name(outer)}?",
        answer_format=AnswerFormat.YES_NO,
        options=["yes", "no"],
        referents=[inner.id, outer.id],
        params={"inner": inner.id, "outer": outer.id},
    )


def build_count(spec: SpatialSpec) -> QuestionTemplate | None:
    if spec.subtype != "count_shape":
        return None
    kind = next(s.shape for s in spec.shapes if s.id.startswith("t"))
    return QuestionTemplate(
        question_type="count_shape",
        question=f"How many {_PLURALS[kind]} are in the image?",
        answer_format=AnswerFormat.INTEGER,
        referents=[kind],
        params={"shape": kind},
    )


def build_control(spec: SpatialSpec) -> QuestionTemplate | None:
    template = build_containment(spec)
    if template is None:
        return None
    return template.model_copy(update={
        "question_type": "control",
        "params": {**template.params, "template": "containment"},
        "role": QuestionRole.CONTROL,
    })


def build_unanswerable(spec: SpatialSpec) -> QuestionTemplate | None:
    """Ask about a shape that cannot be in the image: no scene has hexagons."""
    if spec.subtype != "containment":
        return None
    rng = make_rng(derive_seed(spec_seed(spec), "unanswerable"))
    outer = _shapes(spec)["t-outer"]
    used = sorted({s.colour for s in spec.shapes})
    colour = used[int(rng.integers(len(used)))]
    return QuestionTemplate(
        question_type="unanswerable",
        question=f"Is the {colour} hexagon completely inside the {_name(outer)}?",
        answer_format=AnswerFormat.NOT_ANSWERABLE,
        referents=[outer.id],
        params={"absent": f"{colour} hexagon", "outer": outer.id, "template": "containment"},
        role=QuestionRole.UNANSWERABLE,
    )


BUILDERS = {
    "containment": build_containment,
    "count_shape": build_count,
    "control": build_control,
    "unanswerable": build_unanswerable,
}


def build_question(spec: SpatialSpec, question_type: str) -> QuestionTemplate | None:
    return BUILDERS[question_type](spec)


def question_templates(spec: SpatialSpec) -> list[QuestionTemplate]:
    built = (build_question(spec, t) for t in QUESTION_TYPES[spec.subtype])
    return [t for t in built if t is not None]
