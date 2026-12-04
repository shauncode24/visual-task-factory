"""M3 hook for charts: expected answers and the text-twin (spec §5.3).

Answers are computed from the scene spec only, with NumPy. This module never
reads an image or a model response, and does not import the question module
or the renderer.
"""

from __future__ import annotations

import math

import numpy as np

from vtf.core.schemas import Answer, ChartSpec, QuestionTemplate

NOT_ANSWERABLE = "NOT_ANSWERABLE"
PERCENT_ROUNDING_PP = 0.5  # allowance for rounding a percentage


def _number(value: float) -> int | float:
    value = round(float(value), 4)
    return int(value) if value.is_integer() else value


def nice_step(span: float) -> float:
    """Major tick step: a 1-2-2.5-5 multiple giving about six intervals."""
    raw = span / 6
    magnitude = 10 ** math.floor(math.log10(raw))
    return next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)


def value_tolerance(spec: ChartSpec, values: list[float]) -> float:
    """Spec §5.3: exact when labels are shown and the values are whole numbers,
    else max(half a minor tick, 2% of the axis span). Minor tick = major / 5.

    The span is the spec's zero-baseline axis, so every minimal-pair sibling
    shares it.
    """
    labels_shown = spec.factors.get("value_labels", "shown") == "shown"
    if labels_shown and all(float(v).is_integer() for v in values):
        return 0.0
    if spec.y_min is None or spec.y_max is None:
        raise ValueError("numeric questions need a chart with axes")
    span = spec.y_max - spec.y_min
    return max(nice_step(span) / 10, 0.02 * span)


def percent_tolerance(a: float, b: float, value_tol: float) -> float:
    """Widest change in 100*(b-a)/a when a and b are each read within `value_tol`."""
    change = 100 * (b - a) / a
    if value_tol == 0:
        return PERCENT_ROUNDING_PP
    high = 100 * ((b + value_tol) / (a - value_tol) - 1)
    low = 100 * ((b - value_tol) / (a + value_tol) - 1)
    return round(max(high - change, change - low, PERCENT_ROUNDING_PP), 4)


def compute_answer(spec: ChartSpec, q: QuestionTemplate) -> Answer:
    kind = str(q.params.get("template", q.question_type))
    if q.question_type == "unanswerable":
        if q.params.get("category") in spec.categories:
            raise ValueError("an unanswerable question names a category in the chart")
        return Answer(value=NOT_ANSWERABLE)

    values = np.asarray(spec.series[str(q.params["series"])], dtype=float)
    categories = spec.categories

    if kind in ("argmax", "argmin"):
        index = int(np.argmax(values) if kind == "argmax" else np.argmin(values))
        return Answer(value=categories[index])
    if kind == "rank_k":
        order = np.argsort(-values, kind="stable")
        return Answer(value=categories[int(order[int(q.params["k"]) - 1])])
    if kind == "read_value":
        value = values[categories.index(str(q.params["category"]))]
        return Answer(value=_number(value), tolerance=value_tolerance(spec, [value]))
    if kind == "difference":
        a = values[categories.index(str(q.params["category_a"]))]
        b = values[categories.index(str(q.params["category_b"]))]
        return Answer(value=_number(abs(a - b)), tolerance=value_tolerance(spec, [a, b]))
    if kind == "percent_change":
        a = values[categories.index(str(q.params["category_a"]))]
        b = values[categories.index(str(q.params["category_b"]))]
        tol = percent_tolerance(a, b, value_tolerance(spec, [a, b]))
        return Answer(value=_number(100 * (b - a) / a), tolerance=tol)
    if kind == "count_above":
        return Answer(value=int(np.sum(values > float(q.params["threshold"]))))
    if kind == "trend_period":
        i = int(np.argmin(np.diff(values)))
        return Answer(value=f"{categories[i]} to {categories[i + 1]}")
    raise ValueError(f"unknown chart question type {q.question_type!r}")


def _format(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def serialize_for_text(spec: ChartSpec) -> str:
    """The exact data as text (spec §5.3.1): title, axis labels, categories, values."""
    kind = {"bar": "bar", "grouped_bar": "grouped bar", "line": "line", "pie": "pie"}
    lines = [f"Chart: {spec.title}", f"Type: {kind[spec.subtype]} chart"]
    if spec.subtype == "pie":
        lines.append("Each slice's share is its value divided by the total.")
    lines += [f"Categories: {spec.x_label}", f"Values: {spec.y_label}"]
    if len(spec.series) == 1:
        values = next(iter(spec.series.values()))
        lines += [f"{c}: {_format(v)}" for c, v in zip(spec.categories, values)]
    else:
        lines.append(" | ".join([spec.x_label, *spec.series]))
        for i, category in enumerate(spec.categories):
            row = [category, *(_format(values[i]) for values in spec.series.values())]
            lines.append(" | ".join(row))
    return "\n".join(lines)
