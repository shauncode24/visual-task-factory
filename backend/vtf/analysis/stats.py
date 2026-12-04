"""Statistics (spec §3.7): Wilson CI, exact McNemar, Holm, chance baselines,
grouped accuracy. API failures are never counted as wrong answers."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.stats import binom

from vtf.core.schemas import AnswerFormat, ResponseStatus

Z95 = 1.959963984540054


def wilson_ci(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for k successes in n trials (0..1 when n = 0)."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    return float(min(1.0, 2 * binom.cdf(min(b, c), n, 0.5)))


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def chance_baseline(answer_format: str, n_options: int | None = None) -> float:
    """Choice = 1/k, yes/no = 0.5; numeric, integer and NOT_ANSWERABLE = 0.

    Numeric answers have no finite option set, so guessing scores (about) zero.
    """
    fmt = AnswerFormat(answer_format)
    if fmt is AnswerFormat.CHOICE:
        if not n_options:
            raise ValueError("choice questions need their number of options")
        return 1 / n_options
    if fmt is AnswerFormat.YES_NO:
        return 0.5
    return 0.0


def chance_corrected(accuracy: float, chance: float) -> float:
    """(accuracy - chance) / (1 - chance)."""
    if chance >= 1:
        raise ValueError("chance must be below 1")
    return (accuracy - chance) / (1 - chance)


def indistinguishable_from_chance(k: int, n: int, chance: float = 0.5) -> bool:
    """True if the Wilson CI of k/n includes the chance rate (spec §6.2)."""
    low, high = wilson_ci(k, n)
    return low <= chance <= high


def grouped_accuracy(frame: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Accuracy per group with k, n, Wilson CI and chance.

    `frame` needs columns `status`, `is_correct`, `chance` and the `by` columns.
    Strict accuracy counts unparseable and refused answers as wrong; parsed
    accuracy leaves them out. `api_error` rows are excluded from both and
    reported in their own column.
    """
    rows = []
    groups = frame.groupby(list(by), dropna=False, sort=True) if by else [((), frame)]
    for key, group in groups:
        key = key if isinstance(key, tuple) else (key,)
        graded = group[group["status"] != ResponseStatus.API_ERROR.value]
        completed = graded[graded["status"] == ResponseStatus.COMPLETED.value]
        k = int((graded["is_correct"] == True).sum())  # noqa: E712 (nullable column)
        n = len(graded)
        low, high = wilson_ci(k, n)
        accuracy = k / n if n else float("nan")
        chance = float(graded["chance"].mean()) if n else float("nan")
        rows.append({
            **dict(zip(by, key)),
            "k": k,
            "n": n,
            "accuracy": accuracy,
            "ci_low": low,
            "ci_high": high,
            "n_parsed": len(completed),
            "accuracy_parsed": (
                int((completed["is_correct"] == True).sum()) / len(completed)  # noqa: E712
                if len(completed) else float("nan")
            ),
            "chance": chance,
            "chance_corrected": chance_corrected(accuracy, chance) if n else float("nan"),
            "unparseable": int((group["status"] == ResponseStatus.UNPARSEABLE.value).sum()),
            "refused": int((group["status"] == ResponseStatus.REFUSED.value).sum()),
            "api_errors": int((group["status"] == ResponseStatus.API_ERROR.value).sum()),
        })
    return pd.DataFrame(rows)


def paired_bootstrap_ci(
    clean: Sequence[bool], variant: Sequence[bool], *, seed: int = 0, resamples: int = 4000
) -> tuple[float, float]:
    """95% CI of the paired accuracy difference (variant - clean)."""
    diffs = np.asarray(variant, dtype=float) - np.asarray(clean, dtype=float)
    if diffs.size == 0:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    means = rng.choice(diffs, size=(resamples, diffs.size), replace=True).mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))
