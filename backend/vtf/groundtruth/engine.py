"""M3 Ground-Truth Engine (spec §5.3).

Computes the expected answer from the scene spec only, through the plug-in's
`compute_answer` hook. It never reads an image or a model output, and does not
import the question engine.
"""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.logging import log_event
from vtf.core.plugin import FamilyPlugin
from vtf.core.schemas import (
    AnswerFormat,
    AnswerValue,
    GroundTruthRecord,
    QuestionRole,
    QuestionTemplate,
    parse_scene_spec,
)


def answer_hash(value: AnswerValue) -> str:
    """SHA-256 of the canonical answer JSON."""
    canonical = json.dumps({"answer": value}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def template_from_row(question: db.Question) -> QuestionTemplate:
    return QuestionTemplate(
        question_type=question.question_type,
        question=question.question_text,
        answer_format=AnswerFormat(question.answer_format),
        options=question.options_json,
        params=question.params_json or {},
        role=QuestionRole(question.role),
    )


def ground_truth_for(plugin: FamilyPlugin, scene: db.Scene, question: db.Question) -> GroundTruthRecord:
    spec = parse_scene_spec(scene.spec_json)
    answer = plugin.compute_answer(spec, template_from_row(question))
    return GroundTruthRecord(
        question_id=question.id,
        expected_answer=answer.value,
        tolerance=answer.tolerance,
        answer_hash=answer_hash(answer.value),
        text_twin=plugin.serialize_for_text(spec),
    )


def fill_ground_truth(session: Session, plugin: FamilyPlugin, dataset_id: str) -> int:
    """Store the ground truth of every question of the dataset that has none yet."""
    rows = session.execute(
        select(db.Question, db.Scene)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(
            db.Scene.dataset_id == dataset_id,
            db.Scene.family == plugin.name,
            db.Question.answer_hash.is_(None),
        )
    ).all()
    for question, scene in rows:
        record = ground_truth_for(plugin, scene, question)
        if question.answer_format == AnswerFormat.CHOICE.value and (
            record.expected_answer not in (question.options_json or [])
        ):
            raise ValueError(f"{question.id}: the expected answer is not an option")
        question.expected_answer_json = record.expected_answer
        question.tolerance = record.tolerance
        question.answer_hash = record.answer_hash
        question.text_twin = record.text_twin
    session.commit()
    log_event("questions", event="ground_truth", dataset_id=dataset_id, filled=len(rows))
    return len(rows)
