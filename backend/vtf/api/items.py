"""One image and question, with everything that produced each number about it."""

from __future__ import annotations

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.audit import audit_queue
from vtf.analysis.failures import classify
from vtf.api.deps import clean, image_url, model_label
from vtf.api.runs import RunRef
from vtf.core import db
from vtf.core.schemas import AnswerFormat, Condition, ResponseStatus
from vtf.evaluation.grading import extract_answer
from vtf.evaluation.prompts import PROMPT_VERSION, build_prompt
from vtf.jobs.problems import redact
from vtf.jobs.settings import FACTOR_LABELS, SUBTYPE_LABELS, pipeline_options

WHY = {
    "perception": "Right when given the same data as text, wrong from the image: a problem of "
                  "seeing.",
    "reasoning": "Wrong from the image and from the same data as text: a problem of thinking, "
                 "not seeing.",
    "anomaly": "Right from the image but wrong from the same data as text, which is unusual.",
    "adjacent_confusion": "Picked the next value in the ranking: a near miss.",
    "value_misread": "Read a value wrongly.",
    "hallucination": "Gave an answer although the image does not contain it.",
    "false_abstain": "Said it could not be answered, although it can.",
    "unparseable": "The reply contained no readable answer.",
    "refused": "The model refused to answer.",
    "api_error": "The call failed. It is not counted as a wrong answer.",
    "unattributed": "Wrong, and no simple rule explains why.",
}
GRADING_METHOD = {
    "json": "read from the JSON in the reply",
    "fallback": "no usable JSON; read from the text by a fixed rule",
    "none": "no answer found",
}


def factor_label(scene: db.Scene) -> str:
    if not scene.factor_name:
        return "Original"
    return FACTOR_LABELS.get(scene.factor_name, scene.factor_name)


def role_of(scene: db.Scene) -> str:
    return (scene.config_json or {}).get("role", "main")


def latest_by_key(rows: list[db.Response]) -> dict[tuple[str, str, str], db.Response]:
    """(question, model, condition) -> its latest attempt."""
    ordered = sorted(rows, key=lambda r: (r.attempt_index, r.created_at))
    return {(r.question_id, r.model_id, r.condition): r for r in ordered}


def card_answers(latest: dict, question_id: str, models: list[str], condition: str) -> list[dict]:
    out = []
    for model in models:
        if row := latest.get((question_id, model, condition)):
            out.append({"model": model, "model_label": model_label(model),
                        "answer": row.parsed_answer, "status": row.status,
                        "correct": row.is_correct})
    return out


def _prompt(question: db.Question, condition: str) -> str:
    twin = question.text_twin if condition == Condition.TEXT_TWIN.value else None
    return build_prompt(question.question_text, question.options_json, text_twin=twin)


def _attempt(question: db.Question, row: db.Response, why: str | None) -> dict:
    method = "none"
    if row.raw_response is not None:
        method = extract_answer(row.raw_response, AnswerFormat(question.answer_format),
                                question.options_json)[1]
    return {
        "response_id": row.id, "run_id": row.eval_run_id, "attempt": row.attempt_index,
        "condition": row.condition, "status": row.status, "answer": row.parsed_answer,
        "correct": row.is_correct, "prompt": _prompt(question, row.condition),
        "image_sent": row.condition == Condition.IMAGE.value, "raw_reply": row.raw_response,
        "error": redact(row.error_message),
        "graded_by": "not graded: the call failed" if row.status == "api_error"
        else GRADING_METHOD[method],
        "why": why, "latency_ms": row.latency_ms, "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens, "asked_at": row.created_at.isoformat(),
    }


def _labels(scene: db.Scene, question: db.Question, row: db.Response, twin: db.Response | None):
    graded_twin = twin is not None and twin.status != ResponseStatus.API_ERROR.value
    result = classify(
        {"status": row.status, "parsed_answer": row.parsed_answer,
         "expected_answer": question.expected_answer_json, "condition": row.condition,
         "is_correct": row.is_correct, "question_type": question.question_type,
         "params": question.params_json or {}, "spec": scene.spec_json,
         "answer_format": question.answer_format},
        bool(twin.is_correct) if graded_twin else None)
    return [] if result is None else [result.primary, *result.secondary]


def _model_answers(
    scene: db.Scene, question: db.Question, rows: list[db.Response], twins: dict[str, db.Response]
) -> list[dict]:
    by_model: dict[str, list[db.Response]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: (r.condition, r.attempt_index, r.created_at)):
        by_model[row.model_id].append(row)
    out = []
    for model, mine in sorted(by_model.items()):
        images = [r for r in mine if r.condition == Condition.IMAGE.value]
        latest = images[-1] if images else None
        labels = _labels(scene, question, latest, twins.get(model)) if latest else []
        if latest is None:
            verdict = "not_asked"
        elif latest.status == ResponseStatus.API_ERROR.value:
            verdict = "no_answer"
        else:
            verdict = "right" if latest.is_correct else "wrong"
        why = " ".join(WHY[label] for label in labels if label in WHY) or None
        out.append({
            "model": model, "model_label": model_label(model), "verdict": verdict, "why": why,
            "labels": labels,
            "attempts": [_attempt(question, r, why if r is latest else None) for r in mine],
        })
    return out


