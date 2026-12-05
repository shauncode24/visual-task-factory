"""The audit queue and decision log (Phase 9)."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.audit import audit_queue, manual_fixes_markdown, record_decision
from vtf.analysis.data import load_responses
from vtf.core import db


def seed(session: Session, role: str, results: dict[str, bool | None], qid: str = "Q-1") -> None:
    session.add(db.Scene(
        id=f"S-{qid}", dataset_id="D-test", family="charts", subtype="bar", seed=1,
        difficulty="easy", config_json={}, generator_version="1", renderer_version="1",
        library_versions_json={}, group_id=f"G-{qid}", accepted=True))
    session.flush()
    session.add(db.Question(
        id=qid, scene_id=f"S-{qid}", question_type="argmax", difficulty="easy",
        question_text="Which?", answer_format="choice", options_json=["a", "b"], role=role,
        expected_answer_json="a"))
    if session.get(db.EvalRun, "RUN-a") is None:
        session.add(db.EvalRun(id="RUN-a", name="a", prompt_version="p1", config_json={},
                               status="completed"))
    for model, correct in results.items():
        if session.get(db.Model, model) is None:
            session.add(db.Model(id=model, provider="x", model_id=model, version_note="",
                                 is_free=True, config_json={}))
        session.flush()
        session.add(db.Response(
            id=f"R-{qid}-{model}", eval_run_id="RUN-a", question_id=qid, model_id=model,
            condition="image", attempt_index=0, is_correct=correct,
            status="api_error" if correct is None else "completed"))
    session.commit()


def test_queue_holds_all_fail_items_and_control_failures(db_session: Session) -> None:
    seed(db_session, "main", {"m1": False, "m2": False}, "Q-all")
    seed(db_session, "main", {"m1": False, "m2": True}, "Q-one")
    seed(db_session, "main", {"m1": False, "m2": None}, "Q-api")
    seed(db_session, "control", {"m1": False, "m2": True}, "Q-ctl")
    queued = {i["question_id"]: i["why"] for i in audit_queue(db_session)}
    assert queued == {"Q-all": "all_fail", "Q-ctl": "control_failure"}


def test_decision_is_logged_and_removed_items_leave_the_analysis(db_session: Session) -> None:
    seed(db_session, "main", {"m1": False, "m2": False})
    record_decision(db_session, "Q-1", reviewer="tester", decision="remove", reason="ambiguous")
    entry = db_session.scalars(select(db.AuditLog)).one()
    assert entry.before_json["audit_status"] == "unreviewed"
    assert entry.after_json["audit_status"] == "remove"
    assert load_responses(db_session, ["RUN-a"]).empty
    assert "ambiguous" in manual_fixes_markdown(db_session)


def test_decision_needs_a_reviewer_and_reason(db_session: Session) -> None:
    seed(db_session, "main", {"m1": False})
    with pytest.raises(ValueError):
        record_decision(db_session, "Q-1", reviewer="", decision="keep", reason="x")
    assert db_session.scalars(select(db.AuditLog)).all() == []
