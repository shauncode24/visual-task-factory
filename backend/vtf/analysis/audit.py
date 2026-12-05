"""The audit loop (spec §3.4, §12.3): list suspect items, record human decisions."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.logging import log_event
from vtf.core.pipeline import PIPELINE_PREFIX
from vtf.core.schemas import AuditStatus, QuestionRole, ResponseStatus

MIN_MODELS = 2  # "every model failed" needs at least two models to have answered
DECISIONS = (AuditStatus.KEEP, AuditStatus.FIX, AuditStatus.REMOVE)


def _latest_responses(
    session: Session, run_ids: list[str] | None
) -> dict[tuple[str, str], dict[str, db.Response]]:
    """(question, condition) -> model -> its latest graded response."""
    chosen = (db.Response.eval_run_id.in_(run_ids) if run_ids is not None
              else db.Response.eval_run_id.not_like(f"{PIPELINE_PREFIX}%"))
    rows = session.scalars(
        select(db.Response)
        .where(db.Response.status != ResponseStatus.API_ERROR.value, chosen)
        .order_by(db.Response.attempt_index, db.Response.created_at)
    ).all()
    latest: dict[tuple[str, str], dict[str, db.Response]] = {}
    for row in rows:
        latest.setdefault((row.question_id, row.condition), {})[row.model_id] = row
    return latest


def audit_queue(session: Session, run_ids: list[str] | None = None) -> list[dict]:
    """Items that every answering model failed, and every control failure.

    Without `run_ids`, every run except pipeline runs.
    """
    latest = _latest_responses(session, run_ids)
    ids = {question_id for question_id, _ in latest}
    rows = session.execute(
        select(db.Question, db.Scene)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(db.Question.id.in_(ids))
    ).all()
    questions = {q.id: (q, s) for q, s in rows}
    queue = []
    for (question_id, condition), by_model in latest.items():
        question, scene = questions[question_id]
        failed = sorted(m for m, r in by_model.items() if not r.is_correct)
        reasons = []
        if len(by_model) >= MIN_MODELS and len(failed) == len(by_model):
            reasons.append("all_fail")
        if question.role == QuestionRole.CONTROL.value and failed:
            reasons.append("control_failure")
        if not reasons:
            continue
        queue.append({
            "question_id": question_id,
            "condition": condition,
            "why": "+".join(reasons),
            "family": scene.family,
            "question_type": question.question_type,
            "role": question.role,
            "difficulty": question.difficulty,
            "factor": f"{scene.factor_name}={scene.factor_level}" if scene.factor_name else "clean",
            "group_id": scene.group_id,
            "scene_id": scene.id,
            "image_path": scene.image_path,
            "question": question.question_text,
            "expected": question.expected_answer_json,
            "answers": "; ".join(
                f"{m}: {by_model[m].parsed_answer}" for m in sorted(by_model)),
            "models_answered": len(by_model),
            "audit_status": question.audit_status,
        })
    return sorted(queue, key=lambda i: (
        i["family"], i["question_type"], i["group_id"], i["factor"], i["condition"]))


def record_decision(
    session: Session, question_id: str, *, reviewer: str, decision: str, reason: str
) -> None:
    """Write the decision to `audit_log` with before/after, then update the status."""
    if not reviewer.strip() or not reason.strip():
        raise ValueError("a decision needs a reviewer and a reason")
    status = AuditStatus(decision)
    if status not in DECISIONS:
        raise ValueError(f"decision must be one of {[d.value for d in DECISIONS]}")
    question = session.get(db.Question, question_id)
    if question is None:
        raise ValueError(f"no question {question_id}")
    before = {"audit_status": question.audit_status, "question": question.question_text,
              "expected_answer": question.expected_answer_json}
    after = {**before, "audit_status": status.value}
    session.add(db.AuditLog(
        item_type="question", item_id=question_id, reviewer=reviewer.strip(),
        decision=status.value, reason=reason.strip(), before_json=before, after_json=after))
    question.audit_status = status.value
    session.commit()
    log_event("audit", question_id=question_id, decision=status.value, reviewer=reviewer.strip(),
              reason=reason.strip())


def manual_fixes_markdown(session: Session) -> str:
    """`docs/MANUAL_FIXES.md`, written from the audit log."""
    entries = session.scalars(select(db.AuditLog).order_by(db.AuditLog.id)).all()
    lines = ["# Manual fixes and audit decisions", "",
             "Generated from the `audit_log` table. Each entry: what, why, before and after.", ""]
    for e in entries:
        lines += [
            f"## {e.id}. {e.item_type} `{e.item_id}`: {e.decision}", "",
            f"- **Reviewer:** {e.reviewer} ({e.created_at:%Y-%m-%d %H:%M} UTC)",
            f"- **Why:** {e.reason}",
            f"- **Question:** {(e.before_json or {}).get('question')}",
            f"- **Expected answer:** {(e.before_json or {}).get('expected_answer')}",
            f"- **Before:** audit_status `{(e.before_json or {}).get('audit_status')}`",
            f"- **After:** audit_status `{(e.after_json or {}).get('audit_status')}`", ""]
    return "\n".join(lines)