def _steps(scene: db.Scene, question: db.Question) -> list[dict]:
    """"How was this produced?", in pipeline order."""
    report = scene.fidelity_report_json
    return [
        {"title": "1. Settings and seed",
         "summary": f"{SUBTYPE_LABELS.get(scene.subtype, scene.subtype)}, {scene.difficulty}, "
                    f"seed {scene.seed}. The same seed and versions give the same data.",
         "data": {"seed": str(scene.seed), "dataset": scene.dataset_id,
                  "config": scene.config_json, "generator_version": scene.generator_version,
                  "renderer_version": scene.renderer_version,
                  "library_versions": scene.library_versions_json}},
        {"title": "2. Source data",
         "summary": "The exact data the image was drawn from.",
         "data": {"spec": scene.spec_json, "characteristics": scene.characteristics_json,
                  "visual_change": {scene.factor_name: scene.factor_level}
                  if scene.factor_name else None}},
        {"title": "3. Image checks",
         "summary": "The picture was measured by computer vision and compared with the source "
                    f"data: {scene.fidelity_status or 'not reached'}.",
         "data": {"accepted": scene.accepted, "reject_reason": scene.reject_reason,
                  "image_sha256": scene.image_sha256, "report": report}},
        {"title": "4. Correct answer",
         "summary": "Computed by code from the source data, never from the image and never by "
                    "an AI.",
         "data": {"question_type": question.question_type, "answer_format": question.answer_format,
                  "parameters": question.params_json,
                  "expected_answer": question.expected_answer_json,
                  "tolerance": question.tolerance, "answer_hash": question.answer_hash}},
        {"title": "5. What the model received",
         "summary": f"Prompt template {PROMPT_VERSION}, identical for every model, with the image "
                    "(or, for the text-only comparison, the data as text). No answers, seeds or "
                    "settings.",
         "data": {"image_prompt": _prompt(question, Condition.IMAGE.value),
                  "text_only_prompt": _prompt(question, Condition.TEXT_TWIN.value)
                  if question.text_twin else None}},
        {"title": "6. Reply and grading",
         "summary": "Each model's raw reply is kept unchanged and graded by fixed rules; see "
                    "the answers above.",
         "data": {"rules": "Read the JSON answer (or a strict fallback), normalise it, compare it "
                           "with the correct answer. Failed calls are never graded."}},
    ]


def item(session: Session, ref: RunRef, question_id: str) -> dict:
    question = session.get(db.Question, question_id)
    if question is None:
        raise HTTPException(404, f"There is no question {question_id}.")
    scene = session.get(db.Scene, question.scene_id)
    group = session.execute(
        select(db.Scene, db.Question)
        .outerjoin(db.Question, db.Question.scene_id == db.Scene.id)
        .where(db.Scene.dataset_id == scene.dataset_id, db.Scene.group_id == scene.group_id)
        .order_by(db.Scene.factor_name.is_not(None), db.Scene.factor_name)).all()
    ids = [q.id for _, q in group if q is not None]
    rows = session.scalars(select(db.Response).where(
        db.Response.question_id.in_(ids), db.Response.eval_run_id.in_(ref.all_runs))).all()
    latest = latest_by_key(rows)
    mine = [r for r in rows if r.question_id == question.id]
    # the text-only answer to the clean question applies to every changed version
    clean_ids = {q.id for s, q in group if q is not None and s.factor_name is None
                 and q.question_type == question.question_type}
    twins = {model: r for (qid, model, condition), r in latest.items()
             if qid in clean_ids and condition == Condition.TEXT_TWIN.value}
    models = sorted({r.model_id for r in rows})
    siblings = [{
        "scene_id": s.id, "question_id": q.id if q else None, "factor": s.factor_name or "clean",
        "factor_label": factor_label(s), "image_url": image_url(s.image_sha256),
        "current": s.id == scene.id,
        "answers": card_answers(latest, q.id, models, Condition.IMAGE.value) if q else [],
    } for s, q in group]
    reviews = session.scalars(select(db.AuditLog).where(db.AuditLog.item_id == question.id)
                              .order_by(db.AuditLog.id)).all()
    return clean({
        "run": ref.id, "question_id": question.id, "scene_id": scene.id,
        "image_url": image_url(scene.image_sha256), "question": question.question_text,
        "options": question.options_json, "expected": question.expected_answer_json,
        "family": scene.family, "subtype_label": SUBTYPE_LABELS.get(scene.subtype, scene.subtype),
        "question_type": question.question_type, "difficulty": question.difficulty,
        "role": question.role, "factor_label": factor_label(scene),
        "audit_status": question.audit_status,
        "models": _model_answers(scene, question, mine, twins),
        "steps": _steps(scene, question), "siblings": siblings,
        "reviews": [{"reviewer": r.reviewer, "decision": r.decision, "reason": r.reason,
                     "at": r.created_at.isoformat()} for r in reviews],
        "promise": pipeline_options()["promise"],
    })


def review_ids(session: Session, ref: RunRef) -> set[str]:
    return {i["question_id"] for i in audit_queue(session, ref.eval_runs)} if ref.eval_runs else set()
