"""Browsing: the image grid, single items, failures, stored data, images, review."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.analysis.audit import audit_queue, manual_fixes_markdown, record_decision
from vtf.analysis.failures import label_failures
from vtf.api import items, schemas
from vtf.api.deps import (
    clean,
    forget_cached_frames,
    get_session,
    image_url,
    model_label,
    responses,
)
from vtf.api.runs import MAIN_ID, resolve
from vtf.core import config, db
from vtf.core.pipeline import resolve_image_path
from vtf.core.schemas import Condition
from vtf.jobs.settings import SUBTYPE_LABELS

router = APIRouter(prefix="/api")
_SHA = re.compile(r"[0-9a-f]{64}")
Outcome = Literal["right", "wrong", "failed_call", "not_asked", "rejected"]


def _scene_rows(session: Session, dataset_ids: list[str]) -> list[tuple]:
    """(scene, question or None) of the datasets, grouped by minimal pair."""
    return session.execute(
        select(db.Scene, db.Question)
        .outerjoin(db.Question, db.Question.scene_id == db.Scene.id)
        .where(db.Scene.dataset_id.in_(dataset_ids))
        .order_by(db.Scene.family, db.Scene.dataset_id, db.Scene.group_id,
                  db.Scene.factor_name.is_not(None), db.Scene.factor_name, db.Question.id)).all()


def _matches_outcome(card: dict, outcome: str, wanted_model: str | None) -> bool:
    if outcome == "rejected":
        return card["rejected"]
    if card["rejected"]:
        return False
    answers = [a for a in card["answers"] if wanted_model in (None, a["model"])]
    if outcome == "not_asked":
        return not answers
    if outcome == "failed_call":
        return any(a["status"] == "api_error" for a in answers)
    graded = [a for a in answers if a["status"] != "api_error"]
    if outcome == "right":
        return bool(graded) and all(a["correct"] for a in graded)
    return any(a["correct"] is False for a in graded)


@router.get("/explore", response_model=schemas.ExplorePage)
def explore(
    run: str = MAIN_ID,
    model: str | None = None,
    outcome: Outcome | None = None,
    family: str | None = None,
    subtype: str | None = None,
    question_type: str | None = None,
    difficulty: str | None = None,
    factor: str | None = Query(None, description="A visual change, 'clean', or 'changed'"),
    role: str | None = None,
    label: str | None = Query(None, description="A failure label, such as perception"),
    knob: str | None = Query(None, description="A breakpoint knob (with role=staircase)"),
    needs_review: bool = False,
    condition: Condition = Condition.IMAGE,
    page: int = Query(1, ge=1),
    page_size: int = Query(48, ge=1, le=200),
    session: Session = Depends(get_session),
):
    """Every image of the run, filtered. Breakpoint-search images only with role=staircase."""
    ref = resolve(session, run)
    stairs = role == "staircase"
    datasets = ref.stair_datasets if stairs else ref.datasets
    run_ids = ref.stair_runs if stairs else ref.eval_runs
    latest = items.latest_by_key(session.scalars(
        select(db.Response).where(db.Response.eval_run_id.in_(run_ids))).all())
    models = sorted({m for _, m, _ in latest})
    queue = items.review_ids(session, ref)
    labelled: set[str] = set()
    if label:
        frame = responses(session, ref.eval_runs)
        if not frame.empty:
            if model:
                frame_ids = set(frame[frame["model"] == model]["response_id"])
            else:
                frame_ids = set(frame["response_id"])
            by_response = dict(zip(frame["response_id"], frame["question_id"]))
            labelled = {by_response[i] for i, result in label_failures(frame)
                        if i in frame_ids and label in (result.primary, *result.secondary)}
    cards, facets = [], {"family": set(), "subtype": set(), "question_type": set(),
                         "difficulty": set(), "factor": set(), "role": set(), "knob": set()}
    for scene, question in _scene_rows(session, datasets):
        scene_role = question.role if question else items.role_of(scene)
        card = {
            "scene_id": scene.id, "question_id": question.id if question else None,
            "image_url": image_url(scene.image_sha256), "family": scene.family,
            "subtype": scene.subtype,
            "subtype_label": SUBTYPE_LABELS.get(scene.subtype, scene.subtype),
            "difficulty": scene.difficulty, "factor": scene.factor_name or "clean",
            "factor_label": items.factor_label(scene), "role": scene_role,
            "question_type": question.question_type if question else None,
            "question": question.question_text if question else None,
            "expected": question.expected_answer_json if question else None,
            "answers": items.card_answers(latest, question.id, models, condition.value)
            if question else [],
            "rejected": not scene.accepted, "reject_reason": scene.reject_reason,
            "needs_review": bool(question and question.id in queue
                                 and question.audit_status == "unreviewed"),
            "audit_status": question.audit_status if question else None,
            "knob": next(iter((scene.config_json or {}).get("knobs") or {}), None),
        }
        for name, values in facets.items():
            if card[name]:
                values.add(card[name])
        wanted = {"family": family, "subtype": subtype, "question_type": question_type,
                  "difficulty": difficulty, "role": role, "knob": knob}
        if any(value and card[name] != value for name, value in wanted.items()):
            continue
        if factor == "changed" and card["factor"] == "clean":
            continue
        if factor and factor != "changed" and card["factor"] != factor:
            continue
        if needs_review and not card["needs_review"]:
            continue
        if label and card["question_id"] not in labelled:
            continue
        if outcome and not _matches_outcome(card, outcome, model):
            continue
        # Each model has its own breakpoint images: keep only the ones it was asked.
        if stairs and model and not any(a["model"] == model for a in card["answers"]):
            continue
        cards.append(card)
    start = (page - 1) * page_size
    return clean({"run": ref.id, "total": len(cards), "page": page, "page_size": page_size,
                  "items": cards[start:start + page_size],
                  "facets": {"model": models,
                             **{k: sorted(v) for k, v in facets.items()}}})


@router.get("/items/{question_id}", response_model=schemas.Item)
def get_item(question_id: str, run: str = MAIN_ID, session: Session = Depends(get_session)):
    return items.item(session, resolve(session, run), question_id)


@router.get("/failures")
def failures(
    run: str = MAIN_ID,
    model: str | None = None,
    family: str | None = None,
    subtype: str | None = None,
    question_type: str | None = None,
    difficulty: str | None = None,
    factor: str | None = None,
    role: str | None = None,
    condition: str | None = None,
    status: str | None = None,
    label: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    ref = resolve(session, run)
    frame = responses(session, ref.eval_runs)
    if frame.empty:
        return {"run": ref.id, "total": 0, "items": []}
    shas = dict(session.execute(select(db.Scene.id, db.Scene.image_sha256).where(
        db.Scene.dataset_id.in_(ref.datasets))).all())
    rows = frame.set_index("response_id")
    out = []
    wanted = {"model": model, "family": family, "subtype": subtype,
              "question_type": question_type, "difficulty": difficulty, "factor_name": factor,
              "role": role, "condition": condition, "status": status}
    for response_id, result in label_failures(frame):
        r = rows.loc[response_id]
        if any(value and r[name] != value for name, value in wanted.items()):
            continue
        if label and label not in (result.primary, *result.secondary):
            continue
        out.append({
            "response_id": response_id, "question_id": r["question_id"],
            "scene_id": r["scene_id"], "image_url": image_url(shas.get(r["scene_id"])),
            "model": r["model"], "model_label": model_label(r["model"]),
            "condition": r["condition"], "family": r["family"], "subtype": r["subtype"],
            "question_type": r["question_type"], "difficulty": r["difficulty"],
            "factor": r["factor_name"], "role": r["role"], "status": r["status"],
            "expected": r["expected_answer"], "answer": r["parsed_answer"],
            "label": result.primary, "other_labels": result.secondary,
            "why": items.WHY.get(result.primary),
        })
    return clean({"run": ref.id, "total": len(out), "items": out[offset:offset + limit]})


@router.get("/failures/{response_id}")
def failure_detail(
    response_id: str, run: str = MAIN_ID, session: Session = Depends(get_session)
) -> dict:
    """The full item of one response: image, question, expected and actual answer,
    text-only result and changed versions."""
    row = session.get(db.Response, response_id)
    if row is None:
        raise HTTPException(404, f"There is no response {response_id}.")
    ref = resolve(session, run)
    if row.eval_run_id not in ref.all_runs:
        ref = resolve(session, row.eval_run_id.removesuffix("-stairs"))
    return {"response_id": response_id, "model": row.model_id,
            "item": items.item(session, ref, row.question_id)}


# --- Stored data -------------------------------------------------------------


@router.get("/datasets")
def datasets(session: Session = Depends(get_session)) -> list[dict]:
    counts = {(d, a): n for d, a, n in session.execute(
        select(db.Scene.dataset_id, db.Scene.accepted, func.count())
        .group_by(db.Scene.dataset_id, db.Scene.accepted))}
    return [{
        "id": d.id, "name": d.name, "seed": d.seed, "config": d.config_json,
        "generator_version": d.generator_version, "created_at": d.created_at.isoformat(),
        "source": (d.config_json or {}).get("source", "cli"),
        "accepted": counts.get((d.id, True), 0), "rejected": counts.get((d.id, False), 0),
    } for d in session.scalars(select(db.Dataset).order_by(db.Dataset.created_at))]


def _scene_summary(s: db.Scene) -> dict:
    return {"id": s.id, "dataset_id": s.dataset_id, "family": s.family, "subtype": s.subtype,
            "difficulty": s.difficulty, "role": items.role_of(s), "group_id": s.group_id,
            "factor": s.factor_name or "clean", "factor_level": s.factor_level,
            "seed": str(s.seed), "image_url": image_url(s.image_sha256),
            "accepted": s.accepted, "fidelity": s.fidelity_status,
            "reject_reason": s.reject_reason}


@router.get("/scenes")
def scenes(
    dataset: str | None = None,
    family: str | None = None,
    subtype: str | None = None,
    difficulty: str | None = None,
    factor: str | None = None,
    accepted: bool | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    chosen = [c for c in (
        db.Scene.dataset_id == dataset if dataset else None,
        db.Scene.family == family if family else None,
        db.Scene.subtype == subtype if subtype else None,
        db.Scene.difficulty == difficulty if difficulty else None,
        db.Scene.factor_name.is_(None) if factor == "clean"
        else db.Scene.factor_name == factor if factor else None,
        db.Scene.accepted.is_(accepted) if accepted is not None else None,
    ) if c is not None]
    total = session.scalar(select(func.count()).select_from(db.Scene).where(*chosen))
    rows = session.scalars(select(db.Scene).where(*chosen).order_by(db.Scene.id)
                           .limit(limit).offset(offset))
    return {"total": total, "items": [_scene_summary(s) for s in rows]}


def _question_summary(q: db.Question) -> dict:
    return {"id": q.id, "scene_id": q.scene_id, "question_type": q.question_type,
            "difficulty": q.difficulty, "role": q.role, "question": q.question_text,
            "answer_format": q.answer_format, "options": q.options_json,
            "expected_answer": q.expected_answer_json, "tolerance": q.tolerance,
            "audit_status": q.audit_status}


@router.get("/scenes/{scene_id}")
def scene(scene_id: str, session: Session = Depends(get_session)) -> dict:
    row = session.get(db.Scene, scene_id)
    if row is None:
        raise HTTPException(404, f"There is no scene {scene_id}.")
    found = session.scalars(select(db.Question).where(db.Question.scene_id == scene_id))
    return {**_scene_summary(row), "config": row.config_json, "spec": row.spec_json,
            "characteristics": row.characteristics_json,
            "generator_version": row.generator_version,
            "renderer_version": row.renderer_version,
            "library_versions": row.library_versions_json, "image_sha256": row.image_sha256,
            "fidelity_report": row.fidelity_report_json,
            "questions": [_question_summary(q) for q in found]}


@router.get("/questions")
def questions(
    dataset: str | None = None,
    family: str | None = None,
    question_type: str | None = None,
    difficulty: str | None = None,
    role: str | None = None,
    audit_status: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    chosen = [c for c in (
        db.Scene.dataset_id == dataset if dataset else None,
        db.Scene.family == family if family else None,
        db.Question.question_type == question_type if question_type else None,
        db.Question.difficulty == difficulty if difficulty else None,
        db.Question.role == role if role else None,
        db.Question.audit_status == audit_status if audit_status else None,
    ) if c is not None]
    base = select(db.Question, db.Scene).join(db.Scene, db.Question.scene_id == db.Scene.id)
    total = session.scalar(select(func.count()).select_from(db.Question).join(db.Scene)
                           .where(*chosen))
    rows = session.execute(base.where(*chosen).order_by(db.Question.id).limit(limit)
                           .offset(offset)).all()
    return {"total": total, "items": [
        {**_question_summary(q), "family": s.family, "dataset_id": s.dataset_id,
         "image_url": image_url(s.image_sha256)} for q, s in rows]}


@router.get("/images/{sha256}.png", response_class=FileResponse)
def image(sha256: str, session: Session = Depends(get_session)):
    if not _SHA.fullmatch(sha256):
        raise HTTPException(404, "No such image.")
    path = config.DATA_DIR / "images" / f"{sha256}.png"
    if not path.exists():
        stored = session.scalar(select(db.Scene.image_path).where(
            db.Scene.image_sha256 == sha256).limit(1))
        path = resolve_image_path(stored) if stored else None
    if path is None or not path.exists():
        raise HTTPException(404, "The image file is not on this computer. Re-run “Create images” "
                                 "with the same settings to draw it again.")
    return FileResponse(path, media_type="image/png",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


# --- Review (audit) ----------------------------------------------------------


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_ids: list[str] = Field(min_length=1, max_length=500)
    decision: Literal["keep", "fix", "remove"]
    reason: str = Field(min_length=1, max_length=2000)
    reviewer: str = Field(min_length=1, max_length=100)


@router.get("/audit")
def audit(run: str = MAIN_ID, session: Session = Depends(get_session)) -> dict:
    """Items every model got wrong and failed control questions, plus the decision log."""
    ref = resolve(session, run)
    queue = audit_queue(session, ref.eval_runs) if ref.eval_runs else []
    shas = dict(session.execute(select(db.Scene.id, db.Scene.image_sha256).where(
        db.Scene.dataset_id.in_(ref.datasets))).all())
    for entry in queue:
        entry["image_url"] = image_url(shas.get(entry["scene_id"]))
        entry.pop("image_path", None)
    log = session.scalars(select(db.AuditLog).order_by(db.AuditLog.id.desc()).limit(500))
    return clean({"run": ref.id, "queue": queue,
                  "unreviewed": sum(i["audit_status"] == "unreviewed" for i in queue),
                  "log": [{"id": a.id, "question_id": a.item_id, "reviewer": a.reviewer,
                           "decision": a.decision, "reason": a.reason, "before": a.before_json,
                           "after": a.after_json, "at": a.created_at.isoformat()} for a in log]})


@router.post("/audit")
def decide(body: Decision, session: Session = Depends(get_session)) -> dict:
    missing = [i for i in body.question_ids if session.get(db.Question, i) is None]
    if missing:
        raise HTTPException(404, f"Unknown question ids: {', '.join(missing[:5])}")
    if not body.reason.strip() or not body.reviewer.strip():
        raise HTTPException(422, "Give your name and a reason.")
    for question_id in body.question_ids:
        record_decision(session, question_id, reviewer=body.reviewer, decision=body.decision,
                        reason=body.reason)
    path = config.DOCS_DIR / "MANUAL_FIXES.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(manual_fixes_markdown(session), encoding="utf-8")
    forget_cached_frames()
    return {"recorded": len(body.question_ids), "decision": body.decision}
