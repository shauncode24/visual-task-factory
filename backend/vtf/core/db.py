"""SQLAlchemy engine, session factory and ORM models (spec §8)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from vtf.core import config
from vtf.core.schemas import AuditStatus

# `none_as_null`: a Python None is stored as SQL NULL, not the JSON value `null`.
Json = JSON(none_as_null=True)


def _utcnow() -> datetime:
    return datetime.now(UTC)


# --- Engine and sessions ---------------------------------------------------


def make_engine(url: str | None = None) -> Engine:
    """Create an engine for `url` (default: the configured `DATABASE_URL`)."""
    parsed = make_url(config.normalize_database_url(url or config.DATABASE_URL))

    if parsed.get_backend_name() != "sqlite":
        # Neon and other hosted Postgres drop idle connections.
        return create_engine(parsed, pool_pre_ping=True, pool_recycle=300)

    # Anchor relative SQLite paths at the repo root, whatever the working directory.
    if parsed.database and parsed.database != ":memory:":
        parsed = parsed.set(database=(config.ROOT_DIR / parsed.database).as_posix())
    engine = create_engine(parsed)

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Create any missing tables and indexes. Never drops or alters."""
    Base.metadata.create_all(engine)


# --- ORM models ------------------------------------------------------------


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int] = mapped_column(BigInteger)
    config_json: Mapped[dict] = mapped_column(Json)
    generator_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Scene(Base):
    __tablename__ = "scenes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    family: Mapped[str] = mapped_column(String(32))
    subtype: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int] = mapped_column(BigInteger)  # derive_seed returns 63 bits
    difficulty: Mapped[str] = mapped_column(String(16))
    config_json: Mapped[dict] = mapped_column(Json)
    generator_version: Mapped[str] = mapped_column(String(32))
    renderer_version: Mapped[str] = mapped_column(String(32))
    library_versions_json: Mapped[dict] = mapped_column(Json)
    # The spec and image columns are empty when a scene is rejected before that stage.
    spec_json: Mapped[dict | None] = mapped_column(Json)
    characteristics_json: Mapped[dict | None] = mapped_column(Json)
    group_id: Mapped[str] = mapped_column(String(64), index=True)
    factor_name: Mapped[str | None] = mapped_column(String(32))  # None for the clean render
    factor_level: Mapped[str | None] = mapped_column(String(32))
    image_path: Mapped[str | None] = mapped_column(Text)
    image_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    fidelity_status: Mapped[str | None] = mapped_column(String(16))
    fidelity_report_json: Mapped[dict | None] = mapped_column(Json)
    accepted: Mapped[bool]
    reject_reason: Mapped[str | None] = mapped_column(Text)


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scene_id: Mapped[str] = mapped_column(ForeignKey("scenes.id"), index=True)
    question_type: Mapped[str] = mapped_column(String(32))
    difficulty: Mapped[str] = mapped_column(String(16))
    question_text: Mapped[str] = mapped_column(Text)
    answer_format: Mapped[str] = mapped_column(String(16))
    options_json: Mapped[list | None] = mapped_column(Json)
    # Referents and parameters M3 needs to compute the answer (never shown to a model).
    params_json: Mapped[dict] = mapped_column(Json, default=dict)
    # Ground truth is filled in by M3 after M2 has stored the question.
    expected_answer_json: Mapped[Any | None] = mapped_column(Json)
    tolerance: Mapped[float | None]
    answer_hash: Mapped[str | None] = mapped_column(String(64))
    text_twin: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16))
    audit_status: Mapped[str] = mapped_column(String(16), default=AuditStatus.UNREVIEWED.value)


class Model(Base):
    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32))
    model_id: Mapped[str] = mapped_column(String(200))  # the provider's own id
    version_note: Mapped[str | None] = mapped_column(Text)
    is_free: Mapped[bool]
    config_json: Mapped[dict | None] = mapped_column(Json)


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Empty for runs that span datasets, such as the staircase.
    dataset_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id"))
    name: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(16))
    config_json: Mapped[dict] = mapped_column(Json)
    git_commit: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))


class Response(Base):
    __tablename__ = "responses"
    __table_args__ = (
        Index(
            "uq_responses_attempt",
            "eval_run_id",
            "question_id",
            "model_id",
            "condition",
            "attempt_index",
            unique=True,
        ),
        # An API failure is never counted as a wrong answer.
        CheckConstraint(
            "status <> 'api_error' OR is_correct IS NULL", name="ck_responses_api_error"
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    eval_run_id: Mapped[str] = mapped_column(ForeignKey("eval_runs.id"))
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), index=True)
    model_id: Mapped[str] = mapped_column(ForeignKey("models.id"), index=True)
    condition: Mapped[str] = mapped_column(String(16))
    attempt_index: Mapped[int] = mapped_column(default=0)
    raw_response: Mapped[str | None] = mapped_column(Text)
    parsed_answer: Mapped[Any | None] = mapped_column(Json)
    status: Mapped[str] = mapped_column(String(16))
    is_correct: Mapped[bool | None]
    latency_ms: Mapped[int | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Failure(Base):
    __tablename__ = "failures"

    response_id: Mapped[str] = mapped_column(ForeignKey("responses.id"), primary_key=True)
    primary_label: Mapped[str] = mapped_column(String(32))
    secondary_labels: Mapped[list] = mapped_column(Json, default=list)
    details_json: Mapped[dict | None] = mapped_column(Json)


class StaircaseTrial(Base):
    __tablename__ = "staircase_trials"
    __table_args__ = (
        Index(
            "uq_staircase_trial",
            "eval_run_id",
            "model_id",
            "knob",
            "trial_index",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    eval_run_id: Mapped[str] = mapped_column(ForeignKey("eval_runs.id"))
    model_id: Mapped[str] = mapped_column(ForeignKey("models.id"))
    knob: Mapped[str] = mapped_column(String(32))
    trial_index: Mapped[int]
    level: Mapped[float]
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"))
    response_id: Mapped[str] = mapped_column(ForeignKey("responses.id"))
    correct: Mapped[bool]


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    item_type: Mapped[str] = mapped_column(String(32))
    item_id: Mapped[str] = mapped_column(String(64), index=True)
    reviewer: Mapped[str] = mapped_column(String(100))
    decision: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    before_json: Mapped[dict | None] = mapped_column(Json)
    after_json: Mapped[dict | None] = mapped_column(Json)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
