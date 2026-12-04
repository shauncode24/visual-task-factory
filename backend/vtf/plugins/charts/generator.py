"""Seeded chart data generation (spec §5.1.3 and §5.1.5).

Values are whole numbers. A requested data characteristic is always verified
on the finished data; a sample that lost one is thrown away and redrawn.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from vtf.core.schemas import ChartSpec, Difficulty, ProfileSpec
from vtf.core.seeding import derive_seed, make_rng

Values = list[float]

# --- Vocabulary ------------------------------------------------------------
# Labels are at most 9 characters so that 10 of them fit side by side.

PRODUCTS: tuple[str, ...] = (
    "Laptop", "Phone", "Tablet", "Monitor", "Keyboard", "Mouse", "Printer", "Camera",
    "Speaker", "Headset", "Router", "Webcam", "Charger", "Console", "Scanner",
    "Projector", "Drone", "Watch", "Earbuds", "Dock", "Server", "Modem",
)  # fmt: skip
REGIONS: tuple[str, ...] = (
    "Austin", "Boston", "Chicago", "Denver", "Dallas", "Seattle", "Miami", "Phoenix",
    "Atlanta", "Portland", "Houston", "Detroit", "Memphis", "Orlando", "Toronto",
    "Madrid", "London", "Berlin", "Mumbai", "Delhi", "Tokyo", "Sydney",
)  # fmt: skip
MONTHS: tuple[str, ...] = tuple(
    f"{month} '{year}"
    for year in (24, 25)
    for month in ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
)  # fmt: skip
DEPARTMENTS: tuple[str, ...] = (
    "Sales", "Finance", "Legal", "IT", "HR", "Design", "Support", "Research", "QA",
    "Security", "Admin", "Training", "Product", "Strategy", "Audit", "Payroll",
    "Content", "Logistics", "Quality", "Planning", "Data", "Media",
)  # fmt: skip

CATEGORY_POOLS: dict[str, tuple[str, ...]] = {
    "products": PRODUCTS,
    "regions": REGIONS,
    "months": MONTHS,
    "departments": DEPARTMENTS,
}

# pool -> (title, x label, y label). Titles never hint at an answer.
_THEMES: dict[str, tuple[str, str, str]] = {
    "products": ("Sales by product", "Product", "Units sold"),
    "regions": ("Orders by city", "City", "Orders"),
    "months": ("Monthly performance", "Month", "Revenue (thousand USD)"),
    "departments": ("Spend by department", "Department", "Spend (thousand USD)"),
}
_PERIOD_SERIES: tuple[str, ...] = ("2022", "2023", "2024", "2025")
_LINE_SERIES: tuple[str, ...] = ("Online", "Retail", "Partner")


def sample_categories(
    rng: np.random.Generator, n: int, pool: Sequence[str], *, ordered: bool = False
) -> list[str]:
    """Return `n` unique labels; `ordered` pools (months) give a consecutive run."""
    if not 0 < n <= len(pool):
        raise ValueError(f"cannot take {n} categories from a pool of {len(pool)}")
    if ordered:
        start = int(rng.integers(0, len(pool) - n + 1))
        return list(pool[start : start + n])
    return [pool[i] for i in rng.choice(len(pool), size=n, replace=False)]


# --- Value samplers --------------------------------------------------------

VALUE_LOW = 20
VALUE_HIGH = 200


def sample_values(
    rng: np.random.Generator,
    n: int,
    distribution: str = "uniform",
    low: float = VALUE_LOW,
    high: float = VALUE_HIGH,
) -> Values:
    """Draw `n` non-negative whole values within [low, high]."""
    if not 0 <= low < high:
        raise ValueError("bounds must satisfy 0 <= low < high")
    span = high - low
    if distribution == "uniform":
        raw = rng.uniform(low, high, n)
    elif distribution == "normal":
        raw = rng.normal(low + span / 2, span / 6, n)
    elif distribution == "skewed":
        raw = low + span * rng.beta(1.5, 5.0, n)
    elif distribution == "clustered":
        centres = low + span * np.array([0.2, 0.5, 0.8])
        raw = rng.normal(rng.choice(centres, size=n), span * 0.04)
    else:
        raise ValueError(f"unknown distribution {distribution!r}")
    return [float(v) for v in np.rint(np.clip(raw, low, high))]


# --- Characteristics -------------------------------------------------------
# Each applier returns a modified copy. `locked` holds the indices already used
# by an earlier characteristic, so that later ones do not overwrite them.


def _take(
    rng: np.random.Generator, values: Values, count: int, locked: set[int]
) -> list[int]:
    free = [i for i in range(len(values)) if i not in locked]
    if len(free) < count:
        raise ValueError("not enough categories for the requested characteristics")
    picked = [int(i) for i in rng.choice(free, size=count, replace=False)]
    locked.update(picked)
    return picked


def apply_zero_value(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    (i,) = _take(rng, out, 1, set() if locked is None else locked)
    out[i] = 0.0
    return out


def has_zero_value(values: Values) -> bool:
    return any(v == 0 for v in values)


def apply_negative_value(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    (i,) = _take(rng, out, 1, set() if locked is None else locked)
    out[i] = -float(rng.integers(20, 81))
    return out


def has_negative_value(values: Values) -> bool:
    return any(v < 0 for v in values)


def apply_duplicate_value(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    i, j = _take(rng, out, 2, set() if locked is None else locked)
    out[j] = out[i]
    return out


def has_duplicate_value(values: Values) -> bool:
    return len(set(values)) < len(values)


def apply_near_identical_values(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    i, j = _take(rng, out, 2, set() if locked is None else locked)
    out[i] = max(abs(out[i]), 60.0)
    out[j] = out[i] + 1
    return out


def has_near_identical_values(values: Values) -> bool:
    """Two different values within 2% of each other."""
    ordered = sorted(v for v in values if v > 0)
    return any(0 < b - a <= 0.02 * b for a, b in zip(ordered, ordered[1:]))


def _split_max(values: Values) -> tuple[float, Values]:
    ordered = sorted(values)
    return ordered[-1], ordered[:-1]


def apply_one_extreme_value(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    (i,) = _take(rng, out, 1, set() if locked is None else locked)
    rest_max = max(v for k, v in enumerate(out) if k != i)
    out[i] = float(math.ceil(max(rest_max, 1.0) * rng.uniform(2.1, 2.6)))
    return out


def has_one_extreme_value(values: Values) -> bool:
    """The maximum is at least twice the next value."""
    top, rest = _split_max(values)
    return max(rest) > 0 and top >= 2 * max(rest)


def apply_outlier(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    (i,) = _take(rng, out, 1, set() if locked is None else locked)
    return _push_outlier(out, i, rng)


def _push_outlier(values: Values, i: int, rng: np.random.Generator) -> Values:
    out = list(values)
    rest = [v for k, v in enumerate(out) if k != i]
    spread = max(rest) - min(rest)
    floor = max(max(rest) + spread * rng.uniform(1.05, 1.3), max(rest) * 1.5)
    out[i] = float(math.ceil(max(floor, out[i])))
    return out


def has_outlier(values: Values) -> bool:
    """The maximum sits further above the rest than the rest are spread out."""
    top, rest = _split_max(values)
    return top - max(rest) >= max(rest) - min(rest) and top >= 1.5 * max(rest) > 0


def apply_tied_max(
    values: Values, rng: np.random.Generator, locked: set[int] | None = None
) -> Values:
    out = list(values)
    i, j = _take(rng, out, 2, set() if locked is None else locked)
    out[i] = out[j] = float(math.ceil(max(out) * 1.08))
    return out


def has_tied_max(values: Values) -> bool:
    return values.count(max(values)) >= 2


# --- Trends ----------------------------------------------------------------
# A trend only reorders values, so it never destroys a value characteristic.

TRENDS: tuple[str, ...] = ("increasing", "decreasing", "fluctuating", "cyclic")
_CYCLE_PERIOD = 4
_TREND_MIN_POINTS = {"cyclic": 6, "fluctuating": 5}


def arrange_trend(values: Values, trend: str, rng: np.random.Generator) -> Values:
    """Reorder `values` so that they follow `trend`."""
    ordered = sorted(values)
    n = len(ordered)
    if trend == "increasing":
        return ordered
    if trend == "decreasing":
        return ordered[::-1]
    if trend == "fluctuating":
        half = (n + 1) // 2
        low = [float(v) for v in rng.permutation(ordered[:half])]
        high = [float(v) for v in rng.permutation(ordered[half:])]
        mixed = [low[k // 2] if k % 2 == 0 else high[k // 2] for k in range(n)]
        return mixed
    if trend == "cyclic":
        # Give the values the same rank order as a slightly shifted sine wave.
        wave = np.sin(2 * np.pi * np.arange(n) / _CYCLE_PERIOD + 0.1)
        out = np.empty(n)
        out[np.argsort(wave, kind="stable")] = ordered
        return [float(v) for v in out]
    raise ValueError(f"unknown trend {trend!r}")


def generate_trend(
    rng: np.random.Generator, n: int, trend: str, distribution: str = "uniform"
) -> Values:
    """Sample `n` values and arrange them along `trend`, redrawing until it holds."""
    for _ in range(MAX_TRIES):
        values = arrange_trend(sample_values(rng, n, distribution), trend, rng)
        if CHECKERS[trend](values):  # repeated values can flatten a run
            return values
    raise ValueError(f"could not generate a {trend} series of {n} values")


def _directions(values: Values) -> list[int]:
    return [1 if b > a else -1 for a, b in zip(values, values[1:]) if a != b]


def _run_lengths(signs: list[int]) -> list[int]:
    runs: list[int] = []
    for k, sign in enumerate(signs):
        if k and sign == signs[k - 1]:
            runs[-1] += 1
        else:
            runs.append(1)
    return runs


def is_increasing(values: Values) -> bool:
    return values[-1] > values[0] and all(b >= a for a, b in zip(values, values[1:]))


def is_decreasing(values: Values) -> bool:
    return values[-1] < values[0] and all(b <= a for a, b in zip(values, values[1:]))


def is_fluctuating(values: Values) -> bool:
    """Direction flips on at least three quarters of the steps, twice or more."""
    signs = _directions(values)
    flips = sum(a != b for a, b in zip(signs, signs[1:]))
    return flips >= 2 and flips >= 0.75 * (len(signs) - 1)


def is_cyclic(values: Values) -> bool:
    """Two or more turning points, with sustained runs between them."""
    runs = _run_lengths(_directions(values))
    return len(runs) >= 3 and all(r >= 2 for r in runs[1:-1])


CHECKERS: dict[str, Callable[[Values], bool]] = {
    "near_identical_values": has_near_identical_values,
    "one_extreme_value": has_one_extreme_value,
    "zero_value": has_zero_value,
    "negative_value": has_negative_value,
    "outlier": has_outlier,
    "duplicate_value": has_duplicate_value,
    "tied_max": has_tied_max,
    "increasing": is_increasing,
    "decreasing": is_decreasing,
    "fluctuating": is_fluctuating,
    "cyclic": is_cyclic,
}

# Order matters: the later ones are sized from the values already in place.
_APPLIERS: dict[str, Callable[..., Values]] = {
    "negative_value": apply_negative_value,
    "zero_value": apply_zero_value,
    "duplicate_value": apply_duplicate_value,
    "near_identical_values": apply_near_identical_values,
    "outlier": apply_outlier,
    "one_extreme_value": apply_one_extreme_value,
    "tied_max": apply_tied_max,
}

_CONTRADICTIONS: tuple[frozenset[str], ...] = (
    frozenset({"tied_max", "one_extreme_value"}),
    frozenset({"tied_max", "outlier"}),
)

MAX_TRIES = 50


def check_compatible(characteristics: Sequence[str]) -> None:
    """Raise if the requested characteristics contradict each other."""
    wanted = set(characteristics)
    if len(wanted & set(TRENDS)) > 1:
        raise ValueError(f"only one trend can be requested: {sorted(wanted & set(TRENDS))}")
    for pair in _CONTRADICTIONS:
        if pair <= wanted:
            raise ValueError(f"contradictory characteristics: {sorted(pair)}")


def _enforce_gap(values: Values, gap_pct: float, keep_larger: bool) -> Values:
    """Make the maximum lead the runner-up by at least `gap_pct` percent of itself.

    With `keep_larger` an existing wider lead (an extreme value) is left alone.
    """
    out = list(values)
    top = int(np.argmax(out))
    runner_up = max(v for k, v in enumerate(out) if k != top)
    if runner_up <= 0:
        return out
    target = float(math.ceil(runner_up / (1 - gap_pct / 100)))
    out[top] = max(out[top], target) if keep_larger else target
    return out


def has_unique_max(values: Values, gap_pct: float) -> bool:
    top, rest = _split_max(values)
    return top > max(rest) and (top - max(rest)) >= top * gap_pct / 100 - 1e-9


def _characteristic_values(
    rng: np.random.Generator, n: int, profile: ProfileSpec
) -> Values:
    wanted = set(profile.characteristics)
    values = sample_values(rng, n, profile.distribution)
    locked: set[int] = set()
    for name, applier in _APPLIERS.items():
        if name not in wanted:
            continue
        if name == "one_extreme_value" and "outlier" in wanted:
            # Both describe the maximum, so grow the outlier rather than add a second.
            top = int(np.argmax(values))
            rest_max = max(v for k, v in enumerate(values) if k != top)
            values[top] = max(values[top], float(math.ceil(rest_max * 2.1)))
            continue
        values = applier(values, rng, locked)
    return values


def build_series(
    seed: int, n: int, profile: ProfileSpec, gap_range: tuple[float, float] | None = None
) -> Values:
    """Sample one series in which every requested characteristic is verified.

    Unless a tie is requested, the maximum is unique; `gap_range` sets how far
    (percent of the maximum) it leads the runner-up.
    """
    wanted = list(profile.characteristics)
    check_compatible(wanted)
    trend = next((c for c in wanted if c in TRENDS), None)
    wide_top = bool({"one_extreme_value", "outlier"} & set(wanted))
    problem = "unknown"
    for attempt in range(MAX_TRIES):
        rng = make_rng(derive_seed(seed, "series", attempt))
        try:
            values = _characteristic_values(rng, n, profile)
        except ValueError as exc:
            problem = str(exc)
            continue
        gap = 0.0
        if "tied_max" not in wanted and gap_range is not None:
            gap = float(rng.uniform(*gap_range))
            values = _enforce_gap(values, gap, keep_larger=wide_top)
        if trend:
            values = arrange_trend(values, trend, rng)
        missing = [c for c in wanted if not CHECKERS[c](values)]
        if "tied_max" not in wanted and not has_unique_max(values, gap):
            missing.append("unique_max")
        if not missing:
            return values
        problem = f"not verified: {', '.join(missing)}"
    raise ValueError(
        f"could not generate {wanted} with {n} values in {MAX_TRIES} tries ({problem})"
    )


# --- Difficulty ------------------------------------------------------------


@dataclass(frozen=True)
class DifficultyLevel:
    categories: tuple[int, int]  # inclusive range
    series: tuple[int, int]  # inclusive range
    gap_pct: tuple[float, float]  # lead of the maximum over the runner-up


DIFFICULTY_TABLE: dict[str, dict[Difficulty, DifficultyLevel]] = {
    "bar": {
        Difficulty.EASY: DifficultyLevel((4, 6), (1, 1), (20.0, 35.0)),
        Difficulty.MEDIUM: DifficultyLevel((7, 10), (1, 1), (8.0, 15.0)),
        Difficulty.HARD: DifficultyLevel((11, 16), (1, 1), (3.0, 6.0)),
    },
    "grouped_bar": {
        Difficulty.EASY: DifficultyLevel((3, 4), (2, 2), (20.0, 35.0)),
        Difficulty.MEDIUM: DifficultyLevel((5, 6), (2, 3), (8.0, 15.0)),
        Difficulty.HARD: DifficultyLevel((7, 8), (3, 4), (3.0, 6.0)),
    },
    "line": {
        Difficulty.EASY: DifficultyLevel((4, 6), (1, 1), (20.0, 35.0)),
        Difficulty.MEDIUM: DifficultyLevel((7, 10), (1, 2), (8.0, 15.0)),
        Difficulty.HARD: DifficultyLevel((11, 16), (2, 3), (3.0, 6.0)),
    },
    "pie": {
        Difficulty.EASY: DifficultyLevel((3, 4), (1, 1), (20.0, 35.0)),
        Difficulty.MEDIUM: DifficultyLevel((5, 6), (1, 1), (8.0, 15.0)),
        Difficulty.HARD: DifficultyLevel((7, 8), (1, 1), (3.0, 6.0)),
    },
}

KNOB_NAMES: tuple[str, ...] = ("top2_gap_pct", "category_load")
_KNOB_DEFAULT_CATEGORIES = 6  # spec §6.2: top2_gap_pct uses 6 bars
_KNOB_DEFAULT_GAP = 15.0  # spec §6.2: category_load uses a fixed 15% gap
_PIE_MIN_SHARE = 0.04
_PIE_FORBIDDEN = {"zero_value", "negative_value", *TRENDS}
_LINE_BAND = 260  # wider than the value range, so line series stay apart
_LINE_MIN_SEPARATION = 0.075  # of the axis span (30 px), so no label hides a marker


# --- Specs -----------------------------------------------------------------


def axis_limits(all_values: Sequence[float]) -> tuple[float, float]:
    """Zero-baseline y limits with headroom for value labels."""
    low, high = min(all_values), max(all_values)
    reach = high - min(low, 0.0)

    def step(x: float) -> int:
        return 10 if x < 200 else 20 if x < 400 else 50

    y_max = math.ceil(high * 1.18 / step(high)) * step(high)
    y_min = 0.0 if low >= 0 else math.floor((low - 0.12 * reach) / 10) * 10
    return float(y_min), float(y_max)


def knob_values(seed: int, n: int, gap_pct: float) -> Values:
    """Values whose top-two gap is exactly `gap_pct` percent of the maximum."""
    if not 0 < gap_pct < 90:
        raise ValueError("top2_gap_pct must be between 0 and 90")
    rng = make_rng(derive_seed(seed, "knob"))
    top = float(100 * rng.integers(1, 6))  # a multiple of 100 keeps whole % exact
    second = round(top - top * gap_pct / 100, 6)
    ceiling = second - max(1.0, 0.02 * top)
    others = np.floor(rng.uniform(0.15 * ceiling, ceiling, n - 2))
    values = [top, second, *(float(v) for v in others)]
    return [float(v) for v in rng.permutation(values)]


def _line_series(
    seed: int, n: int, names: Sequence[str], profile: ProfileSpec, level: DifficultyLevel
) -> dict[str, Values]:
    """Series in separate bands; the profile shapes the first, the trend all of them."""
    trend_only = ProfileSpec(
        distribution=profile.distribution,
        characteristics=[c for c in profile.characteristics if c in TRENDS],
    )
    for attempt in range(MAX_TRIES):
        series: dict[str, Values] = {}
        for k, name in enumerate(names):
            values = build_series(
                derive_seed(seed, "line", attempt, k),
                n,
                profile if k == 0 else trend_only,
                level.gap_pct,
            )
            series[name] = [v + k * _LINE_BAND for v in values]
        y_min, y_max = axis_limits([v for vs in series.values() for v in vs])
        separation = _LINE_MIN_SEPARATION * (y_max - y_min)
        if all(
            np.diff(np.sort(column)).min(initial=np.inf) >= separation
            for column in zip(*series.values())
        ):
            return series
    raise ValueError(f"could not separate {len(names)} line series in {MAX_TRIES} tries")


def _pie_values(
    seed: int, n: int, profile: ProfileSpec, level: DifficultyLevel
) -> Values:
    if forbidden := _PIE_FORBIDDEN & set(profile.characteristics):
        raise ValueError(f"not available for pie charts: {sorted(forbidden)}")
    for attempt in range(MAX_TRIES):
        values = build_series(derive_seed(seed, "pie", attempt), n, profile, level.gap_pct)
        if min(values) / sum(values) >= _PIE_MIN_SHARE:
            return values
    raise ValueError(f"could not keep every pie slice visible in {MAX_TRIES} tries")


def sample_spec(
    subtype: str,
    difficulty: Difficulty,
    profile: ProfileSpec,
    seed: int,
    knobs: dict[str, float] | None = None,
) -> ChartSpec:
    """Return the chart spec fully determined by the arguments."""
    if subtype not in DIFFICULTY_TABLE:
        raise ValueError(f"unknown chart subtype {subtype!r}")
    difficulty = Difficulty(difficulty)
    level = DIFFICULTY_TABLE[subtype][difficulty]
    knobs = dict(knobs or {})
    if unknown := set(knobs) - set(KNOB_NAMES):
        raise ValueError(f"unknown knobs: {sorted(unknown)}")
    if knobs and (subtype != "bar" or profile.characteristics):
        raise ValueError("knobs apply to bar charts with no data characteristics")

    seed = derive_seed(seed, "chart", subtype, difficulty.value)
    rng = make_rng(seed)
    # A trend needs enough points to show (a cycle has at least two turns).
    fewest = max([level.categories[0]] + [
        _TREND_MIN_POINTS.get(c, 0) for c in profile.characteristics
    ])
    n = int(rng.integers(min(fewest, level.categories[1]), level.categories[1] + 1))
    if knobs:
        n = int(knobs.get("category_load", _KNOB_DEFAULT_CATEGORIES))
        if n < 3:
            raise ValueError("category_load must be at least 3")
    n_series = int(rng.integers(level.series[0], level.series[1] + 1))
    pool_name = (
        "months"
        if subtype == "line"
        else str(rng.choice(["products", "regions", "departments"]))
    )
    categories = sample_categories(
        rng, n, CATEGORY_POOLS[pool_name], ordered=pool_name == "months"
    )
    title, x_label, y_label = _THEMES[pool_name]
    factors: dict[str, str] = {}

    if knobs:
        gap = float(knobs.get("top2_gap_pct", _KNOB_DEFAULT_GAP))
        series = {y_label: knob_values(seed, n, gap)}
    elif subtype == "bar":
        series = {y_label: build_series(seed, n, profile, level.gap_pct)}
    elif subtype == "grouped_bar":
        plain = ProfileSpec(distribution=profile.distribution)
        series = {
            name: build_series(
                derive_seed(seed, "group", k), n, profile if k == 0 else plain, level.gap_pct
            )
            for k, name in enumerate(_PERIOD_SERIES[-n_series:])
        }
    elif subtype == "line":
        names = (y_label,) if n_series == 1 else _LINE_SERIES[:n_series]
        series = _line_series(seed, n, names, profile, level)
    else:  # pie
        series = {y_label: _pie_values(seed, n, profile, level)}
        factors["donut"] = "on" if rng.random() < 0.5 else "off"

    if subtype == "pie":
        # The labels are kept for questions and the text-twin; a pie draws no axes.
        title = f"Share of {y_label.split(' (')[0].lower()} by {x_label.lower()}"
        y_min = y_max = None
    else:
        y_min, y_max = axis_limits([v for vs in series.values() for v in vs])

    return ChartSpec(
        subtype=subtype,
        title=title,
        x_label=x_label,
        y_label=y_label,
        categories=categories,
        series=series,
        y_min=y_min,
        y_max=y_max,
        factors=factors,
    )


def control_spec(seed: int) -> ChartSpec:
    """A trivially easy bar chart (spec §3.5): three bars, each well apart, large text."""
    seed = derive_seed(seed, "chart", "control")
    rng = make_rng(seed)
    pool_name = str(rng.choice(["products", "regions", "departments"]))
    categories = sample_categories(rng, 3, CATEGORY_POOLS[pool_name])
    top = float(rng.integers(150, 201))
    values = [
        top,
        float(round(top * rng.uniform(0.35, 0.45))),
        float(round(top * rng.uniform(0.10, 0.18))),
    ]
    values = [float(v) for v in rng.permutation(values)]
    title, x_label, y_label = _THEMES[pool_name]
    y_min, y_max = axis_limits(values)
    return ChartSpec(
        subtype="bar",
        title=title,
        x_label=x_label,
        y_label=y_label,
        categories=categories,
        series={y_label: values},
        y_min=y_min,
        y_max=y_max,
        factors={"text_size": "large"},
    )
