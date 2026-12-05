"""Spatial render-fidelity check (spec §5.1.7): segment by fill colour with OpenCV.

Each shape's visible fill is compared with the area and centroid expected from
the spec (2 px, 3%), unexplained pixels and wrong component counts are
rejected, and the containment relation is confirmed in pixels.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from vtf.core.schemas import FidelityItemError, FidelityReport, SpatialShape, SpatialSpec
from vtf.plugins.spatial import generator, geometry as geo
from vtf.plugins.spatial.renderer import OUTLINE_PX, degrade_image, draw, resolve_factors

CENTROID_TOLERANCE_PX = 2.0
AREA_TOLERANCE_PCT = 3.0
DEGRADE_TOLERANCE = 1.0  # mean grey-level difference
MIN_COMPONENT_PX = 25
STRAY_PX = 40  # pixels of a colour that no expected shape explains


def _expected_fills(shapes: list[SpatialShape]) -> list[Polygon | MultiPolygon]:
    """The visible fill of each shape: its inside, minus everything drawn above it."""
    outers = [geo.polygon(s) for s in shapes]
    fills = []
    for index, outer in enumerate(outers):
        fill = outer.buffer(-OUTLINE_PX, join_style="mitre")
        above = outers[index + 1:]
        fills.append(fill.difference(unary_union(above)) if above else fill)
    return fills


def _mask(pixels: np.ndarray, colour: str) -> np.ndarray:
    return np.all(pixels == np.array(geo.PALETTE[colour], dtype=np.uint8), axis=2)


def _region(shape: tuple[int, int], poly, grow: float) -> np.ndarray:
    grown = poly.buffer(grow)
    region = np.zeros(shape, dtype=np.uint8)
    for part in getattr(grown, "geoms", [grown]):
        points = np.round((np.array(part.exterior.coords) - 0.5) * 16).astype(np.int32)
        cv2.fillPoly(region, [points], 1, shift=4)
    return region.astype(bool)


def _contained_share(inner: np.ndarray, outer: np.ndarray) -> float:
    """Share of the inner fill that lies within the convex hull of the outer fill."""
    points = cv2.findNonZero(outer.astype(np.uint8))
    hull = np.zeros(inner.shape, dtype=np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull(points), 1)
    total = int(inner.sum())
    return float((inner & hull.astype(bool)).sum() / total) if total else 0.0


def _measure(spec: SpatialSpec, pixels: np.ndarray) -> FidelityReport:
    shapes = generator.drawn_shapes(spec)
    errors: list[FidelityItemError] = []
    notes: list[str] = []
    passed = True
    explained: dict[str, np.ndarray] = {}
    parts: dict[str, int] = {}
    found: dict[str, np.ndarray] = {}
    for shape, fill in zip(shapes, _expected_fills(shapes)):
        mask = _mask(pixels, shape.colour) & _region(pixels.shape[:2], fill, 1.5)
        found[shape.id] = mask
        explained[shape.colour] = explained.get(shape.colour, False) | mask
        parts[shape.colour] = parts.get(shape.colour, 0) + sum(
            p.area >= 2 * MIN_COMPONENT_PX for p in getattr(fill, "geoms", [fill]))
        rows, cols = np.nonzero(mask)
        if len(rows) == 0:
            passed = False
            errors.append(FidelityItemError(item=shape.id, metric="area_pct", expected=fill.area))
            continue
        area_error = abs(len(rows) - fill.area) / fill.area * 100
        centre = fill.centroid
        offset = float(np.hypot(cols.mean() + 0.5 - centre.x, rows.mean() + 0.5 - centre.y))
        errors.append(FidelityItemError(item=shape.id, metric="area_pct", expected=fill.area,
                                        measured=float(len(rows)), error=area_error))
        errors.append(FidelityItemError(item=shape.id, metric="centroid_px", expected=0.0,
                                        measured=offset, error=offset))
        passed &= area_error <= AREA_TOLERANCE_PCT and offset <= CENTROID_TOLERANCE_PX
    for colour in geo.PALETTE:
        mask = _mask(pixels, colour)
        stray = int((mask & ~explained.get(colour, np.zeros_like(mask))).sum())
        count, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        components = int((stats[1:count, cv2.CC_STAT_AREA] >= MIN_COMPONENT_PX).sum())
        if stray > STRAY_PX or components != parts.get(colour, 0):
            passed = False
            notes.append(f"{colour}: {components} regions, expected {parts.get(colour, 0)}; "
                         f"{stray} unexplained pixels")
    if spec.subtype == "containment" and found["t-inner"].any() and found["t-outer"].any():
        truth = geo.polygon(shapes[0]).contains(geo.polygon(shapes[1]))
        share = _contained_share(found["t-inner"], found["t-outer"])
        if (share >= 0.995) != truth:
            passed = False
            notes.append(f"pixel containment share {share:.3f} contradicts the geometry")
    return FidelityReport(
        passed=bool(passed), errors=errors, notes=notes,
        tolerance={"area_pct": AREA_TOLERANCE_PCT, "centroid_px": CENTROID_TOLERANCE_PX},
    )


def _pixels(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"))


def fidelity_check(spec: SpatialSpec, image_path: str | Path) -> FidelityReport:
    with Image.open(image_path) as opened:
        stored = opened.convert("RGB")
    if resolve_factors(spec)["degrade"] == "none":
        return _measure(spec, _pixels(stored))
    # A degraded image cannot be segmented exactly (D20): measure a clean
    # re-render, then require the stored image to be that render degraded.
    clean = draw(spec)
    report = _measure(spec, _pixels(clean))
    expected = _pixels(degrade_image(clean)).astype(float)
    if stored.size != clean.size:
        difference = 255.0
    else:
        difference = float(np.abs(_pixels(stored).astype(float) - expected).mean())
    if difference > DEGRADE_TOLERANCE:
        return report.model_copy(update={"passed": False, "notes": [
            *report.notes, f"stored image differs from the degraded re-render by {difference:.2f}"]})
    return report
