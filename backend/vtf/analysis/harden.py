"""Where to aim a hard set: just below a model's breakpoints, and at its unreliable skills.

Pure planning from stored results (no database writes, no rendering, no model calls).
`vtf.harden_run` turns the plan into verified scenes.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import pandas as pd

from vtf.analysis.reliability import skill_table

LEVELS_PER_KNOB = 4  # the level just easier than the threshold, then the next harder ones


@dataclass(frozen=True)
class KnobTarget:
    knob: str
    levels: tuple[float, ...]
    reason: str


@dataclass(frozen=True)
class SkillTarget:
    """An unreliable skill: a scene type, or a question type across the scene types that have it."""

    family: str
    subtype: str | None
    question_type: str | None
    label: str
    reason: str


@dataclass(frozen=True)
class Skipped:
    what: str
    reason: str


def _position(levels: Sequence[float], value: float) -> float | None:
    """Fractional index of `value` among levels ordered easy to hard (either direction)."""
    for i in range(len(levels) - 1):
        a, b = levels[i], levels[i + 1]
        if (value - a) * (value - b) <= 0 and a != b:
            return i + (value - a) / (b - a)
    return None


def levels_near(levels: Sequence[float], threshold: float | None, status: str) -> tuple[float, ...]:
    """The levels to ask about, easy to hard; empty when there is nothing to aim at.

    A found threshold: the level just easier than it and those beyond it. A model that never
    failed: the hardest levels, which it was not shown to fail at. Near chance: nothing,
    since there is no breakpoint to sit below.
    """
    if status.startswith("never failed"):
        return tuple(levels[-LEVELS_PER_KNOB:])
    if status.startswith("indistinguishable") or threshold is None:
        return ()
    position = _position(levels, threshold)
    if position is None:  # outside the levels shown: the nearest end
        position = 0.0 if abs(threshold - levels[0]) < abs(threshold - levels[-1]) \
            else float(len(levels) - 1)
    start = math.floor(position)
    return tuple(levels[start:start + LEVELS_PER_KNOB])


def knob_targets(
    breakpoints: pd.DataFrame, model: str, levels_of: Callable[[str], Sequence[float]],
    labels: dict[str, str] | None = None,
) -> tuple[list[KnobTarget], list[Skipped]]:
    """One target per breakpoint search of the model."""
    targets, skipped = [], []
    rows = breakpoints[breakpoints["model"] == model] if not breakpoints.empty else breakpoints
    for r in (rows.to_dict("records") if not rows.empty else []):
        name = (labels or {}).get(r["knob"], r["knob"])
        levels = levels_near(levels_of(r["knob"]), r["threshold"], r["status"])
        if not levels:
            skipped.append(Skipped(name, "no breakpoint to aim below: " + r["status"]))
            continue
        where = ("its hardest levels" if r["status"].startswith("never failed")
                 else f"the breakpoint at about {round(r['threshold'], 1):g}")
        targets.append(KnobTarget(r["knob"], levels, f"{name}: {where}"))
    return targets, skipped


def skill_targets(
    frame: pd.DataFrame, model: str, names: dict[str, str] | None = None
) -> list[SkillTarget]:
    """The model's unreliable scene types and chart question types (see `analysis.reliability`)."""
    table = skill_table(frame)
    if table.empty:
        return []
    weak = table[(table["model"] == model) & (table["verdict"] == "unreliable")]
    out = []
    for r in weak.to_dict("records"):
        is_scene = r["kind"] == "scene type"
        label = (names or {}).get(r["key"], r["key"])
        out.append(SkillTarget(
            family=r["family"], subtype=r["key"] if is_scene else None,
            question_type=None if is_scene else r["key"], label=label,
            reason=f"{label}: {r['k']} of {r['n']} right, rated unreliable"))
    return out
