"""The rules behind the model reliability card: where a model can be trusted.

Fixed rules on stored accuracy, no judgement and no LLM. A skill is rated from
its 95% Wilson interval, so a small sample can never earn a strong rating.
"""

from __future__ import annotations

import pandas as pd

from vtf.analysis.stats import grouped_accuracy, wilson_ci

MIN_N = 10  # fewer scored questions than this and no rating is given
RELIABLE_FROM = 0.70  # reliable: the interval starts at or above this
UNRELIABLE_BELOW = 0.60  # unreliable: the interval ends below this

RULES = {
    "min_n": MIN_N,
    "reliable_from": RELIABLE_FROM,
    "unreliable_below": UNRELIABLE_BELOW,
    "text": (
        f"Reliable: at least {MIN_N} questions and the 95% interval starts at "
        f"{round(100 * RELIABLE_FROM)}% or higher. Unreliable: at least {MIN_N} questions and "
        f"the interval ends below {round(100 * UNRELIABLE_BELOW)}%. Mixed: anything else. "
        f"Fewer than {MIN_N} questions: not rated."),
}

# (column of the frame, label of the kind, families it applies to)
KINDS = (("subtype", "scene type", None), ("question_type", "question", ("charts",)))


def verdict(k: int, n: int) -> str:
    """reliable | unreliable | mixed | too_few, from k correct of n scored."""
    if n < MIN_N:
        return "too_few"
    low, high = wilson_ci(k, n)
    if low >= RELIABLE_FROM:
        return "reliable"
    if high < UNRELIABLE_BELOW:
        return "unreliable"
    return "mixed"


def skill_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Accuracy and verdict per model on clean main images, by scene type and question.

    Question types are listed for charts only: for shape scenes they repeat the scene type.
    """
    if frame.empty:
        return pd.DataFrame()
    clean = frame[(frame["role"] == "main") & (frame["factor_name"] == "clean")
                  & (frame["condition"] == "image")]
    parts = []
    for column, kind, families in KINDS:
        part = clean if families is None else clean[clean["family"].isin(families)]
        if part.empty:
            continue
        table = grouped_accuracy(part, ["model", "family", column])
        parts.append(table.rename(columns={column: "key"}).assign(kind=kind))
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    out = out[out["n"] > 0].reset_index(drop=True)
    out["verdict"] = [verdict(int(k), int(n)) for k, n in zip(out["k"], out["n"])]
    return out
