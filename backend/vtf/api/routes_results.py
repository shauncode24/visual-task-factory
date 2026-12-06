"""Overview, result tables (E1-E5), export and the PDF report."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.analysis.report import (
    breakpoint_tables,
    controls_table,
    decomposition_table,
    export_responses,
    factor_table,
    image_vs_text_table,
    metrics,
)
from vtf.analysis.stats import grouped_accuracy
from vtf.api import card, pdf, schemas, story
from vtf.api.deps import clean, get_session, image_url, model_label, records, responses
from vtf.api.runs import MAIN_ID, resolve
from vtf.core import config, db
from vtf.core.registry import get_plugin
from vtf.jobs.settings import KNOB_LABELS
from vtf.staircase_run import KNOBS, plugin_knob

router = APIRouter(prefix="/api")
GROUPS = ("model", "condition", "family", "subtype", "question_type", "difficulty", "role",
          "factor_name", "factor_level")


@router.get("/overview")
def overview(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    ref = resolve(session, run)
    datasets = [*ref.datasets, *ref.stair_datasets]
    data = metrics(session, ref.all_runs, datasets)
    generated = sum(d["generated"] for d in data["datasets"].values())
    accepted = sum(d["accepted"] for d in data["datasets"].values())
    calls = sum(m["stored_calls"] for m in data["models"].values())
    errors = sum(m["api_errors"] for m in data["models"].values())
    questions = session.scalar(
        select(func.count()).select_from(db.Question).join(db.Scene)
        .where(db.Scene.dataset_id.in_(datasets)))
    return clean({
        "run": ref.id, "name": ref.name,
        "totals": {"images": generated, "accepted": accepted, "rejected": generated - accepted,
                   "questions": questions, "calls": calls, "failed_calls": errors},
        "validation_pass_rate": accepted / generated if generated else None,
        "api_failure_rate": errors / calls if calls else None,
        "datasets": data["datasets"],
        "models": [{"model": m, "label": model_label(m), **v} for m, v in data["models"].items()],
    })


@router.get("/results/summary", response_model=schemas.Summary)
def summary(run: str = MAIN_ID, session: Session = Depends(get_session)):
    return clean(story.summary(session, resolve(session, run)))


@router.get("/results/reliability")
def reliability(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    """One card per model: what to use it for, what to avoid, and where it stops being reliable."""
    return clean(card.reliability(session, resolve(session, run)))


@router.get("/results/accuracy")
def accuracy(
    run: str = MAIN_ID,
    group_by: str = Query("model", description=f"Comma-separated: {', '.join(GROUPS)}"),
    condition: str = "image",
    role: str = "main",
    factor: str = Query("clean", description="'clean', a visual change, or 'all'"),
    model: str | None = None,
    family: str | None = None,
    subtype: str | None = None,
    question_type: str | None = None,
    difficulty: str | None = None,
    session: Session = Depends(get_session),
) -> dict:
    """Accuracy with k, n, 95% Wilson interval, chance and failed calls. The defaults
    (clean main images) match `results/accuracy.csv`."""
    by = [g.strip() for g in group_by.split(",") if g.strip()]
    if unknown := set(by) - set(GROUPS):
        raise HTTPException(422, f"Cannot group by {sorted(unknown)}; use {', '.join(GROUPS)}.")
    ref = resolve(session, run)
    frame = responses(session, ref.eval_runs)
    wanted = {"condition": condition, "role": role, "factor_name": factor, "model": model,
              "family": family, "subtype": subtype, "question_type": question_type,
              "difficulty": difficulty}
    for column, value in wanted.items():
        if value and value != "all" and not frame.empty:
            frame = frame[frame[column] == value]
    table = grouped_accuracy(frame, by) if not frame.empty else frame
    return {"run": ref.id, "group_by": by, "filters": wanted, "rows": records(table)}


@router.get("/experiments/factor-effects")
def factor_effects(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    ref = resolve(session, run)
    frame = responses(session, ref.eval_runs)
    return {"run": ref.id, "rows": records(factor_table(frame)) if not frame.empty else []}


@router.get("/experiments/decomposition")
def decomposition(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    ref = resolve(session, run)
    frame = responses(session, ref.eval_runs)
    if frame.empty:
        return {"run": ref.id, "rows": [], "image_vs_text": []}
    return {"run": ref.id, "rows": records(decomposition_table(frame)),
            "image_vs_text": records(image_vs_text_table(frame))}


@router.get("/experiments/controls")
def controls(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    ref = resolve(session, run)
    frame = responses(session, ref.eval_runs)
    return {"run": ref.id, "rows": records(controls_table(frame)) if not frame.empty else []}


@router.get("/experiments/breakpoints")
def breakpoints(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    """Thresholds, and every trial with its image, for drawing and checking the curve."""
    ref = resolve(session, run)
    table, trials = breakpoint_tables(session, ref.stair_runs)
    rows = records(trials)
    ids = [r["response_id"] for r in rows]
    found = {r: (q, sha, answer, expected) for r, q, sha, answer, expected in session.execute(
        select(db.Response.id, db.Response.question_id, db.Scene.image_sha256,
               db.Response.parsed_answer, db.Question.expected_answer_json)
        .join(db.Question, db.Response.question_id == db.Question.id)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(db.Response.id.in_(ids)))}
    for row in rows:
        question_id, sha, answer, expected = found[row["response_id"]]
        row.update(question_id=question_id, image_url=image_url(sha), answer=answer,
                   expected=expected,
                   model_label=model_label(row["model"]))
    knobs = []
    for name in sorted({r["knob"] for r in rows}):
        spec = get_plugin(KNOBS[name].family.value).knobs[plugin_knob(name)]
        knobs.append({"id": name, "label": KNOB_LABELS[name], "unit": spec.unit,
                      "levels_easy_to_hard": spec.levels})
    return {"run": ref.id, "rows": records(table), "trials": clean(rows), "knobs": knobs}


@router.get("/export/{run_id}.{fmt}", response_class=FileResponse)
def export(run_id: str, fmt: str, session: Session = Depends(get_session)):
    if fmt not in ("csv", "json"):
        raise HTTPException(404, "Export as .csv or .json; the report is /api/reports/<run>.pdf.")
    ref = resolve(session, run_id)
    if not ref.all_runs:
        raise HTTPException(409, "This run has no answers to export yet.")
    path = export_responses(session, ref.all_runs, fmt, config.DATA_DIR / "exports" / ref.id)
    return FileResponse(path, filename=f"vtf-{ref.id}.{fmt}",
                        media_type="text/csv" if fmt == "csv" else "application/json")


@router.get("/reports/{run_id}.pdf", response_class=FileResponse)
def report(run_id: str, session: Session = Depends(get_session)):
    ref = resolve(session, run_id)
    if not ref.eval_runs:
        raise HTTPException(409, "This run has no answers to report yet.")
    path = config.DATA_DIR / "exports" / ref.id / "report.pdf"
    pdf.write_report(story.summary(session, ref), path, card.reliability(session, ref))
    return FileResponse(path, filename=f"vtf-{ref.id}.pdf", media_type="application/pdf")
