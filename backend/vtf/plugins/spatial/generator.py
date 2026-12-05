"""Spatial scene generation (spec §5.1.4, scope D24: containment and count_shape).

Referent shapes have ids starting with "t": the two named shapes of a
containment scene (`t-inner`, `t-outer`) or the shapes of the counted kind.
Factor variants keep the spec's shape list; `drawn_shapes` derives from it what
is actually drawn, so the question and the answer never change within a group.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

import numpy as np

from vtf.core.schemas import Difficulty, ProfileSpec, SpatialShape, SpatialSpec
from vtf.core.seeding import derive_seed, make_rng
from vtf.plugins.spatial import geometry as geo

MIN_MARGIN = 8.0  # spec margin rule at normal difficulty
MARGINS: dict[Difficulty, tuple[float, float]] = {
    Difficulty.EASY: (24, 36),
    Difficulty.MEDIUM: (14, 22),
    Difficulty.HARD: (8, 12),
}
TOTAL_SHAPES: dict[Difficulty, tuple[int, int]] = {
    Difficulty.EASY: (3, 4),
    Difficulty.MEDIUM: (5, 6),
    Difficulty.HARD: (6, 7),
}
COUNT_RANGES: dict[Difficulty, tuple[int, int]] = {
    Difficulty.EASY: (1, 4),
    Difficulty.MEDIUM: (5, 8),
    Difficulty.HARD: (9, 15),
}
# The containment case is a function of the seed, so a plan can balance yes/no.
CASES: tuple[str, ...] = ("inside", "disjoint", "inside", "protrude")
DISTRACTORS = 8
MAX_TRIES = 200


def case_for(seed: int) -> str:
    return CASES[seed % len(CASES)]


def _choice(rng: np.random.Generator, items: tuple | list):
    return items[int(rng.integers(len(items)))]


def _random_shape(
    rng: np.random.Generator, shape_id: str, kind: str, colour: str, low: int, high: int
) -> SpatialShape:
    width = int(rng.integers(low, high + 1))
    if kind == "circle":
        height = width
    elif kind == "rectangle":
        # even sides keep the edges on pixel boundaries, so the drawn area is exact
        width -= width % 2
        height = 2 * int(round(width * rng.uniform(0.7, 1.0) / 2))
    else:
        height = int(round(width * 0.88))
    return geo.make_shape(shape_id, kind, colour, geo.CANVAS / 2, geo.CANVAS / 2, width, height)


def _free_combo(
    rng: np.random.Generator, colours: list[str], kinds: tuple[str, ...], used: set
) -> tuple[str, str] | None:
    free = [(c, k) for c in colours for k in kinds if (c, k) not in used]
    return _choice(rng, free) if free else None


def _offset_for(
    inner: SpatialShape, outer: SpatialShape, direction: np.ndarray,
    measure: Callable, target: float,
) -> SpatialShape | None:
    """Slide `inner` from the middle of `outer` along `direction` until `measure` hits target.

    Clearance only falls and protrusion only rises along such a ray (both
    shapes are convex), so bisection finds the exact position.
    """
    rising = measure is geo.protrusion
    outer_poly = geo.polygon(outer)

    def at(distance: float) -> SpatialShape:
        return geo.moved(inner, outer.cx + direction[0] * distance,
                         outer.cy + direction[1] * distance)

    def passed(distance: float) -> bool:
        value = measure(geo.polygon(at(distance)), outer_poly)
        return value >= target if rising else value <= target

    low, high = 0.0, float(geo.CANVAS)
    if passed(low) or not passed(high):
        return None
    for _ in range(30):
        middle = (low + high) / 2
        low, high = (low, middle) if passed(middle) else (middle, high)
    return at(high if rising else low)


def _containment(
    rng: np.random.Generator, case: str, margin: float, total: int,
    inner_size: tuple[int, int] = (60, 84), outer_size: tuple[int, int] = (260, 340),
) -> list[SpatialShape] | None:
    colours = list(geo.PALETTE)
    outer_colour = _choice(rng, colours)
    inner_colour = _choice(rng, [c for c in colours if c != outer_colour])
    outer = _random_shape(rng, "t-outer", _choice(rng, geo.KINDS), outer_colour, *outer_size)
    outer = geo.place(rng, outer, [], gap=0)
    inner = _random_shape(rng, "t-inner", _choice(rng, geo.KINDS), inner_colour, *inner_size)
    if outer is None:
        return None
    outer_poly = geo.polygon(outer)
    if case == "disjoint":
        inner = geo.place(rng, inner, [outer_poly], gap=max(margin, MIN_MARGIN))
    else:
        angle = rng.uniform(0, 2 * np.pi)
        measure = geo.clearance if case == "inside" else geo.protrusion
        inner = _offset_for(inner, outer, np.array([np.cos(angle), np.sin(angle)]), measure, margin)
    if inner is None or not geo.inside_canvas(geo.polygon(inner)):
        return None
    shapes = [outer, inner]  # drawing order: the inner candidate stays on top
    taken = [outer_poly, geo.polygon(inner)]
    near = {c for ref in (outer_colour, inner_colour) for c in geo.ADJACENT[ref]}
    wide = [c for c in colours if c not in near | {outer_colour, inner_colour}]
    used = {(s.colour, s.shape) for s in shapes}
    for index in range(total - 2):
        combo = _free_combo(rng, wide or colours, geo.KINDS, used)
        if combo is None:
            return None
        filler = geo.place(rng, _random_shape(rng, f"f{index}", combo[1], combo[0], 50, 76), taken)
        if filler is None:
            return None
        shapes.append(filler)
        used.add(combo)
        taken.append(geo.polygon(filler))
    return shapes


def _counting(rng: np.random.Generator, count: int, others: int) -> list[SpatialShape] | None:
    kind = _choice(rng, geo.KINDS)
    rest = tuple(k for k in geo.KINDS if k != kind)
    kinds = [kind] * count + [_choice(rng, rest) for _ in range(others)]
    shapes: list[SpatialShape] = []
    taken: list = []
    for index in rng.permutation(len(kinds)):
        shape_id = f"t{index}" if index < count else f"f{index}"
        shape = geo.place(rng, _random_shape(rng, shape_id, kinds[index],
                                             _choice(rng, geo.WIDE_HUES), 46, 70), taken)
        if shape is None:
            return None
        shapes.append(shape)
        taken.append(geo.polygon(shape))
    return shapes


def _build(subtype: str, factors: dict[str, str], build: Callable) -> SpatialSpec:
    for attempt in range(MAX_TRIES):
        shapes = build(attempt)
        if shapes is not None:
            return SpatialSpec(subtype=subtype, shapes=shapes, factors=factors)
    raise ValueError(f"could not place a {subtype} scene in {MAX_TRIES} tries")


def sample_spec(
    subtype: str,
    difficulty: Difficulty,
    profile: ProfileSpec,
    seed: int,
    knobs: dict[str, float] | None = None,
) -> SpatialSpec:
    difficulty = Difficulty(difficulty)
    knobs = knobs or {}
    unknown = set(knobs) - {"containment_margin_px"}
    if unknown or (knobs and subtype != "containment"):
        raise ValueError(f"knobs {sorted(knobs)} do not apply to {subtype}")
    if subtype == "containment":
        case = case_for(seed)

        def build(attempt: int):
            rng = make_rng(derive_seed(seed, subtype, attempt))
            low, high = MARGINS[difficulty]
            margin = knobs.get("containment_margin_px", float(rng.uniform(low, high)))
            total = int(rng.integers(TOTAL_SHAPES[difficulty][0], TOTAL_SHAPES[difficulty][1] + 1))
            return _containment(rng, case, margin, total)

        return _build(subtype, {"margin_rule": "knob"} if knobs else {}, build)
    if subtype == "count_shape":

        def build(attempt: int):
            rng = make_rng(derive_seed(seed, subtype, attempt))
            low, high = COUNT_RANGES[difficulty]
            count = int(rng.integers(low, high + 1))
            return _counting(rng, count, int(rng.integers(2, 5)))

        return _build(subtype, {}, build)
    raise ValueError(f"unknown spatial subtype {subtype!r}")


def control_spec(seed: int) -> SpatialSpec:
    """Two shapes only, a huge container and an obvious case."""
    case = ("inside", "disjoint")[seed % 2]

    def build(attempt: int):
        rng = make_rng(derive_seed(seed, "control", attempt))
        return _containment(rng, case, 50.0, 2, inner_size=(60, 70), outer_size=(320, 360))

    return _build("containment", {}, build)


def spec_seed(spec: SpatialSpec) -> int:
    data = json.dumps([s.model_dump(mode="json") for s in spec.shapes], sort_keys=True)
    return int(hashlib.sha256(data.encode()).hexdigest()[:15], 16)


def _recoloured(spec: SpatialSpec, rng: np.random.Generator) -> list[SpatialShape]:
    """Adjacent hues: every shape the question does not name moves close in colour."""
    if spec.subtype == "count_shape":
        return [s.model_copy(update={"colour": _choice(rng, geo.NEAR_HUES)}) for s in spec.shapes]
    referents = [s for s in spec.shapes if s.id.startswith("t")]
    near = sorted({c for s in referents for c in geo.ADJACENT[s.colour]}
                  - {s.colour for s in referents})
    used = {(s.colour, s.shape) for s in referents}
    shapes = []
    for shape in spec.shapes:
        if not shape.id.startswith("t"):
            free = [c for c in near if (c, shape.shape) not in used]
            if not free:  # widen by one step when the closest hues are taken
                further = {h for c in near for h in geo.ADJACENT[c]} - {s.colour for s in referents}
                free = sorted(h for h in further if (h, shape.shape) not in used)
            if not free:
                raise ValueError("no adjacent hue is left for a unique shape")
            shape = shape.model_copy(update={"colour": _choice(rng, free)})
            used.add((shape.colour, shape.shape))
        shapes.append(shape)
    return shapes


def _distractors(spec: SpatialSpec, shapes: list[SpatialShape]) -> list[SpatialShape]:
    """Extra shapes that leave every referent unique and the answer unchanged."""
    referents = [s for s in spec.shapes if s.id.startswith("t")]
    counting = spec.subtype == "count_shape"
    kinds = tuple(k for k in geo.KINDS if not counting or k != referents[0].shape)
    adjacent = spec.factors.get("color_similarity") == "adjacent"
    for attempt in range(20):
        rng = make_rng(derive_seed(spec_seed(spec), "distractors", attempt))
        taken = [geo.polygon(s) for s in shapes]
        used = {(s.colour, s.shape) for s in shapes}
        extra: list[SpatialShape] = []
        for index in range(DISTRACTORS):
            if counting:
                hues = geo.NEAR_HUES if adjacent else geo.WIDE_HUES
                combo = (_choice(rng, hues), _choice(rng, kinds))
            else:
                combo = _free_combo(rng, list(geo.PALETTE), kinds, used)
            if combo is None:
                break
            shape = geo.place(rng, _random_shape(rng, f"d{index}", combo[1], combo[0], 46, 58),
                              taken, tries=200)
            if shape is None:
                break
            extra.append(shape)
            used.add(combo)
            taken.append(geo.polygon(shape))
        if len(extra) == DISTRACTORS:
            return extra
    raise ValueError(f"no room for {DISTRACTORS} distractors")


def drawn_shapes(spec: SpatialSpec) -> list[SpatialShape]:
    """The shapes of the image, in drawing order, after the scene's factors."""
    shapes = list(spec.shapes)
    if spec.factors.get("color_similarity") == "adjacent":
        shapes = _recoloured(spec, make_rng(derive_seed(spec_seed(spec), "hues")))
    if spec.factors.get("distractors") == "extra":
        shapes += _distractors(spec, shapes)
    return shapes


