"""M2 hook for charts: question templates (spec §5.2).

This module decides what to ask. It never computes or stores an answer: it may
look at the data only to skip questions that would be ambiguous (ties) and to
pick parameters such as a threshold away from every value. It must not import
the ground-truth module.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

import numpy as np

from vtf.core.schemas import AnswerFormat, ChartSpec, QuestionRole, QuestionTemplate
from vtf.core.seeding import derive_seed, make_rng
from vtf.plugins.charts.generator import CATEGORY_POOLS

QUESTION_TYPES: dict[str, tuple[str, ...]] = {
    "bar": ("argmax", "argmin", "rank_k", "read_value", "difference", "count_above"),
    "grouped_bar": ("argmax", "argmin", "rank_k", "read_value", "difference", "count_above"),
    "line": ("argmax", "argmin", "read_value", "percent_change", "count_above", "trend_period"),
    "pie": ("argmax", "argmin", "rank_k"),
}
SPECIAL_TYPES: tuple[str, ...] = ("control", "unanswerable")

_NOUNS: dict[str, tuple[str, str]] = {
    "Product": ("product", "products"),
    "City": ("city", "cities"),
    "Month": ("month", "months"),
    "Department": ("department", "departments"),
}
_ORDINALS = {2: "second", 3: "third"}
_THRESHOLD_STEP = 10
_THRESHOLD_MARGIN = 0.03  # no value within 3% of the threshold (of max(threshold, span))
_PERCENT_BASE_MIN = 0.10  # percent-change start value: at least 10% of the axis top
NUMBER_HINT = "Answer in the units of the y-axis."

Builder = Callable[[ChartSpec, np.random.Generator], QuestionTemplate | None]


def spec_seed(spec: ChartSpec) -> int:
    """Seed from the data alone, so every minimal-pair sibling gets the same question."""
    data = json.dumps(spec.model_dump(mode="json", exclude={"factors"}), sort_keys=True)
    return derive_seed(0, "question", hashlib.sha256(data.encode()).hexdigest())


def _nouns(spec: ChartSpec) -> tuple[str, str]:
    return _NOUNS.get(spec.x_label, ("category", "categories"))


def _pick_series(spec: ChartSpec, rng: np.random.Generator) -> str:
    names = list(spec.series)
    return names[int(rng.integers(len(names)))]


def _scope(spec: ChartSpec, series: str) -> str:
    return f" for the {series} series" if len(spec.series) > 1 else ""


def _shuffled(items: list[str], rng: np.random.Generator) -> list[str]:
    return [items[i] for i in rng.permutation(len(items))]


def _template(
    question_type: str,
    question: str,
    answer_format: AnswerFormat,
    params: dict,
    options: list[str] | None = None,
    role: QuestionRole = QuestionRole.MAIN,
) -> QuestionTemplate:
    referents = [str(params[k]) for k in ("category", "category_a", "category_b") if k in params]
    return QuestionTemplate(
        question_type=question_type,
        question=question,
        answer_format=answer_format,
        options=options,
        referents=referents,
        params=params,
        role=role,
    )


# --- Tie checks (no answer is produced) --------------------------------------


def _extreme_is_unique(values: list[float], highest: bool) -> bool:
    ordered = sorted(values)
    return ordered[-1] > ordered[-2] if highest else ordered[0] < ordered[1]


def _rank_is_unique(values: list[float], k: int) -> bool:
    ordered = sorted(values, reverse=True)
    if k > len(ordered):
        return False
    below = ordered[k] if k < len(ordered) else None
    return ordered[k - 2] != ordered[k - 1] and below != ordered[k - 1]


# --- Builders ----------------------------------------------------------------


def _extreme(spec: ChartSpec, rng: np.random.Generator, highest: bool) -> QuestionTemplate | None:
    series = _pick_series(spec, rng)
    if not _extreme_is_unique(spec.series[series], highest):
        return None
    noun, _ = _nouns(spec)
    if spec.subtype == "pie":
        word = "largest" if highest else "smallest"
        question = f"Which {noun} has the {word} share?"
    else:
        word = "highest" if highest else "lowest"
        question = f"Which {noun} has the {word} value{_scope(spec, series)}?"
    return _template(
        "argmax" if highest else "argmin",
        question,
        AnswerFormat.CHOICE,
        {"series": series},
        _shuffled(spec.categories, rng),
    )


def build_argmax(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    return _extreme(spec, rng, highest=True)


def build_argmin(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    return _extreme(spec, rng, highest=False)


def build_rank_k(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    series = _pick_series(spec, rng)
    values = spec.series[series]
    noun, _ = _nouns(spec)
    for k in [int(k) for k in rng.permutation([2, 3])]:
        if not _rank_is_unique(values, k):
            continue
        if spec.subtype == "pie":
            question = f"Which {noun} has the {_ORDINALS[k]}-largest share?"
        else:
            question = f"Which {noun} has the {_ORDINALS[k]}-highest value{_scope(spec, series)}?"
        return _template(
            "rank_k",
            question,
            AnswerFormat.CHOICE,
            {"series": series, "k": k},
            _shuffled(spec.categories, rng),
        )
    return None


def _value_question(spec: ChartSpec, series: str, category: str) -> str:
    return f"What is the value for {category}{_scope(spec, series)}? {NUMBER_HINT}"


def build_read_value(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    if spec.subtype == "pie":
        return None
    series = _pick_series(spec, rng)
    category = spec.categories[int(rng.integers(len(spec.categories)))]
    return _template(
        "read_value",
        _value_question(spec, series, category),
        AnswerFormat.NUMERIC,
        {"series": series, "category": category},
    )


def build_difference(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    if spec.subtype == "pie":
        return None
    series = _pick_series(spec, rng)
    a, b = (spec.categories[int(i)] for i in rng.choice(len(spec.categories), 2, replace=False))
    question = (
        f"What is the absolute difference between the values for {a} and {b}"
        f"{_scope(spec, series)}? {NUMBER_HINT}"
    )
    return _template(
        "difference",
        question,
        AnswerFormat.NUMERIC,
        {"series": series, "category_a": a, "category_b": b},
    )


def build_percent_change(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    if spec.subtype != "line" or spec.y_max is None:
        return None
    series = _pick_series(spec, rng)
    values = spec.series[series]
    starts = [i for i, v in enumerate(values[:-1]) if v >= _PERCENT_BASE_MIN * spec.y_max]
    if not starts:
        return None
    i = int(rng.choice(starts))
    j = int(rng.integers(i + 1, len(values)))
    a, b = spec.categories[i], spec.categories[j]
    question = (
        f"What is the percentage change in the value{_scope(spec, series)} "
        f"from {a} to {b}? Answer in percent."
    )
    return _template(
        "percent_change",
        question,
        AnswerFormat.NUMERIC,
        {"series": series, "category_a": a, "category_b": b},
    )


def count_thresholds(values: list[float], span: float) -> list[int]:
    """Round thresholds strictly inside the data with no value close to them."""
    low, high = min(values), max(values)
    first = int(np.floor(low / _THRESHOLD_STEP) + 1) * _THRESHOLD_STEP
    candidates = range(first, int(np.ceil(high)), _THRESHOLD_STEP)
    return [
        t
        for t in candidates
        if all(abs(v - t) >= _THRESHOLD_MARGIN * max(abs(t), span) for v in values)
    ]


def build_count_above(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    if spec.subtype == "pie" or spec.y_max is None or spec.y_min is None:
        return None
    series = _pick_series(spec, rng)
    thresholds = count_thresholds(spec.series[series], spec.y_max - spec.y_min)
    if not thresholds:
        return None
    threshold = int(rng.choice(thresholds))
    _, plural = _nouns(spec)
    question = f"How many {plural} have a value above {threshold}{_scope(spec, series)}?"
    return _template(
        "count_above",
        question,
        AnswerFormat.INTEGER,
        {"series": series, "threshold": threshold},
    )


def period_label(start: str, end: str) -> str:
    return f"{start} to {end}"


def build_trend_period(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    if spec.subtype != "line":
        return None
    series = _pick_series(spec, rng)
    steps = np.diff(spec.series[series])
    falls = sorted(steps[steps < 0])
    if not falls or (len(falls) > 1 and falls[0] == falls[1]):
        return None  # no decline, or a tie for the largest one
    _, plural = _nouns(spec)
    question = (
        f"Between which two consecutive {plural} did the value{_scope(spec, series)} "
        "fall the most?"
    )
    periods = [period_label(a, b) for a, b in zip(spec.categories, spec.categories[1:])]
    return _template(
        "trend_period",
        question,
        AnswerFormat.CHOICE,
        {"series": series},
        _shuffled(periods, rng),
    )


def build_unanswerable(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    """Ask for the value of a category of the same kind that is not in the chart."""
    if spec.subtype == "pie":
        return None
    pool = next(
        (p for p in CATEGORY_POOLS.values() if set(spec.categories) <= set(p)), None
    )
    absent = [c for c in (pool or ()) if c not in spec.categories]
    if not absent:
        return None
    series = _pick_series(spec, rng)
    category = absent[int(rng.integers(len(absent)))]
    return _template(
        "unanswerable",
        _value_question(spec, series, category),
        AnswerFormat.NOT_ANSWERABLE,
        {"series": series, "category": category, "template": "read_value"},
        role=QuestionRole.UNANSWERABLE,
    )


def build_control(spec: ChartSpec, rng: np.random.Generator) -> QuestionTemplate | None:
    template = build_argmax(spec, rng)
    if template is None:
        return None
    return template.model_copy(
        update={
            "question_type": "control",
            "params": {**template.params, "template": "argmax"},
            "role": QuestionRole.CONTROL,
        }
    )


BUILDERS: dict[str, Builder] = {
    "argmax": build_argmax,
    "argmin": build_argmin,
    "rank_k": build_rank_k,
    "read_value": build_read_value,
    "difference": build_difference,
    "percent_change": build_percent_change,
    "count_above": build_count_above,
    "trend_period": build_trend_period,
    "unanswerable": build_unanswerable,
    "control": build_control,
}


def build_question(spec: ChartSpec, question_type: str) -> QuestionTemplate | None:
    """The question of `question_type` for `spec`, or None if it would be ambiguous."""
    rng = make_rng(derive_seed(spec_seed(spec), question_type))
    return BUILDERS[question_type](spec, rng)


def question_templates(spec: ChartSpec) -> list[QuestionTemplate]:
    """Every main question type that can be asked unambiguously about `spec`."""
    built = (build_question(spec, t) for t in QUESTION_TYPES[spec.subtype])
    return [t for t in built if t is not None]
