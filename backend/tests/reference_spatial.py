"""A second, deliberately simple implementation of the spatial answers (spec §5.3).

Plain Python only: no Shapely, and nothing from vtf.plugins.spatial.
"""

from __future__ import annotations

import math


def _edges(points: list) -> list:
    return list(zip(points, points[1:] + points[:1]))


def _in_polygon(x: float, y: float, points: list) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in _edges(points):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _segment_distance(x: float, y: float, a: tuple, b: tuple) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)


def _contains(outer: dict, inner: dict) -> bool:
    """Every shape here is convex, so checking corners (or the circle) is enough."""
    if inner["shape"] == "circle":
        x, y, r = inner["cx"], inner["cy"], inner["size"] / 2
        if outer["shape"] == "circle":
            return math.hypot(x - outer["cx"], y - outer["cy"]) + r <= outer["size"] / 2
        corners = [tuple(p) for p in outer["vertices"]]
        return _in_polygon(x, y, corners) and all(
            _segment_distance(x, y, a, b) >= r for a, b in _edges(corners))
    if outer["shape"] == "circle":
        return all(math.hypot(x - outer["cx"], y - outer["cy"]) <= outer["size"] / 2
                   for x, y in inner["vertices"])
    corners = [tuple(p) for p in outer["vertices"]]
    return all(_in_polygon(x, y, corners) for x, y in inner["vertices"])


def reference_spatial_answer(spec: dict, question_type: str, params: dict) -> object:
    if question_type == "unanswerable":
        return "NOT_ANSWERABLE"
    kind = params.get("template", question_type)
    if kind == "containment":
        shapes = {s["id"]: s for s in spec["shapes"]}
        return "yes" if _contains(shapes[params["outer"]], shapes[params["inner"]]) else "no"
    if kind == "count_shape":
        total = 0
        for shape in spec["shapes"]:
            if shape["shape"] == params["shape"]:
                total += 1
        return total
    raise ValueError(kind)
