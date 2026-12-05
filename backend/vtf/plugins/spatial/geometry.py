"""Shape primitives shared by the spatial plug-in: palette, polygons, placement."""

from __future__ import annotations

import math

import numpy as np
from shapely.geometry import Point, Polygon

from vtf.core.schemas import SpatialShape

CANVAS = 640
EDGE_MARGIN = 6  # px between any shape and the canvas border
MIN_GAP = 10  # px between shapes that must not touch
CIRCLE_SEGMENTS = 64  # per quarter circle
KINDS: tuple[str, ...] = ("circle", "rectangle", "triangle")

PALETTE: dict[str, tuple[int, int, int]] = {
    "red": (220, 38, 38),
    "orange": (249, 140, 20),
    "pink": (244, 114, 182),
    "blue": (37, 78, 219),
    "cyan": (34, 200, 220),
    "purple": (126, 52, 196),
    "green": (34, 160, 60),
    "yellow": (250, 214, 20),
    "brown": (130, 82, 42),
    "grey": (130, 130, 134),
}
ADJACENT: dict[str, tuple[str, ...]] = {
    "red": ("orange", "pink", "brown"),
    "orange": ("red", "yellow", "brown"),
    "pink": ("red", "purple", "orange"),
    "blue": ("cyan", "purple", "grey"),
    "cyan": ("blue", "green", "grey"),
    "purple": ("blue", "pink", "red"),
    "green": ("cyan", "yellow", "blue"),
    "yellow": ("orange", "green", "brown"),
    "brown": ("orange", "red", "yellow"),
    "grey": ("blue", "cyan", "purple"),
}
WIDE_HUES: tuple[str, ...] = ("red", "blue", "green", "yellow", "grey")
NEAR_HUES: tuple[str, ...] = ("red", "orange", "pink")


def _centred(points: list[tuple[float, float]], cx: float, cy: float) -> list[tuple[float, float]]:
    centre = Polygon(points).centroid
    return [(round(x - centre.x + cx, 3), round(y - centre.y + cy, 3)) for x, y in points]


def make_shape(
    shape_id: str, kind: str, colour: str, cx: float, cy: float, width: float, height: float
) -> SpatialShape:
    """A circle of diameter `width`, an axis-aligned rectangle or an upright triangle."""
    cx, cy = round(float(cx), 3), round(float(cy), 3)
    if kind == "circle":
        return SpatialShape(id=shape_id, shape=kind, colour=colour, cx=cx, cy=cy,
                            size=round(float(width), 3))
    if kind == "rectangle":
        points = [(0, 0), (width, 0), (width, height), (0, height)]
    else:
        points = [(width / 2, 0), (width, height), (0, height)]
    return SpatialShape(id=shape_id, shape=kind, colour=colour, cx=cx, cy=cy,
                        vertices=_centred(points, cx, cy))


def moved(shape: SpatialShape, cx: float, cy: float) -> SpatialShape:
    cx, cy = round(float(cx), 3), round(float(cy), 3)
    vertices = None
    if shape.vertices is not None:
        vertices = [(round(x + cx - shape.cx, 3), round(y + cy - shape.cy, 3))
                    for x, y in shape.vertices]
    return shape.model_copy(update={"cx": cx, "cy": cy, "vertices": vertices})


def polygon(shape: SpatialShape) -> Polygon:
    if shape.shape == "circle":
        return Point(shape.cx, shape.cy).buffer(shape.size / 2, quad_segs=CIRCLE_SEGMENTS)
    return Polygon(shape.vertices)


def inside_canvas(poly: Polygon, width: int = CANVAS, height: int = CANVAS) -> bool:
    left, top, right, bottom = poly.bounds
    return (left >= EDGE_MARGIN and top >= EDGE_MARGIN
            and right <= width - EDGE_MARGIN and bottom <= height - EDGE_MARGIN)


def clearance(inner: Polygon, outer: Polygon) -> float:
    """Boundary clearance of a contained shape; 0 if it is not contained."""
    return inner.exterior.distance(outer.exterior) if outer.contains(inner) else 0.0


def protrusion(inner: Polygon, outer: Polygon) -> float:
    """How far the furthest point of `inner` sticks out of `outer`."""
    return max(outer.distance(Point(p)) for p in inner.exterior.coords)


def place(
    rng: np.random.Generator,
    shape: SpatialShape,
    taken: list[Polygon],
    gap: float = MIN_GAP,
    tries: int = 400,
) -> SpatialShape | None:
    """`shape` moved to a random free spot at least `gap` px from every taken polygon."""
    left, top, right, bottom = polygon(shape).bounds
    reach_l, reach_r = shape.cx - left, right - shape.cx
    reach_t, reach_b = shape.cy - top, bottom - shape.cy
    for _ in range(tries):
        cx = rng.uniform(EDGE_MARGIN + reach_l, CANVAS - EDGE_MARGIN - reach_r)
        cy = rng.uniform(EDGE_MARGIN + reach_t, CANVAS - EDGE_MARGIN - reach_b)
        candidate = moved(shape, math.floor(cx), math.floor(cy))
        poly = polygon(candidate)
        if inside_canvas(poly) and all(poly.distance(other) >= gap for other in taken):
            return candidate
    return None
