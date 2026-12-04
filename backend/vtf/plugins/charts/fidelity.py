"""Render-fidelity check: read the values back out of a chart image (spec §5.1.7).

Elements are found by colour segmentation with OpenCV and converted to values
with the axis calibration, then compared with the source spec.

The factors of the image being checked must be in `spec.factors`. Behaviour:

| Factor | How the image is checked |
|---|---|
| none (clean render) | extraction on the image |
| `value_labels`, `gridlines` | extraction on the image |
| `baseline=truncated` | extraction on the image, with the truncated limits |
| `color_similarity=similar` | extraction on the image, with the similar palette |
| `degrade=downscale_jpeg` | pixels are too damaged to measure: extraction runs on an undegraded re-render of the spec, and the image must equal that render after degrading |

Category and value-label text is not read back (no OCR).
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from vtf.core.schemas import AxisCalibration, ChartSpec, FidelityItemError, FidelityReport
from vtf.plugins.charts import renderer

VALUE_TOLERANCE = 0.015  # fraction of the axis span
PIE_TOLERANCE_PP = 1.5  # percentage points
KNOB_MIN_SEPARATION_PX = 2.0
DEGRADE_MAX_MEAN_DIFF = 1.0  # grey levels, averaged over the image
_COLOUR_DISTANCE = 25.0  # RGB; palette colours are more than 40 apart
_MIN_PIE_PIXELS = 50
_MARKER_KERNEL_PX = 7  # wider than a line (about 3 px), narrower than a marker (10 px)
_MARKER_MARGIN_PX = 8  # markers on the plot edge reach just outside it


def load_rgb(image_path: str | Path) -> np.ndarray:
    with Image.open(image_path) as image:
        return np.asarray(image.convert("RGB"))


def colour_mask(pixels: np.ndarray, colour: str) -> np.ndarray:
    target = np.array([int(colour[i : i + 2], 16) for i in (1, 3, 5)], dtype=float)
    distance = np.linalg.norm(pixels.astype(float) - target, axis=2)
    return (distance <= _COLOUR_DISTANCE).astype(np.uint8)


def calibrate(spec: ChartSpec) -> AxisCalibration:
    """Calibration for the render of `spec` (layout is determined by the spec)."""
    return renderer.calibration_of(renderer.build_figure(spec))


def x_to_pixel(cal: AxisCalibration, x: float) -> float:
    return cal.left + (x - cal.x_lower) / (cal.x_upper - cal.x_lower) * (cal.right - cal.left)


def y_to_pixel(cal: AxisCalibration, value: float) -> float:
    fraction = (value - cal.y_lower) / (cal.y_upper - cal.y_lower)
    return cal.bottom - fraction * (cal.bottom - cal.top)


def pixel_to_value(cal: AxisCalibration, row: float) -> float:
    fraction = (cal.bottom - row) / (cal.bottom - cal.top)
    return cal.y_lower + fraction * (cal.y_upper - cal.y_lower)


def _plot_area(mask: np.ndarray, cal: AxisCalibration, margin: int = 0) -> np.ndarray:
    """Blank everything outside the plot area (this removes legend swatches)."""
    out = np.zeros_like(mask)
    top, bottom = max(int(cal.top) - margin, 0), int(np.ceil(cal.bottom)) + margin
    left, right = max(int(cal.left) - margin, 0), int(np.ceil(cal.right)) + margin
    out[top:bottom, left:right] = mask[top:bottom, left:right]
    return out


def _components(mask: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """(stats, centroid) of every connected region of the mask."""
    count, _, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return [(stats[i], centroids[i]) for i in range(1, count)]


def _item(
    name: str, metric: str, expected: float, measured: float | None
) -> FidelityItemError:
    error = None if measured is None else abs(measured - expected)
    return FidelityItemError(
        item=name, metric=metric, expected=expected, measured=measured, error=error
    )


def _report(
    items: list[FidelityItemError], tolerance: dict[str, float], problems: list[str]
) -> FidelityReport:
    within = all(i.error is not None and i.error <= tolerance[i.metric] for i in items)
    return FidelityReport(
        passed=within and not problems, errors=items, tolerance=tolerance, notes=problems
    )


# --- Bars ------------------------------------------------------------------


def detect_bars(
    spec: ChartSpec, pixels: np.ndarray, cal: AxisCalibration
) -> tuple[dict[tuple[int, int], tuple[int, int]], list[str]]:
    """Find bars by series colour: (series, category) -> (top row, row past bottom)."""
    factors = renderer.resolve_factors(spec)
    palette = renderer._palette(factors)
    count = len(spec.series)
    width = 0.8 / count if count > 1 else 0.7
    width_px = x_to_pixel(cal, width) - x_to_pixel(cal, 0)
    found: dict[tuple[int, int], tuple[int, int]] = {}
    problems: list[str] = []
    for k, name in enumerate(spec.series):
        offset = (k - (count - 1) / 2) * width
        slots = [x_to_pixel(cal, i + offset) for i in range(len(spec.categories))]
        for stats, centroid in _components(_plot_area(colour_mask(pixels, palette[k]), cal)):
            _, top, comp_width, height, _ = (int(v) for v in stats)
            if comp_width < 0.5 * width_px:
                continue  # anti-aliasing slivers
            index = int(np.argmin([abs(centroid[0] - s) for s in slots]))
            misplaced = abs(centroid[0] - slots[index]) > 0.25 * width_px
            if misplaced or comp_width > 1.25 * width_px or (k, index) in found:
                problems.append(
                    f"unexpected {name} region at x={centroid[0]:.0f}, width {comp_width}"
                )
                continue
            found[(k, index)] = (top, top + height)
    return found, problems


def _check_bars(spec: ChartSpec, pixels: np.ndarray, cal: AxisCalibration) -> FidelityReport:
    found, problems = detect_bars(spec, pixels, cal)
    tolerance = VALUE_TOLERANCE * (cal.y_upper - cal.y_lower)
    base = max(cal.y_lower, 0.0)  # bars start at zero, or at a truncated axis
    base_row = y_to_pixel(cal, base)
    items: list[FidelityItemError] = []
    for k, (name, values) in enumerate(spec.series.items()):
        for i, (category, value) in enumerate(zip(spec.categories, values)):
            label = f"{name}/{category}"
            if (k, i) not in found:
                # A bar too short to see is fine only if its value is within tolerance.
                items.append(_item(label, "value", value, base))
                continue
            top, bottom = found[(k, i)]
            negative = (top + bottom) / 2 > base_row
            tip, foot = (bottom, top) if negative else (top, bottom)
            items.append(_item(label, "value", value, pixel_to_value(cal, tip)))
            items.append(_item(f"{label} base", "value", base, pixel_to_value(cal, foot)))
    return _report(items, {"value": tolerance}, problems)


# --- Lines -----------------------------------------------------------------


def detect_markers(
    spec: ChartSpec, pixels: np.ndarray, cal: AxisCalibration
) -> tuple[dict[tuple[int, int], float], list[str]]:
    """Find line vertices by series colour: (series, category) -> marker centre row."""
    palette = renderer._palette(renderer.resolve_factors(spec))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (_MARKER_KERNEL_PX,) * 2)
    slots = [x_to_pixel(cal, i) for i in range(len(spec.categories))]
    found: dict[tuple[int, int], float] = {}
    problems: list[str] = []
    for k, name in enumerate(spec.series):
        mask = _plot_area(colour_mask(pixels, palette[k]), cal, _MARKER_MARGIN_PX)
        blobs = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)  # erases the lines
        best: dict[int, int] = {}
        for stats, centroid in _components(blobs):
            area = int(stats[cv2.CC_STAT_AREA])
            index = int(np.argmin([abs(centroid[0] - s) for s in slots]))
            if abs(centroid[0] - slots[index]) > _MARKER_KERNEL_PX:
                problems.append(f"unexpected {name} marker at x={centroid[0]:.0f}")
            elif area > best.get(index, 0):
                best[index] = area
                found[(k, index)] = float(centroid[1]) + 0.5  # pixel index -> centre
    return found, problems


def _check_line(spec: ChartSpec, pixels: np.ndarray, cal: AxisCalibration) -> FidelityReport:
    found, problems = detect_markers(spec, pixels, cal)
    items: list[FidelityItemError] = []
    for k, (name, values) in enumerate(spec.series.items()):
        for i, (category, value) in enumerate(zip(spec.categories, values)):
            row = found.get((k, i))
            measured = None if row is None else pixel_to_value(cal, row)
            items.append(_item(f"{name}/{category}", "value", value, measured))
    tolerance = VALUE_TOLERANCE * (cal.y_upper - cal.y_lower)
    return _report(items, {"value": tolerance}, problems)


# --- Pie -------------------------------------------------------------------


def _check_pie(spec: ChartSpec, pixels: np.ndarray) -> FidelityReport:
    values = next(iter(spec.series.values()))
    areas = [int(colour_mask(pixels, c).sum()) for c in renderer.PIE_PALETTE]
    used, unused = areas[: len(values)], areas[len(values) :]
    problems = [
        f"unexpected wedge colour {renderer.PIE_PALETTE[len(values) + i]}"
        for i, area in enumerate(unused)
        if area > _MIN_PIE_PIXELS
    ]
    total = sum(used)
    items = [
        _item(
            category,
            "share_pp",
            100 * value / sum(values),
            None if total == 0 else 100 * area / total,
        )
        for category, value, area in zip(spec.categories, values, used)
    ]
    return _report(items, {"share_pp": PIE_TOLERANCE_PP}, problems)


# --- Entry points ----------------------------------------------------------


def extract_and_compare(spec: ChartSpec, pixels: np.ndarray) -> FidelityReport:
    """Measure an undegraded image and compare it with the spec."""
    expected_size = (renderer.HEIGHT_PX, renderer.WIDTH_PX)
    if pixels.shape[:2] != expected_size:
        return FidelityReport(
            passed=False, notes=[f"image is {pixels.shape[1]}x{pixels.shape[0]} pixels"]
        )
    if spec.subtype == "pie":
        return _check_pie(spec, pixels)
    cal = calibrate(spec)
    check = _check_line if spec.subtype == "line" else _check_bars
    return check(spec, pixels, cal)


def fidelity_check(spec: ChartSpec, image_path: str | Path) -> FidelityReport:
    """Check the image at `image_path` against `spec` (see the table above)."""
    pixels = load_rgb(image_path)
    if renderer.resolve_factors(spec)["degrade"] == "none":
        return extract_and_compare(spec, pixels)

    clean = renderer.figure_to_image(renderer.build_figure(spec))
    report = extract_and_compare(spec, np.asarray(clean))
    expected = np.asarray(renderer.degrade_image(clean), dtype=float)
    notes = [*report.notes, "degrade: values measured on an undegraded re-render"]
    matches = pixels.shape == expected.shape
    if matches:
        matches = float(np.abs(pixels - expected).mean()) <= DEGRADE_MAX_MEAN_DIFF
    if not matches:
        notes.append("image does not match the degraded render of this spec")
    return report.model_copy(update={"passed": report.passed and matches, "notes": notes})


def same_data(base: ChartSpec, variant: ChartSpec) -> bool:
    """True if two specs differ in nothing but their factors."""
    return base.model_dump(exclude={"factors"}) == variant.model_dump(exclude={"factors"})


def knob_resolution_check(spec: ChartSpec, image_path: str | Path) -> FidelityReport:
    """Staircase scenes: the two tallest bars must differ by at least 2 rendered px."""
    if spec.subtype != "bar":
        raise ValueError("the resolution check applies to bar knobs")
    found, problems = detect_bars(spec, load_rgb(image_path), calibrate(spec))
    values = next(iter(spec.series.values()))
    first, second = (int(i) for i in np.argsort(values)[::-1][:2])
    separation = 0.0
    if (0, first) in found and (0, second) in found:
        separation = float(found[(0, second)][0] - found[(0, first)][0])
    else:
        problems.append("the two tallest bars were not both detected")
    if separation < KNOB_MIN_SEPARATION_PX:
        problems.append(
            f"top-two separation of {separation:.0f} px is below render resolution"
        )
    return FidelityReport(
        passed=not problems,
        tolerance={"min_separation_px": KNOB_MIN_SEPARATION_PX},
        notes=problems,
    )
