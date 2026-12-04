"""Matplotlib chart rendering with minimal-pair visual factors (spec §5.1.3).

Figures are built without pyplot (no global state) on a fixed canvas and a fixed
plot area. Images are re-encoded through Pillow, so no metadata survives, and
are named by the SHA-256 of their bytes (spec §5.1.8).
"""

from __future__ import annotations

import hashlib
import io
import math
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patheffects import withStroke
from matplotlib.text import Text
from PIL import Image

from vtf.core import config
from vtf.core.schemas import AxisCalibration, ChartSpec, RenderedImage

WIDTH_PX = 800
HEIGHT_PX = 600
DPI = 100

_PLOT_AREA = (0.12, 0.19, 0.85, 0.66)  # left, bottom, width, height
_PIE_AREA = (0.20, 0.08, 0.60, 0.76)
ROTATE_FROM_CATEGORIES = 11
_RC = {"font.family": "DejaVu Sans", "font.size": 10, "text.usetex": False}

# --- Factors ---------------------------------------------------------------

# factor -> levels; the first level is the default (clean) one.
FACTORS: dict[str, tuple[str, ...]] = {
    "value_labels": ("shown", "hidden"),
    "gridlines": ("on", "off"),
    "baseline": ("zero", "truncated"),
    "color_similarity": ("distinct", "similar"),
    "degrade": ("none", "downscale_jpeg"),
}
FACTOR_SUBTYPES: dict[str, tuple[str, ...]] = {
    "value_labels": ("bar", "grouped_bar", "line"),
    "gridlines": ("bar", "grouped_bar", "line"),
    "baseline": ("bar", "grouped_bar", "line"),
    "color_similarity": ("grouped_bar", "line"),
    "degrade": ("bar", "grouped_bar", "line", "pie"),
}
# Style keys are not minimal-pair factors: they fix how one kind of scene looks.
_STYLE_KEYS: dict[str, tuple[str, ...]] = {
    "donut": ("off", "on"),
    "text_size": ("normal", "large"),  # large text is for control scenes
}
_STYLE_SUBTYPES: dict[str, tuple[str, ...]] = {"donut": ("pie",), "text_size": ("bar",)}
_LARGE_TEXT_SCALE = 1.8

# Both palettes are indexed by series.
DISTINCT_PALETTE: tuple[str, ...] = ("#1f77b4", "#ff7f0e", "#2ca02c", "#d62728")
SIMILAR_PALETTE: tuple[str, ...] = ("#0b3d91", "#2563c4", "#4a8fe0", "#86bdf2")
PIE_PALETTE: tuple[str, ...] = (
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728",
    "#9467bd", "#8c564b", "#e377c2", "#bcbd22",
)  # fmt: skip

DEGRADE_SCALE = 0.5
DEGRADE_JPEG_QUALITY = 30


def resolve_factors(spec: ChartSpec, factors: dict[str, str] | None = None) -> dict[str, str]:
    """Merge defaults, `spec.factors` and `factors`; reject anything inapplicable."""
    resolved = {name: levels[0] for name, levels in FACTORS.items()}
    resolved.update({name: levels[0] for name, levels in _STYLE_KEYS.items()})
    for name, level in {**spec.factors, **(factors or {})}.items():
        levels = FACTORS.get(name) or _STYLE_KEYS.get(name)
        if levels is None:
            raise ValueError(f"unknown factor {name!r}")
        if level not in levels:
            raise ValueError(f"unknown level {level!r} for factor {name!r}")
        subtypes = FACTOR_SUBTYPES.get(name) or _STYLE_SUBTYPES[name]
        if spec.subtype not in subtypes and level != levels[0]:
            raise ValueError(f"factor {name!r} does not apply to {spec.subtype} charts")
        resolved[name] = level
    return resolved


def truncated_lower(spec: ChartSpec) -> float | None:
    """Lower y bound for a truncated axis, or None if the data cannot be truncated."""
    values = [v for series in spec.series.values() for v in series]
    low, high = min(values), max(values)
    if low < 2:
        return None
    margin = min(0.15 * (high - low) + 1, 0.5 * low)
    lower = float(math.floor(low - margin))
    return lower if lower > 0 else None


def _y_limits(spec: ChartSpec, factors: dict[str, str]) -> tuple[float, float]:
    if spec.y_min is None or spec.y_max is None:
        raise ValueError("chart specs with axes need y_min and y_max")
    if factors["baseline"] == "zero":
        return spec.y_min, spec.y_max
    lower = truncated_lower(spec)
    if lower is None:
        raise ValueError("the axis cannot be truncated for data reaching zero")
    return lower, spec.y_max


