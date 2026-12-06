"""The model reliability card: for each model, what it can be trusted to do.

Composed from the tables the results page already uses; every sentence is a
template filled from them, and every figure carries its n and 95% interval.
"""

from __future__ import annotations

import pandas as pd
from sqlalchemy.orm import Session

from vtf.analysis.reliability import RULES, skill_table
from vtf.analysis.stats import wilson_ci
from vtf.analysis.report import (
    breakpoint_tables,
    controls_table,
    factor_table,
    image_vs_text_table,
)
from vtf.api.deps import model_label, records, responses
from vtf.api.runs import RunRef
from vtf.api.story import ALPHA, KNOB_UNITS, LABELLED_KNOBS, partial_models
from vtf.jobs.settings import FACTOR_LABELS, KNOB_LABELS, SUBTYPE_LABELS

QUESTION_LABELS = {
    "argmax": "Finding the largest", "argmin": "Finding the smallest",
    "rank_k": "Ranking (second largest, third...)", "read_value": "Reading one value",
    "difference": "Difference between two values", "percent_change": "Percentage change",
    "count_above": "Counting items above a level", "trend_period": "Trend over a period",
}
FAMILY_NOUN = {"charts": "charts", "spatial": "shape scenes"}
SOURCES = {
    "skills": "accuracy.csv", "seeing": "image_vs_text.csv", "breakpoints": "breakpoints.csv",
    "checks": "controls.csv", "factors": "factor_effects.csv",
}


def _pct(value: float) -> str:
    return f"{round(100 * value)}%"


def _amount(value: float, unit: str) -> str:
    return f"{round(value, 1):g}{unit}" if unit.startswith("%") else f"{round(value, 1):g} {unit}"


def _skill(row: dict) -> dict:
    is_scene = row["kind"] == "scene type"
    area = (SUBTYPE_LABELS.get(row["key"], row["key"]) if is_scene
            else QUESTION_LABELS.get(row["key"], row["key"].replace("_", " ").capitalize()))
    if not is_scene:
        area += f" ({FAMILY_NOUN.get(row['family'], row['family'])})"
    text = (f"{area}: {row['k']} of {row['n']} right ({_pct(row['accuracy'])}, "
            f"95% range {_pct(row['ci_low'])} to {_pct(row['ci_high'])}; "
            f"chance {_pct(row['chance'])})")
    link = {"model": row["model"], "family": row["family"],
            "subtype" if is_scene else "question_type": row["key"]}
    return {"area": area, "kind": row["kind"], "family": row["family"], "k": row["k"],
            "n": row["n"], "accuracy": row["accuracy"], "ci_low": row["ci_low"],
            "ci_high": row["ci_high"], "chance": row["chance"], "verdict": row["verdict"],
            "text": text, "explore": link}


def _seeing(row: dict | None) -> dict | None:
    if row is None:
        return None
    p = row.get("p_holm")
    clear = p is not None and not pd.isna(p) and p < ALPHA
    failures = row["image_failures"]
    if failures == 0:
        text = f"No mistakes from the image on {row['n_pairs']} chart questions."
    else:
        text = (f"Of {failures} wrong chart answers from the image, {row['perception']} were "
                f"right from the same data as text (seeing) and {row['reasoning']} were not "
                f"(thinking). " + ("The gap between image and text is clear."
                                   if clear else "The gap between image and text is not clear "
                                   "with this many questions."))
    return {"failures": failures, "perception": row["perception"], "reasoning": row["reasoning"],
            "n_pairs": row["n_pairs"], "clear": clear, "text": text}


