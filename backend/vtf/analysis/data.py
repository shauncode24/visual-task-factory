"""Load stored responses with their question and scene attributes."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.stats import chance_baseline
from vtf.core import db
from vtf.core.schemas import AuditStatus


def load_responses(session: Session, run_ids: list[str]) -> pd.DataFrame:
    """One row per (question, model, condition): the latest attempt in the runs."""
    rows = session.execute(
        select(db.Response, db.Question, db.Scene)
        .join(db.Question, db.Response.question_id == db.Question.id)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(db.Response.eval_run_id.in_(run_ids),
               db.Question.audit_status != AuditStatus.REMOVE.value)
    ).all()
    records = []
    for response, question, scene in rows:
        records.append({
            "response_id": response.id,
            "run_id": response.eval_run_id,
            "model": response.model_id,
            "condition": response.condition,
            "attempt_index": response.attempt_index,
            "status": response.status,
            "is_correct": response.is_correct,
            "parsed_answer": response.parsed_answer,
            "latency_ms": response.latency_ms,
            "question_id": question.id,
            "question_type": question.question_type,
            "answer_format": question.answer_format,
            "role": question.role,
            "options": question.options_json,
            "params": question.params_json,
            "expected_answer": question.expected_answer_json,
            "tolerance": question.tolerance,
            "difficulty": question.difficulty,
            "audit_status": question.audit_status,
            "scene_id": scene.id,
            "family": scene.family,
            "subtype": scene.subtype,
            "group_id": scene.group_id,
            "factor_name": scene.factor_name or "clean",
            "factor_level": scene.factor_level or "clean",
            "spec": scene.spec_json,
            "chance": chance_baseline(
                question.answer_format, len(question.options_json or []) or None
            ),
        })
    frame = pd.DataFrame(records)
    if frame.empty:
        return frame
    frame = frame.sort_values("attempt_index").drop_duplicates(
        ["question_id", "model", "condition"], keep="last"
    )
    return frame.reset_index(drop=True)
