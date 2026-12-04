"""Tests for vtf.core.db (always against a temporary SQLite file)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from vtf.core import config, db
from vtf.core.seeding import derive_seed

TABLES = {
    "datasets",
    "scenes",
    "questions",
    "models",
    "eval_runs",
    "responses",
    "failures",
    "staircase_trials",
    "audit_log",
}


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'test.sqlite').as_posix()}")
    db.init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """A session holding one dataset -> scene -> question, a model and a run."""
    with db.make_session_factory(engine)() as session:
        session.add(
            db.Dataset(
                id="D-1", name="d", version="1", seed=42, config_json={}, generator_version="1.0"
            )
        )
        session.flush()
        session.add(scene())
        session.add(db.Model(id="p/m", provider="p", model_id="m", is_free=True))
        session.add(
            db.EvalRun(
                id="RUN-1",
                dataset_id="D-1",
                name="r",
                prompt_version="p1",
                config_json={},
                status="running",
            )
        )
        session.flush()
        session.add(
            db.Question(
                id="Q-1",
                scene_id="S-1",
                question_type="argmax",
                difficulty="easy",
                question_text="?",
                answer_format="choice",
                options_json=["A", "B"],
                role="main",
            )
        )
        session.commit()
        yield session


def scene(**overrides: object) -> db.Scene:
    data = {
        "id": "S-1",
        "dataset_id": "D-1",
        "family": "charts",
        "subtype": "bar",
        "seed": 42,
        "difficulty": "easy",
        "config_json": {},
        "generator_version": "1.0",
        "renderer_version": "1.0",
        "library_versions_json": {"numpy": "x"},
        "group_id": "G-1",
        "accepted": False,
        "reject_reason": "fidelity",
    }
    return db.Scene(**(data | overrides))


def response(**overrides: object) -> db.Response:
    data = {
        "id": "R-1",
        "eval_run_id": "RUN-1",
        "question_id": "Q-1",
        "model_id": "p/m",
        "condition": "image",
        "attempt_index": 0,
        "status": "completed",
        "is_correct": True,
        "raw_response": '{"answer": "A"}',
        "parsed_answer": "A",
    }
    return db.Response(**(data | overrides))


def test_opens_sqlite_connection(engine: Engine) -> None:
    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1


def test_relative_sqlite_path_is_anchored_at_repo_root() -> None:
    engine = db.make_engine("sqlite:///./vtf.sqlite")
    assert Path(engine.url.database) == config.ROOT_DIR / "vtf.sqlite"


def test_postgres_engine_recycles_connections() -> None:
    # Creating an engine does not connect.
    engine = db.make_engine("postgresql://user:pw@localhost:5432/vtf")
    assert engine.dialect.driver == "psycopg"
    assert engine.pool._pre_ping is True
    assert engine.pool._recycle == 300


def test_all_nine_tables_exist(engine: Engine) -> None:
    assert set(inspect(engine).get_table_names()) == TABLES
    db.init_db(engine)  # safe to repeat


def test_defaults_nulls_and_large_seeds(session: Session) -> None:
    assert session.get(db.Question, "Q-1").audit_status == "unreviewed"
    big = derive_seed(42, "scene", 1)
    session.add(scene(id="S-2", seed=big))
    session.add(response(status="api_error", is_correct=None, parsed_answer=None))
    session.commit()
    session.expire_all()
    assert session.get(db.Scene, "S-2").seed == big
    is_null = session.scalar(select(db.Response.id).where(db.Response.parsed_answer.is_(None)))
    assert is_null == "R-1"


@pytest.mark.parametrize("value", ["A", 3, 2.5])
def test_answer_type_is_preserved(session: Session, value: object) -> None:
    session.add(response(parsed_answer=value))
    session.commit()
    session.expire_all()
    stored = session.get(db.Response, "R-1").parsed_answer
    assert stored == value and type(stored) is type(value)


def test_duplicate_response_attempt_rejected(session: Session) -> None:
    session.add(response())
    session.commit()
    session.add(response(id="R-2", condition="text_twin"))
    session.add(response(id="R-3", attempt_index=1))
    session.commit()
    session.add(response(id="R-4"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_api_error_cannot_be_graded(session: Session) -> None:
    session.add(response(status="api_error", is_correct=False))
    with pytest.raises(IntegrityError):
        session.commit()


def test_foreign_keys_enforced(session: Session) -> None:
    session.add(response(question_id="Q-missing"))
    with pytest.raises(IntegrityError):
        session.commit()
