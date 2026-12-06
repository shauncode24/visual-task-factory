"""Writes every result table of `results/` from the stored data (E1-E5, E7).

Nothing here calls a model. Conventions: image condition unless stated, strict
scoring (unparseable and refused count as wrong), `api_error` never counted,
removed audit items left out.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.data import load_responses
from vtf.analysis.effects import factor_effects
from vtf.analysis.failures import decomposition, label_failures, write_failures
from vtf.analysis.staircase import fit_psychometric, run_staircase
from vtf.analysis.stats import (
    grouped_accuracy,
    holm,
    indistinguishable_from_chance,
    mcnemar_exact,
    paired_bootstrap_ci,
    wilson_ci,
)
from vtf.core import db
from vtf.core.pipeline import PIPELINE_PREFIX
from vtf.core.registry import get_plugin

STAIRCASE_ROLE = "staircase"
DIFFICULTY_ORDER = ("easy", "medium", "hard")
# knob -> (family, chance, transform of the level for the logistic fit, plug-in knob)
KNOB_INFO = {
    "top2_gap_pct": ("charts", 1 / 6, math.log, "top2_gap_pct"),
    "category_load": ("charts", 0.0, math.log, "category_load"),
    "containment_margin_px": ("spatial", 0.5, math.log, "containment_margin_px"),
    "top2_gap_pct_nolabels": ("charts", 1 / 6, math.log, "top2_gap_pct"),
    "category_load_nolabels": ("charts", 0.0, math.log, "category_load"),
}
_ACCOUNT_ID = re.compile(r"\borg_[A-Za-z0-9]+")


def accuracy_table(frame: pd.DataFrame) -> pd.DataFrame:
    """E1: clean main scenes, per model at several levels of detail."""
    clean = frame[(frame["role"] == "main") & (frame["factor_name"] == "clean")]
    levels = {
        "overall": [],
        "family": ["family"],
        "subtype": ["family", "subtype"],
        "question_type": ["family", "question_type"],
        "difficulty": ["family", "difficulty"],
    }
    tables = []
    for name, columns in levels.items():
        table = grouped_accuracy(clean, ["model", "condition", *columns])
        tables.append(table.assign(grouping=name))
    out = pd.concat(tables, ignore_index=True)
    first = ["grouping", "model", "condition", "family", "subtype", "question_type", "difficulty"]
    return out[[*first, *(c for c in out.columns if c not in first)]]


def factor_table(frame: pd.DataFrame) -> pd.DataFrame:
    """E2 per family (some factor names exist in both), Holm across all of a model's tests."""
    parts = [factor_effects(group).assign(family=family)
             for family, group in frame.groupby("family")]
    parts = [p for p in parts if "model" in p]
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    for _, index in out.groupby("model").groups.items():
        out.loc[index, "p_holm"] = holm(out.loc[index, "p_mcnemar"].tolist())
    return out[["family", *(c for c in out.columns if c != "family")]]


def decomposition_table(frame: pd.DataFrame) -> pd.DataFrame:
    """E3: perception / reasoning / anomaly per model, overall and per family."""
    parts = [decomposition(frame).assign(family="all")]
    parts += [decomposition(group).assign(family=family)
              for family, group in frame.groupby("family")]
    out = pd.concat(parts, ignore_index=True)
    bounds = [wilson_ci(int(r["count"]), int(r["n"])) for _, r in out.iterrows()]
    out["ci_low"] = [b[0] for b in bounds]
    out["ci_high"] = [b[1] for b in bounds]
    return out


def _sorted(table: pd.DataFrame, column: str) -> pd.DataFrame:
    """Stable file order whatever order the database returned the rows in."""
    return table if table.empty else table.sort_values(column, kind="stable", ignore_index=True)


def _paired(rows: pd.DataFrame, column: str, first: str, second: str) -> dict | None:
    """Paired accuracy of two values of `column` on the same questions."""
    graded = rows[rows["status"] != "api_error"]
    wide = graded.pivot_table(index="question_id", columns=column, values="is_correct",
                              aggfunc="first")
    if first not in wide or second not in wide:
        return None
    wide = wide[[first, second]].dropna().astype(bool)
    n = len(wide)
    if n == 0:
        return None
    a, b = wide[first], wide[second]
    low, high = paired_bootstrap_ci(b.tolist(), a.tolist())
    only_a, only_b = int((a & ~b).sum()), int((b & ~a).sum())
    return {"n_pairs": n, "k_first": int(a.sum()), "acc_first": a.mean(),
            "k_second": int(b.sum()), "acc_second": b.mean(),
            "difference": a.mean() - b.mean(), "ci_low": low, "ci_high": high,
            "first_only": only_a, "second_only": only_b,
            "p_mcnemar": mcnemar_exact(only_a, only_b)}