def _breakpoint(row: dict, hidden_twin: bool) -> dict:
    """`hidden_twin`: the same search was also run with the value labels hidden."""
    knob = row["knob"]
    unit = KNOB_UNITS.get(knob, "")
    name = KNOB_LABELS.get(knob, knob)
    status = row["status"]
    if status.startswith("never failed"):
        text = (f"never failed in {row['trials']} tries, even at "
                f"{_amount(row['hardest_level'], unit)}")
        threshold = None
    elif status.startswith("indistinguishable"):
        text, threshold = "no better than guessing, so there is no breakpoint", None
    elif row["threshold"] is None:
        text, threshold = "no breakpoint found", None
    else:
        threshold = row["threshold"]
        weak = ", weak estimate" if status.startswith("weak") else ""
        text = f"stops being reliable at about {_amount(threshold, unit)}{weak}"
    return {"knob": knob, "label": name, "text": f"{name}: {text} ({row['correct']} of "
            f"{row['trials']} right)", "threshold": threshold, "status": status,
            "trials": row["trials"], "correct": row["correct"], "weak": status != "ok",
            "may_read_numbers": knob in LABELLED_KNOBS and not hidden_twin}


def _check(rows: list[dict], metric: str, family: str | None) -> dict | None:
    mine = [r for r in rows if r["metric"] == metric and (family is None or r["family"] == family)]
    k, n = sum(r["k"] for r in mine), sum(r["n"] for r in mine)
    if not n:
        return None
    low, high = wilson_ci(k, n)
    return {"k": k, "n": n, "rate": k / n, "ci_low": low, "ci_high": high}


def _factors(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        p = r.get("p_holm")
        if p is None or pd.isna(p) or p >= ALPHA:
            continue
        label = FACTOR_LABELS.get(r["factor"], r["factor"])
        out.append({"factor": r["factor"], "family": r["family"], "delta": r["delta"],
                    "n_pairs": r["n_pairs"], "p_holm": p,
                    "text": f"{label} changed accuracy on {FAMILY_NOUN.get(r['family'], r['family'])}"
                            f" by {round(100 * r['delta'])} points ({r['n_pairs']} pairs)"})
    return out


def build(frame: pd.DataFrame, breakpoints: pd.DataFrame, partial: set[str]) -> list[dict]:
    """One card per model from the response frame and the breakpoint table."""
    if frame.empty:
        return []
    skills = records(skill_table(frame))
    seeing = records(image_vs_text_table(frame))
    checks = records(controls_table(frame))
    factors = records(factor_table(frame))
    stairs = records(breakpoints) if not breakpoints.empty else []
    ran = {m: {r["knob"] for r in stairs if r["model"] == m} for m in frame["model"].unique()}
    cards = []
    for model, group in frame.groupby("model"):
        failed = int((group["status"] == "api_error").sum())
        # a model with few answers is not rated: its small counts would mislead
        mine = [] if model in partial else [_skill(r) for r in skills if r["model"] == model]
        by_verdict = {v: [s for s in mine if s["verdict"] == v]
                      for v in ("reliable", "unreliable", "mixed", "too_few")}
        chart_seeing = next((r for r in seeing if r["model"] == model and r["family"] == "charts"),
                            None)
        mine_checks = [r for r in checks if r["model"] == model]
        cards.append({
            "model": model, "label": model_label(model), "partial": model in partial,
            "answers": len(group) - failed, "failed_calls": failed,
            "use_for": by_verdict["reliable"], "avoid": by_verdict["unreliable"],
            "mixed": by_verdict["mixed"], "not_rated": by_verdict["too_few"],
            "seeing": _seeing(chart_seeing),
            "breakpoints": [_breakpoint(r, f"{r['knob']}_nolabels" in ran[model])
                            for r in stairs if r["model"] == model],
            "controls": _check(mine_checks, "control_pass_rate", None),
            "invents_answers": _check(mine_checks, "hallucination_rate", "charts"),
            "clear_factors": _factors([r for r in factors if r["model"] == model]),
        })
    return cards


def reliability(session: Session, ref: RunRef) -> dict:
    frame = responses(session, ref.eval_runs)
    table, _ = breakpoint_tables(session, ref.stair_runs)
    partial = partial_models(frame) if not frame.empty else set()
    return {"run": ref.id, "name": ref.name, "rules": RULES, "sources": SOURCES,
            "cards": build(frame, table, partial)}
