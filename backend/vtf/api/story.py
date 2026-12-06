"""The results page: five questions, each with a templated one-sentence answer.

Every sentence is filled from the computed tables. A difference is called clear
only when its Holm-adjusted p-value is below 0.05.
"""

from __future__ import annotations

import pandas as pd
from sqlalchemy.orm import Session

from vtf.analysis.report import (
    breakpoint_tables,
    controls_table,
    factor_table,
    image_vs_text_table,
    model_comparison_table,
)
from vtf.analysis.stats import grouped_accuracy
from vtf.api.deps import model_label, records, responses
from vtf.api.runs import RunRef
from vtf.jobs.settings import FACTOR_LABELS, FAMILY_LABELS, KNOB_LABELS

ALPHA = 0.05
SMALL_SAMPLE = 20
PARTIAL_SHARE = 0.5  # a model with under half the answers of the fullest one is not compared


def _pct(value: float) -> str:
    return f"{round(100 * value)}%"


def _family(name: str) -> str:
    return FAMILY_LABELS.get(name, name).lower()


KNOB_UNITS = {"top2_gap_pct": "% of the tallest bar", "category_load": "bars",
              "containment_margin_px": "pixels",
              "top2_gap_pct_nolabels": "% of the tallest bar", "category_load_nolabels": "bars"}
LABELLED_KNOBS = ("top2_gap_pct", "category_load")
NOUNS = {"charts": "chart", "spatial": "shape-scene"}


def _small(n: int) -> str:
    return " (small sample)" if n < SMALL_SAMPLE else ""