def check_constraints(spec: SpatialSpec) -> list[str]:
    """Margin rules, unique referents and canvas bounds (spec §5.1.6 step 3)."""
    try:
        shapes = drawn_shapes(spec)
    except ValueError as exc:
        return [str(exc)]
    polys = {s.id: geo.polygon(s) for s in shapes}
    issues = [f"{i} leaves the canvas" for i, p in polys.items() if not geo.inside_canvas(p)]
    margin = 2.5 if spec.factors.get("margin_rule") == "knob" else MIN_MARGIN - 0.05
    pair: tuple[str, str] | None = None
    if spec.subtype == "containment":
        pair = ("t-inner", "t-outer")
        if len({(s.colour, s.shape) for s in shapes}) != len(shapes):
            issues.append("two shapes share a colour and a kind")
        inner, outer = polys[pair[0]], polys[pair[1]]
        if outer.contains(inner):
            if geo.clearance(inner, outer) < margin:
                issues.append("containment clearance is below the margin")
        elif inner.intersects(outer):
            if geo.protrusion(inner, outer) < margin:
                issues.append("protrusion is below the margin")
        elif inner.distance(outer) < margin:
            issues.append("the gap is below the margin")
    else:
        targets = [s for s in spec.shapes if s.id.startswith("t")]
        kinds = {s.shape for s in targets}
        if len(kinds) != 1 or not 1 <= len(targets) <= 15:
            issues.append("a counting scene needs 1-15 targets of one kind")
        elif sum(s.shape in kinds for s in shapes) != len(targets):
            issues.append("a shape of the counted kind is not a target")
    ids = list(polys)
    for i, first in enumerate(ids):
        for second in ids[i + 1:]:
            if pair and {first, second} == set(pair):
                continue
            if polys[first].distance(polys[second]) < geo.MIN_GAP - 0.05:
                issues.append(f"{first} and {second} are too close")
    return issues