def _format_value(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def _palette(factors: dict[str, str]) -> tuple[str, ...]:
    return SIMILAR_PALETTE if factors["color_similarity"] == "similar" else DISTINCT_PALETTE


# --- Figure construction ---------------------------------------------------


def _text_scale(factors: dict[str, str]) -> float:
    return _LARGE_TEXT_SCALE if factors["text_size"] == "large" else 1.0


def _new_figure(
    spec: ChartSpec, area: tuple[float, ...], scale: float = 1.0
) -> tuple[Figure, Axes]:
    figure = Figure(figsize=(WIDTH_PX / DPI, HEIGHT_PX / DPI), dpi=DPI, facecolor="white")
    FigureCanvasAgg(figure)
    axes = figure.add_axes(area)
    figure.suptitle(spec.title, y=0.975, fontsize=14 * scale)
    return figure, axes


def _style_axes(figure: Figure, axes: Axes, spec: ChartSpec, factors: dict[str, str]) -> None:
    count = len(spec.categories)
    rotate = count >= ROTATE_FROM_CATEGORIES
    scale = _text_scale(factors)
    axes.set_xticks(
        range(count),
        spec.categories,
        rotation=45 if rotate else 0,
        ha="right" if rotate else "center",
        rotation_mode="anchor" if rotate else None,
        fontsize=9 * scale,
    )
    axes.tick_params(axis="y", labelsize=10 * scale)
    axes.set_ylim(*_y_limits(spec, factors))
    axes.set_xlabel(spec.x_label, fontsize=10 * scale)
    axes.set_ylabel(spec.y_label, fontsize=10 * scale)
    axes.set_axisbelow(True)
    if factors["gridlines"] == "on":
        axes.grid(axis="y", color="#c8c8c8", linewidth=0.8)
    axes.spines[["top", "right"]].set_visible(False)
    if len(spec.series) > 1:
        figure.legend(
            *axes.get_legend_handles_labels(),
            loc="upper center",
            bbox_to_anchor=(0.5, 0.925),
            ncols=len(spec.series),
            frameon=False,
        )


def _draw_bars(spec: ChartSpec, factors: dict[str, str]) -> Figure:
    scale = _text_scale(factors)
    figure, axes = _new_figure(spec, _PLOT_AREA, scale)
    palette = _palette(factors)
    positions = np.arange(len(spec.categories))
    count = len(spec.series)
    width = 0.8 / count if count > 1 else 0.7
    total_bars = count * len(spec.categories)
    bottom, _ = _y_limits(spec, factors)
    for k, (name, values) in enumerate(spec.series.items()):
        # Bars are drawn from the axis bottom when truncated, from zero otherwise.
        base = bottom if factors["baseline"] == "truncated" else 0.0
        bars = axes.bar(
            positions + (k - (count - 1) / 2) * width,
            [v - base for v in values],
            width=width,
            bottom=base,
            color=palette[k],
            linewidth=0,
            label=name,
        )
        if factors["value_labels"] == "shown":
            axes.bar_label(
                bars,
                labels=[_format_value(v) for v in values],
                padding=2,
                fontsize=(8 if total_bars > 12 else 10) * scale,
                rotation=90 if count > 1 and total_bars > 12 else 0,
            )
    if any(v < 0 for values in spec.series.values() for v in values):
        axes.axhline(0, color="black", linewidth=0.8)
    _style_axes(figure, axes, spec, factors)
    return figure


def render_bar(spec: ChartSpec, factors: dict[str, str] | None = None) -> Figure:
    if spec.subtype != "bar":
        raise ValueError("render_bar needs a bar spec")
    with matplotlib.rc_context(_RC):
        return _draw_bars(spec, resolve_factors(spec, factors))


def render_grouped_bar(spec: ChartSpec, factors: dict[str, str] | None = None) -> Figure:
    if spec.subtype != "grouped_bar":
        raise ValueError("render_grouped_bar needs a grouped_bar spec")
    with matplotlib.rc_context(_RC):
        return _draw_bars(spec, resolve_factors(spec, factors))


def render_line(spec: ChartSpec, factors: dict[str, str] | None = None) -> Figure:
    if spec.subtype != "line":
        raise ValueError("render_line needs a line spec")
    resolved = resolve_factors(spec, factors)
    with matplotlib.rc_context(_RC):
        figure, axes = _new_figure(spec, _PLOT_AREA)
        palette = _palette(resolved)
        positions = np.arange(len(spec.categories))
        for k, (name, values) in enumerate(spec.series.items()):
            axes.plot(
                positions,
                values,
                color=palette[k],
                linewidth=2,
                marker="o",
                markersize=7,
                clip_on=False,  # a marker on the axis edge (a zero value) stays whole
                zorder=3,  # above the axis lines
                label=name,
            )
            if resolved["value_labels"] == "shown":
                for x, value in zip(positions, values):
                    axes.annotate(
                        _format_value(value),
                        (x, value),
                        xytext=(0, 7),
                        textcoords="offset points",
                        ha="center",
                        va="bottom",
                        fontsize=8,
                        # A white halo keeps labels legible where a line crosses them.
                        path_effects=[withStroke(linewidth=3, foreground="white")],
                        zorder=4,
                    )
        axes.set_xlim(-0.5, len(spec.categories) - 0.5)
        _style_axes(figure, axes, spec, resolved)
        return figure


def render_pie(spec: ChartSpec, factors: dict[str, str] | None = None) -> Figure:
    """Pie or donut with category names beside the wedges and no percentages."""
    if spec.subtype != "pie":
        raise ValueError("render_pie needs a pie spec")
    resolved = resolve_factors(spec, factors)
    with matplotlib.rc_context(_RC):
        figure, axes = _new_figure(spec, _PIE_AREA)
        wedge: dict[str, object] = {"edgecolor": "white", "linewidth": 2}
        if resolved["donut"] == "on":
            wedge["width"] = 0.45
        axes.pie(
            next(iter(spec.series.values())),
            labels=spec.categories,
            colors=PIE_PALETTE[: len(spec.categories)],
            startangle=90,
            counterclock=False,
            wedgeprops=wedge,
            textprops={"fontsize": 11},
        )
        axes.set_aspect("equal")
        return figure


_BUILDERS = {
    "bar": render_bar,
    "grouped_bar": render_grouped_bar,
    "line": render_line,
    "pie": render_pie,
}


def build_figure(spec: ChartSpec, factors: dict[str, str] | None = None) -> Figure:
    return _BUILDERS[spec.subtype](spec, factors)


# --- Readability -----------------------------------------------------------


def check_readability(figure: Figure) -> list[str]:
    """List text that is clipped by the canvas, or x labels that run together."""
    with matplotlib.rc_context(_RC):
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        issues: list[str] = []
        for text in figure.findobj(Text):
            if not (text.get_visible() and text.get_text().strip()):
                continue
            box = text.get_window_extent(renderer)
            if (
                box.x0 < -0.5
                or box.y0 < -0.5
                or box.x1 > figure.bbox.width + 0.5
                or box.y1 > figure.bbox.height + 0.5
            ):
                issues.append(f"clipped text: {text.get_text()!r}")
        for axes in figure.axes:
            if not axes.axison:
                continue
            labels = [t for t in axes.get_xticklabels() if t.get_text()]
            if any(t.get_rotation() for t in labels):
                continue  # axis-aligned boxes of slanted text overlap harmlessly
            boxes = [t.get_window_extent(renderer) for t in labels]
            for k in range(len(boxes) - 1):
                if boxes[k].x1 > boxes[k + 1].x0:
                    issues.append(
                        f"overlapping x labels: {labels[k].get_text()!r} and "
                        f"{labels[k + 1].get_text()!r}"
                    )
    return issues


# --- Output ----------------------------------------------------------------


def figure_to_image(figure: Figure) -> Image.Image:
    with matplotlib.rc_context(_RC):
        figure.canvas.draw()
        pixels = np.asarray(figure.canvas.buffer_rgba())
    return Image.fromarray(pixels[..., :3].copy())


def degrade_image(image: Image.Image) -> Image.Image:
    """Downscale, JPEG-compress and scale back to the original canvas size."""
    small = image.resize(
        (round(image.width * DEGRADE_SCALE), round(image.height * DEGRADE_SCALE)),
        Image.Resampling.BILINEAR,
    )
    buffer = io.BytesIO()
    small.save(buffer, format="JPEG", quality=DEGRADE_JPEG_QUALITY)
    buffer.seek(0)
    with Image.open(buffer) as compressed:
        return compressed.convert("RGB").resize(image.size, Image.Resampling.BILINEAR)


def calibration_of(figure: Figure) -> AxisCalibration:
    """Read where the plot area landed and which data limits it spans."""
    with matplotlib.rc_context(_RC):
        figure.canvas.draw()
        axes = figure.axes[0]
        box = axes.get_window_extent()
        (x_lower, x_upper), (y_lower, y_upper) = axes.get_xlim(), axes.get_ylim()
    return AxisCalibration(
        left=float(box.x0),
        top=float(figure.bbox.height - box.y1),
        right=float(box.x1),
        bottom=float(figure.bbox.height - box.y0),
        x_lower=float(x_lower),
        x_upper=float(x_upper),
        y_lower=float(y_lower),
        y_upper=float(y_upper),
    )


def save_png(image: Image.Image, out_dir: Path) -> RenderedImage:
    """Write `image` as `<sha256>.png` with no text chunks or EXIF data."""
    clean = Image.new("RGB", image.size)  # a new image carries no `info`
    clean.paste(image.convert("RGB"))
    buffer = io.BytesIO()
    clean.save(buffer, format="PNG")
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{digest}.png"
    path.write_bytes(data)
    return RenderedImage(
        path=path.as_posix(), sha256=digest, width=image.width, height=image.height
    )


def render(
    spec: ChartSpec,
    factors: dict[str, str] | None = None,
    out_dir: Path | None = None,
) -> RenderedImage:
    """Render `spec` with `factors` and save it under `out_dir`."""
    figure = build_figure(spec, factors)
    image = figure_to_image(figure)
    if resolve_factors(spec, factors)["degrade"] != "none":
        image = degrade_image(image)
    saved = save_png(image, out_dir if out_dir is not None else config.DATA_DIR / "images")
    return saved.model_copy(update={"calibration": calibration_of(figure)})