def _clean_images(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[(frame["role"] == "main") & (frame["factor_name"] == "clean")
                 & (frame["condition"] == "image")]


def partial_models(frame: pd.DataFrame) -> set[str]:
    if frame.empty:
        return set()
    graded = frame[frame["status"] != "api_error"].groupby("model").size()
    counts = graded.reindex(frame["model"].unique(), fill_value=0)
    return set(counts[counts < PARTIAL_SHARE * counts.max()].index)


def accuracy_section(frame: pd.DataFrame, partial: set[str]) -> dict:
    clean = _clean_images(frame) if not frame.empty else frame
    rows, answers, notes = [], [], []
    if not clean.empty:
        table = grouped_accuracy(clean, ["family", "model"])
        table["partial"] = table["model"].isin(partial)
        table["small_sample"] = table["n"] < SMALL_SAMPLE
        rows = records(table.assign(model_label=table["model"].map(model_label)))
        comparisons = model_comparison_table(clean.assign(role="main"))
        for family, group in table[~table["partial"] & (table["n"] > 0)].groupby("family"):
            ranked = group.sort_values("accuracy", ascending=False)
            best = ranked.iloc[0]
            lead = (f"On {_family(family)}, {model_label(best['model'])} answered "
                    f"{best['k']} of {best['n']} ({_pct(best['accuracy'])}){_small(best['n'])}")
            if len(ranked) == 1:
                answers.append(lead + ".")
                continue
            second = ranked.iloc[1]
            pair = {best["model"], second["model"]}
            p_value = next((r["p_holm"] for r in records(comparisons)
                            if r["family"] == family and {r["first"], r["second"]} == pair), None)
            verdict = ("a clear difference" if p_value is not None and p_value < ALPHA
                       else "not a clear difference with this many questions")
            answers.append(f"{lead}, against {_pct(second['accuracy'])} for "
                           f"{model_label(second['model'])}: {verdict}.")
    notes += [f"{model_label(m)} answered only part of the questions, so it is not compared."
              for m in sorted(partial)]
    return {"id": "accuracy", "title": "Which model reads images best?",
            "answers": answers or ["No answers from images yet."], "notes": notes,
            "rows": rows, "examples": {"outcome": "wrong"}}


def seeing_section(frame: pd.DataFrame, partial: set[str]) -> dict:
    table = image_vs_text_table(frame) if not frame.empty else pd.DataFrame()
    answers, notes, rows = [], [], []
    if not table.empty:
        table = table[~table["model"].isin(partial)]
        rows = records(table.assign(model_label=table["model"].map(model_label)))
    for r in rows:
        if r["image_failures"] == 0:
            answers.append(f"{model_label(r['model'])} made no mistakes on "
                           f"{NOUNS.get(r['family'], r['family'])} images.")
            continue
        answers.append(
            f"{model_label(r['model'])}, {_family(r['family'])}: of {r['image_failures']} wrong "
            f"image answers, {r['perception']} were right from the same data as text (seeing) "
            f"and {r['reasoning']} were not (thinking).")
    if any(r["family"] == "spatial" for r in rows):
        notes.append("For shape scenes the text version needs geometry on coordinates, so it is "
                     "not an easier task; read this split for charts only.")
    return {"id": "seeing", "title": "When it fails, is it seeing or thinking?",
            "answers": answers or ["This run has no text-only comparison."], "notes": notes,
            "rows": rows, "examples": {"outcome": "wrong", "label": "perception"}}


def factors_section(frame: pd.DataFrame, partial: set[str]) -> dict:
    if not frame.empty:
        frame = frame[~frame["model"].isin(partial)]
    table = factor_table(frame) if not frame.empty else pd.DataFrame()
    rows = records(table)
    for r in rows:
        r["factor_label"] = FACTOR_LABELS.get(r["factor"], r["factor"])
        r["model_label"] = model_label(r["model"])
        r["clear"] = r["p_holm"] is not None and r["p_holm"] < ALPHA
        r["small_sample"] = r["n_pairs"] < SMALL_SAMPLE
    clear = [r for r in rows if r["clear"]]
    if not rows:
        answers = ["This run did not compare visual changes."]
    elif not clear:
        answers = ["No visual change had a clear effect on any model with this many images."]
    else:
        answers = [f"{r['factor_label']} changed {r['model_label']}'s accuracy on "
                   f"{_family(r['family'])} by {round(100 * r['delta'])} points "
                   f"({r['n_pairs']} pairs)." for r in clear]
    return {"id": "factors", "title": "What makes it fail?", "answers": answers, "notes": [],
            "rows": rows, "examples": {"outcome": "wrong", "changed": True}}


def breakpoint_section(session: Session, ref: RunRef) -> dict:
    summary, _ = breakpoint_tables(session, ref.stair_runs)
    rows = records(summary)
    answers = []
    for r in rows:
        r["knob_label"] = KNOB_LABELS.get(r["knob"], r["knob"])
        r["model_label"] = model_label(r["model"])
        start = f"{r['knob_label']}, {r['model_label']}: "
        if r["status"].startswith("indistinguishable"):
            r["threshold"] = r["fit_level_at_70pct"] = None  # no breakpoint to show
        if r["status"].startswith("never failed"):
            answers.append(start + f"never failed in {r['trials']} tries, even at the hardest "
                                   "level.")
        elif r["status"].startswith("indistinguishable"):
            answers.append(start + "no better than guessing, so there is no breakpoint to report.")
        else:
            weak = " (weak estimate)" if r["status"].startswith("weak") else ""
            value = ("not found" if r["threshold"] is None
                     else f"about {round(r['threshold'], 1):g} {KNOB_UNITS.get(r['knob'], '')}".strip())
            answers.append(start + f"stops being reliable at {value}{weak}.")
    return {"id": "breakpoints", "title": "Where does it stop being reliable?",
            "answers": answers or ["This run did not look for breakpoints."],
            "notes": ["Bar charts in this search show value labels, so a model may read the "
                      "numbers instead of comparing heights. A “value labels hidden” search "
                      "uses the same data without them."]
            if any(r["knob"] in LABELLED_KNOBS
                   and not any(o["model"] == r["model"] and o["knob"] == f"{r['knob']}_nolabels"
                               for o in rows) for r in rows) else [],
            "rows": rows, "examples": {"role": "staircase"}}


def invention_section(frame: pd.DataFrame) -> dict:
    table = controls_table(frame) if not frame.empty else pd.DataFrame()
    rows = records(table)
    answers, notes = [], []
    for r in rows:
        r["model_label"] = model_label(r["model"])
        r["small_sample"] = r["n"] < SMALL_SAMPLE
        if r["n"] == 0:
            continue
        if r["metric"] == "control_pass_rate":
            answers.append(f"{r['model_label']} passed {r['k']} of {r['n']} very easy control "
                           f"questions on {_family(r['family'])}.")
        elif r["family"] == "spatial":
            notes.append(f"{r['model_label']} answered {r['k']} of {r['n']} questions about a "
                         "missing shape; “no” is a defensible answer there, so this is not "
                         "counted as making things up.")
        else:
            answers.append(f"{r['model_label']} made up an answer to {r['k']} of {r['n']} "
                           f"unanswerable {NOUNS.get(r['family'], r['family'])} questions.")
    return {"id": "invention", "title": "Does it make things up?",
            "answers": answers or ["This run asked no control or unanswerable questions."],
            "notes": notes, "rows": rows, "examples": {"role": "unanswerable"}}


def summary(session: Session, ref: RunRef) -> dict:
    frame = responses(session, ref.eval_runs)
    partial = partial_models(frame)
    models = []
    if not frame.empty:
        for model, group in frame.groupby("model"):
            failed = int((group["status"] == "api_error").sum())
            models.append({"model": model, "label": model_label(model), "partial": model in partial,
                           "answers": len(group) - failed, "failed_calls": failed})
    return {"run": ref.id, "name": ref.name, "models": models, "sections": [
        accuracy_section(frame, partial), seeing_section(frame, partial), factors_section(frame, partial),
        breakpoint_section(session, ref), invention_section(frame)]}