def _holm_column(rows: list[dict]) -> pd.DataFrame:
    out = pd.DataFrame(rows)
    if not out.empty:
        out["p_holm"] = holm(out["p_mcnemar"].tolist())
    return out


def _clean_main(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[(frame["role"] == "main") & (frame["factor_name"] == "clean")]


def model_comparison_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Models against each other on the same clean main images (exact McNemar, Holm)."""
    clean = _clean_main(frame)
    clean = clean[clean["condition"] == "image"]
    rows = []
    for family, group in clean.groupby("family"):
        for first, second in combinations(sorted(group["model"].unique()), 2):
            if result := _paired(group, "model", first, second):
                rows.append({"family": family, "first": first, "second": second, **result})
    return _holm_column(rows)


def image_vs_text_table(frame: pd.DataFrame) -> pd.DataFrame:
    """E3 on independent items: image against text-twin on the same clean question."""
    clean = _clean_main(frame)
    rows = []
    for (model, family), group in clean.groupby(["model", "family"]):
        if result := _paired(group, "condition", "text_twin", "image"):
            wrong_image = result["n_pairs"] - result["k_second"]
            rows.append({"model": model, "family": family, "first": "text_twin",
                         "second": "image", **result, "image_failures": wrong_image,
                         "perception": result["first_only"],
                         "reasoning": wrong_image - result["first_only"],
                         "anomaly": result["second_only"]})
    return _holm_column(rows)


def controls_table(frame: pd.DataFrame) -> pd.DataFrame:
    """E5: control pass rate, and hallucination rate on unanswerable questions."""
    image = frame[(frame["condition"] == "image")
                  & frame["role"].isin(["control", "unanswerable"])]
    table = grouped_accuracy(image, ["model", "family", "role"])
    rows = []
    for _, r in table.iterrows():
        control = r["role"] == "control"
        k = int(r["k"] if control else r["n"] - r["k"])
        low, high = wilson_ci(k, int(r["n"]))
        rows.append({
            "model": r["model"], "family": r["family"],
            "metric": "control_pass_rate" if control else "hallucination_rate",
            "k": k, "n": int(r["n"]), "rate": k / r["n"] if r["n"] else float("nan"),
            "ci_low": low, "ci_high": high, "api_errors": int(r["api_errors"]),
            "note": ("'no' is defensible for a shape that does not exist (audit)"
                     if not control and r["family"] == "spatial" else ""),
        })
    return pd.DataFrame(rows)


def _difference_ci(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float]:
    """Newcombe interval for p1 - p2 of two independent proportions."""
    p1, p2 = k1 / n1, k2 / n2
    low1, high1 = wilson_ci(k1, n1)
    low2, high2 = wilson_ci(k2, n2)
    return (p1 - p2 - math.hypot(p1 - low1, high2 - p2),
            p1 - p2 + math.hypot(high1 - p1, p2 - low2))


def cross_family_table(frame: pd.DataFrame) -> pd.DataFrame:
    """E7: charts minus spatial accuracy per model on clean main images."""
    clean = frame[(frame["role"] == "main") & (frame["factor_name"] == "clean")
                  & (frame["condition"] == "image")]
    table = grouped_accuracy(clean, ["model", "family"]).set_index(["model", "family"])
    rows = []
    for model in sorted({m for m, _ in table.index}):
        if (model, "charts") not in table.index or (model, "spatial") not in table.index:
            continue
        c, s = table.loc[(model, "charts")], table.loc[(model, "spatial")]
        if not c["n"] or not s["n"]:  # every call failed in one family
            continue
        low, high = _difference_ci(int(c["k"]), int(c["n"]), int(s["k"]), int(s["n"]))
        rows.append({
            "model": model,
            "charts_k": int(c["k"]), "charts_n": int(c["n"]), "charts_acc": c["accuracy"],
            "spatial_k": int(s["k"]), "spatial_n": int(s["n"]), "spatial_acc": s["accuracy"],
            "gap_charts_minus_spatial": c["accuracy"] - s["accuracy"],
            "ci_low": low, "ci_high": high,
        })
    return pd.DataFrame(rows)


def difficulty_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Step 10.7: does accuracy fall from easy to hard? All main images."""
    main = frame[(frame["role"] == "main") & (frame["condition"] == "image")]
    table = grouped_accuracy(main, ["model", "family", "difficulty"])
    table["monotonic"] = False
    for _, index in table.groupby(["model", "family"]).groups.items():
        values = table.loc[index].set_index("difficulty")["accuracy"]
        ordered = [values[d] for d in DIFFICULTY_ORDER if d in values.index]
        table.loc[index, "monotonic"] = all(a >= b for a, b in zip(ordered, ordered[1:]))
    return table


def breakpoint_tables(
    session: Session, run_ids: list[str] | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """E4: replay each stored staircase for its reversals, and fit a logistic curve.

    Without `run_ids`, every staircase except those of pipeline runs.
    """
    chosen = (db.StaircaseTrial.eval_run_id.in_(run_ids) if run_ids is not None
              else db.StaircaseTrial.eval_run_id.not_like(f"{PIPELINE_PREFIX}%"))
    trials = session.scalars(select(db.StaircaseTrial).where(chosen).order_by(
        db.StaircaseTrial.model_id, db.StaircaseTrial.knob, db.StaircaseTrial.trial_index)).all()
    series: dict[tuple[str, str], list[db.StaircaseTrial]] = {}
    for t in trials:
        series.setdefault((t.model_id, t.knob), []).append(t)
    summary = []
    for (model, knob), items in series.items():
        family, chance, transform, plugin_knob = KNOB_INFO[knob]
        levels = get_plugin(family).knobs[plugin_knob].levels
        answers = [t.correct for t in items]
        replay = run_staircase(levels, lambda level, i: answers[i - 1], max_trials=len(answers))
        fit = fit_psychometric([t.level for t in items], answers, chance=chance,
                               transform=transform)
        k, n = sum(answers), len(answers)
        low, high = wilson_ci(k, n)
        crossing = fit["crossing"]
        in_range = crossing is not None and min(levels) <= crossing <= max(levels)
        if k == n:
            status = "never failed: beyond the hardest level"
        elif chance == 0.5 and indistinguishable_from_chance(k, n):
            status = "indistinguishable from chance"
        elif len(replay.reversals) < 6:
            status = "weak: fewer than 6 reversals"
        else:
            status = "ok"
        summary.append({
            "model": model, "knob": knob, "trials": n, "correct": k,
            "accuracy": k / n, "ci_low": low, "ci_high": high,
            "reversals": len(replay.reversals),
            "threshold": None if k == n else replay.threshold,
            "fit_level_at_70pct": crossing if in_range else None,
            "easiest_level": levels[0], "hardest_level": levels[-1], "status": status,
        })
    detail = [{"model": t.model_id, "knob": t.knob, "trial": t.trial_index, "level": t.level,
               "correct": t.correct, "response_id": t.response_id} for t in trials]
    return pd.DataFrame(summary), pd.DataFrame(detail)


def failure_table(frame: pd.DataFrame) -> pd.DataFrame:
    rows = frame.set_index("response_id")
    out = []
    for response_id, result in label_failures(frame):
        r = rows.loc[response_id]
        out.append({
            "response_id": response_id, "model": r["model"], "condition": r["condition"],
            "family": r["family"], "subtype": r["subtype"], "question_type": r["question_type"],
            "role": r["role"], "difficulty": r["difficulty"],
            "factor": r["factor_name"], "level": r["factor_level"],
            "expected": r["expected_answer"], "parsed": r["parsed_answer"],
            "status": r["status"], "primary_label": result.primary,
            "secondary_labels": ";".join(result.secondary),
            "question_id": r["question_id"], "scene_id": r["scene_id"],
        })
    return pd.DataFrame(out)


def metrics(
    session: Session, run_ids: list[str] | None = None, dataset_ids: list[str] | None = None
) -> dict:
    """Step 9.8: generation, validation, call, failure and latency counts.

    Without ids, everything except what pipeline runs created.
    """
    if dataset_ids is None:
        dataset_ids = [d.id for d in session.scalars(select(db.Dataset))
                       if (d.config_json or {}).get("source") != "pipeline"]
    scenes = session.scalars(select(db.Scene).where(db.Scene.dataset_id.in_(dataset_ids))).all()
    datasets: dict = {}
    for s in scenes:
        d = datasets.setdefault(s.dataset_id, {"generated": 0, "accepted": 0, "rejected": 0,
                                               "reject_reasons": Counter(),
                                               "fidelity_checked": 0, "fidelity_passed": 0})
        d["generated"] += 1
        d["accepted" if s.accepted else "rejected"] += 1
        if not s.accepted:
            d["reject_reasons"][(s.reject_reason or "").split(":")[0]] += 1
        d["fidelity_checked"] += s.fidelity_status is not None
        d["fidelity_passed"] += s.fidelity_status == "passed"
    chosen = (db.Response.eval_run_id.in_(run_ids) if run_ids is not None
              else db.Response.eval_run_id.not_like(f"{PIPELINE_PREFIX}%"))
    responses = session.scalars(select(db.Response).where(chosen)).all()
    models: dict = {}
    for model in sorted({r.model_id for r in responses}):
        rows = [r for r in responses if r.model_id == model]
        latency = pd.Series([r.latency_ms for r in rows
                             if r.status != "api_error" and r.latency_ms is not None])
        errors = sum(r.status == "api_error" for r in rows)
        models[model] = {
            "stored_calls": len(rows), "api_errors": errors,
            "api_failure_rate": errors / len(rows),
            "statuses": Counter(r.status for r in rows),
            "latency_ms_median": float(latency.median()) if len(latency) else None,
            "latency_ms_p95": float(latency.quantile(0.95)) if len(latency) else None,
            "input_tokens": sum(r.input_tokens or 0 for r in rows),
            "output_tokens": sum(r.output_tokens or 0 for r in rows),
        }
    decisions = session.scalars(select(db.AuditLog)).all()
    return {"datasets": datasets, "models": models,
            "audit": {"decisions": len(decisions),
                      "by_decision": Counter(a.decision for a in decisions)}}


def analyze(
    session: Session, run_ids: list[str], out: Path, *,
    staircase_runs: list[str] | None = None, dataset_ids: list[str] | None = None,
) -> dict[str, int]:
    """Write every table; returns file name -> rows.

    A pipeline run passes its staircase run and datasets to keep its tables its own.
    """
    frame = load_responses(session, run_ids)
    if frame.empty:
        raise ValueError(f"no responses in runs {run_ids}")
    frame = frame[frame["role"] != STAIRCASE_ROLE]
    write_failures(session, frame)
    breakpoints, trials = breakpoint_tables(session, staircase_runs)
    tables = {
        "accuracy.csv": accuracy_table(frame),
        "factor_effects.csv": factor_table(frame),
        "decomposition.csv": decomposition_table(frame),
        "breakpoints.csv": breakpoints,
        "staircase_trials.csv": trials,
        "controls.csv": controls_table(frame),
        "cross_family.csv": cross_family_table(frame),
        "model_comparison.csv": model_comparison_table(frame),
        "image_vs_text.csv": image_vs_text_table(frame),
        "difficulty.csv": difficulty_table(frame),
        "failures.csv": _sorted(failure_table(frame), "response_id"),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out / name, index=False)
    scoped = None if dataset_ids is None else [*run_ids, *(staircase_runs or [])]
    (out / "metrics.json").write_text(
        json.dumps(metrics(session, scoped, dataset_ids), indent=2), encoding="utf-8")
    return {name: len(table) for name, table in tables.items()}


def export_responses(session: Session, run_ids: list[str], fmt: str, out: Path) -> Path:
    """Every stored attempt of the runs, with its question; account ids redacted."""
    rows = session.execute(
        select(db.Response, db.Question, db.Scene)
        .join(db.Question, db.Response.question_id == db.Question.id)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(db.Response.eval_run_id.in_(run_ids))
        .order_by(db.Response.eval_run_id, db.Response.id)
    ).all()
    records = [{
        "response_id": r.id, "run_id": r.eval_run_id, "model": r.model_id,
        "condition": r.condition, "attempt": r.attempt_index, "status": r.status,
        "is_correct": r.is_correct, "parsed_answer": r.parsed_answer,
        "raw_response": r.raw_response,
        "error": _ACCOUNT_ID.sub("org_<redacted>", r.error_message) if r.error_message else None,
        "latency_ms": r.latency_ms, "input_tokens": r.input_tokens,
        "output_tokens": r.output_tokens, "created_at": r.created_at.isoformat(),
        "question_id": q.id, "question": q.question_text, "question_type": q.question_type,
        "role": q.role, "options": q.options_json, "expected_answer": q.expected_answer_json,
        "tolerance": q.tolerance, "audit_status": q.audit_status,
        "scene_id": s.id, "dataset_id": s.dataset_id, "family": s.family, "subtype": s.subtype,
        "difficulty": s.difficulty, "group_id": s.group_id, "factor": s.factor_name or "clean",
        "factor_level": s.factor_level or "clean", "seed": str(s.seed),
        "image_sha256": s.image_sha256, "spec": s.spec_json,
    } for r, q, s in rows]
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"responses.{fmt}"
    if fmt == "json":
        path.write_text(json.dumps(records, indent=1), encoding="utf-8")
    elif fmt == "csv":
        frame = pd.DataFrame(records)
        for column in ("options", "spec"):
            frame[column] = frame[column].map(lambda v: None if v is None else json.dumps(v))
        frame.to_csv(path, index=False)
    else:
        raise ValueError("format must be csv or json (pdf is a later step)")
    return path
