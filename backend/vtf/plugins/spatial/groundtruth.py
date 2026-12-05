"""M3 hook for spatial scenes: Shapely geometry over the spec only (spec §5.3)."""

from __future__ import annotations

import json

from shapely.geometry import Point, Polygon

from vtf.core.schemas import Answer, QuestionTemplate, SpatialShape, SpatialSpec

NOT_ANSWERABLE = "NOT_ANSWERABLE"


def _geometry(shape: SpatialShape) -> Polygon:
    if shape.shape == "circle":
        return Point(shape.cx, shape.cy).buffer(shape.size / 2, quad_segs=64)
    return Polygon(shape.vertices)


def compute_answer(spec: SpatialSpec, q: QuestionTemplate) -> Answer:
    shapes = {s.id: s for s in spec.shapes}
    if q.question_type == "unanswerable":
        if any(f"{s.colour} {s.shape}" == q.params.get("absent") for s in spec.shapes):
            raise ValueError("an unanswerable question names a shape in the scene")
        return Answer(value=NOT_ANSWERABLE)
    kind = str(q.params.get("template", q.question_type))
    if kind == "containment":
        inner = _geometry(shapes[str(q.params["inner"])])
        outer = _geometry(shapes[str(q.params["outer"])])
        return Answer(value="yes" if outer.contains(inner) else "no")
    if kind == "count_shape":
        return Answer(value=sum(s.shape == q.params["shape"] for s in spec.shapes))
    raise ValueError(f"unknown spatial question type {q.question_type!r}")


def serialize_for_text(spec: SpatialSpec) -> str:
    """The text-twin: a JSON object list (shape, colour, centroid, size or vertices)."""
    objects = []
    for shape in spec.shapes:
        item: dict = {"shape": shape.shape, "colour": shape.colour,
                      "centroid": [round(shape.cx, 1), round(shape.cy, 1)]}
        if shape.shape == "circle":
            item["diameter"] = round(shape.size, 1)
        else:
            item["vertices"] = [[round(x, 1), round(y, 1)] for x, y in shape.vertices]
        objects.append(item)
    return json.dumps(objects)
