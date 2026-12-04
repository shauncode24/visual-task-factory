"""A second, deliberately simple implementation of every chart answer (spec §5.3).

Plain Python only. Must not import vtf.plugins.charts.groundtruth.
"""

from __future__ import annotations


def _values(spec: dict, params: dict) -> list[float]:
    return list(spec["series"][params["series"]])


def reference_answer(spec: dict, question_type: str, params: dict) -> object:
    if question_type == "unanswerable":
        return "NOT_ANSWERABLE"
    kind = params.get("template", question_type)
    values = _values(spec, params)
    cats = spec["categories"]
    pairs = list(zip(cats, values))

    if kind == "argmax":
        best = pairs[0]
        for pair in pairs[1:]:
            if pair[1] > best[1]:
                best = pair
        return best[0]
    if kind == "argmin":
        best = pairs[0]
        for pair in pairs[1:]:
            if pair[1] < best[1]:
                best = pair
        return best[0]
    if kind == "rank_k":
        ranked = sorted(pairs, key=lambda p: p[1], reverse=True)
        return ranked[params["k"] - 1][0]
    if kind == "read_value":
        return dict(pairs)[params["category"]]
    if kind == "difference":
        lookup = dict(pairs)
        a, b = lookup[params["category_a"]], lookup[params["category_b"]]
        return a - b if a >= b else b - a
    if kind == "percent_change":
        lookup = dict(pairs)
        a, b = lookup[params["category_a"]], lookup[params["category_b"]]
        return (b - a) / a * 100
    if kind == "count_above":
        count = 0
        for v in values:
            if v > params["threshold"]:
                count += 1
        return count
    if kind == "trend_period":
        worst_index, worst_step = None, None
        for i in range(len(values) - 1):
            step = values[i + 1] - values[i]
            if worst_step is None or step < worst_step:
                worst_index, worst_step = i, step
        return cats[worst_index] + " to " + cats[worst_index + 1]
    raise ValueError(kind)
