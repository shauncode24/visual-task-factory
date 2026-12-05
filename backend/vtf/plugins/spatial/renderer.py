"""Pillow renderer for spatial scenes.

Shapes are drawn on an 8x canvas and sampled back without blending, so every
pixel has an exact palette colour that the fidelity check can segment.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from vtf.core import config
from vtf.core.schemas import RenderedImage, SpatialSpec
from vtf.core.seeding import derive_seed, make_rng
from vtf.plugins.spatial import generator, geometry as geo

SCALE = 8
OUTLINE_PX = 2
OUTLINE = (24, 24, 28)
WHITE = (255, 255, 255)
SPECKLE_SHARE = 0.06
DEGRADE_SCALE = 0.5
DEGRADE_JPEG_QUALITY = 30

# factor -> levels; the first level is the clean default
FACTORS: dict[str, tuple[str, str]] = {
    "distractors": ("none", "extra"),
    "color_similarity": ("wide", "adjacent"),
    "background_noise": ("clean", "noisy"),
    "degrade": ("none", "downscale_jpeg"),
}


def resolve_factors(spec: SpatialSpec) -> dict[str, str]:
    resolved = {name: levels[0] for name, levels in FACTORS.items()}
    for name, level in spec.factors.items():
        if name == "margin_rule":
            continue
        if name not in FACTORS or level not in FACTORS[name]:
            raise ValueError(f"unknown factor or level {name}={level}")
        resolved[name] = level
    return resolved


def _background(spec: SpatialSpec, noisy: bool) -> np.ndarray:
    pixels = np.full((spec.canvas_height, spec.canvas_width, 3), 255, dtype=np.uint8)
    if not noisy:
        return pixels
    rng = make_rng(derive_seed(generator.spec_seed(spec), "noise"))
    rows, cols = np.indices(pixels.shape[:2])
    pixels[((rows + cols) % 12 < 2)] = (236, 236, 236)  # faint diagonal texture
    speckle = rng.random(pixels.shape[:2]) < SPECKLE_SHARE
    shades = rng.integers(165, 226, size=int(speckle.sum()), dtype=np.uint8)
    pixels[speckle] = shades[:, None]
    return pixels


def draw(spec: SpatialSpec) -> Image.Image:
    """The scene without degradation."""
    factors = resolve_factors(spec)
    size = (spec.canvas_width * SCALE, spec.canvas_height * SCALE)
    layer = Image.new("RGB", size, WHITE)
    mask = Image.new("L", size, 0)
    pen, cover = ImageDraw.Draw(layer), ImageDraw.Draw(mask)
    for shape in generator.drawn_shapes(spec):
        outer = geo.polygon(shape)
        for poly, colour in ((outer, OUTLINE), (outer.buffer(-OUTLINE_PX, join_style="mitre"),
                                                geo.PALETTE[shape.colour])):
            points = [(x * SCALE, y * SCALE) for x, y in poly.exterior.coords]
            pen.polygon(points, fill=colour)
            cover.polygon(points, fill=255)
    canvas = (spec.canvas_width, spec.canvas_height)
    shapes = np.asarray(layer.resize(canvas, Image.Resampling.NEAREST))
    covered = np.asarray(mask.resize(canvas, Image.Resampling.NEAREST)) > 0
    pixels = _background(spec, factors["background_noise"] == "noisy")
    pixels[covered] = shapes[covered]
    return Image.fromarray(pixels)


def degrade_image(image: Image.Image) -> Image.Image:
    small = image.resize(
        (round(image.width * DEGRADE_SCALE), round(image.height * DEGRADE_SCALE)),
        Image.Resampling.BILINEAR,
    )
    buffer = io.BytesIO()
    small.save(buffer, format="JPEG", quality=DEGRADE_JPEG_QUALITY)
    buffer.seek(0)
    with Image.open(buffer) as compressed:
        return compressed.convert("RGB").resize(image.size, Image.Resampling.BILINEAR)


def save_png(image: Image.Image, out_dir: Path) -> RenderedImage:
    """Write `image` as `<sha256>.png` with no metadata."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{digest}.png"
    path.write_bytes(data)
    return RenderedImage(path=path.as_posix(), sha256=digest,
                         width=image.width, height=image.height)


def render(spec: SpatialSpec, factors: dict[str, str] | None = None,
           out_dir: Path | None = None) -> RenderedImage:
    if factors:
        spec = spec.model_copy(update={"factors": {**spec.factors, **factors}})
    image = draw(spec)
    if resolve_factors(spec)["degrade"] != "none":
        image = degrade_image(image)
    return save_png(image, out_dir if out_dir is not None else config.DATA_DIR / "images")
