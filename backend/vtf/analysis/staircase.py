"""E4 breakpoint staircase (spec §6.1) and the psychometric cross-check.

Pure functions: the caller injects `ask_and_grade(level, trial_index) -> bool`,
which generates a validated question at that level, asks it and grades it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import curve_fit

TARGET = 0.707  # where a 2-down/1-up staircase converges


@dataclass
class Trial:
    index: int
    level: float
    level_index: int
    correct: bool


@dataclass
class StaircaseResult:
    trials: list[Trial] = field(default_factory=list)
    reversals: list[float] = field(default_factory=list)
    threshold: float | None = None


def run_staircase(
    levels: Sequence[float],
    ask_and_grade: Callable[[float, int], bool],
    *,
    max_trials: int = 30,
    stop_reversals: int = 8,
    average_last: int = 6,
) -> StaircaseResult:
    """2-down/1-up over `levels` (ordered easiest -> hardest), exactly as spec §6.1."""
    result = StaircaseResult()
    idx, streak, last_direction = 0, 0, None
    for trial in range(1, max_trials + 1):
        correct = bool(ask_and_grade(levels[idx], trial))
        result.trials.append(Trial(trial, levels[idx], idx, correct))
        if correct:
            streak += 1
            if streak == 2:
                idx = min(idx + 1, len(levels) - 1)
                streak = 0
                if last_direction == "easier":
                    result.reversals.append(levels[idx])
                last_direction = "harder"
        else:
            idx = max(idx - 1, 0)
            streak = 0
            if last_direction == "harder":
                result.reversals.append(levels[idx])
            last_direction = "easier"
        if len(result.reversals) >= stop_reversals:
            break
    if result.reversals:
        result.threshold = float(np.mean(result.reversals[-average_last:]))
    return result


def _psychometric(x: np.ndarray, a: float, b: float, chance: float) -> np.ndarray:
    return chance + (1 - chance) / (1 + np.exp(-(a + b * x)))


def fit_psychometric(
    levels: Sequence[float],
    correct: Sequence[bool],
    *,
    chance: float = 0.0,
    target: float = TARGET,
    transform: Callable[[float], float] = math.log,
) -> dict:
    """Logistic fit of accuracy on transform(level); the level at `target` accuracy.

    Accuracy rises with the transformed level (for example a larger gap). Returns
    None for the crossing if the fit fails or never reaches the target.
    """
    x = np.array([transform(level) for level in levels], dtype=float)
    y = np.asarray(correct, dtype=float)
    out = {"a": None, "b": None, "crossing": None, "n": int(len(y))}
    if len(set(x.tolist())) < 2 or len(set(y.tolist())) < 2:
        return out
    try:
        (a, b), _ = curve_fit(
            lambda xs, a, b: _psychometric(xs, a, b, chance), x, y, p0=(0.0, 1.0), maxfev=10000
        )
    except (RuntimeError, ValueError):
        return out
    out.update(a=float(a), b=float(b))
    share = (target - chance) / (1 - chance)
    if b != 0 and 0 < share < 1:
        crossing = (math.log(share / (1 - share)) - a) / b
        inverse = math.exp if transform is math.log else (lambda v: v)
        out["crossing"] = float(inverse(crossing))
    return out
