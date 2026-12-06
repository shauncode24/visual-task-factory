"""What a "run" is to a user: the stored evaluation and breakpoint runs behind it."""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.pipeline import PIPELINE_PREFIX
from vtf.jobs import store

MAIN_ID = "main"
MAIN_NAME = "Main results (5 Dec 2026)"
# the runs behind docs/FINDINGS.md and results/
MAIN_EVAL_RUNS = (
    "RUN-charts-gemini-1", "RUN-charts-ollama-1", "RUN-charts-groq-1",
    "RUN-spatial-gemini-1", "RUN-spatial-ollama-1",
    # added when they exist (a run that is not stored yet is skipped)
    "RUN-charts-nvidia-1", "RUN-spatial-nvidia-1",
)
MAIN_STAIR_RUNS = ("RUN-staircase-1",)


@dataclass
class RunRef:
    id: str
    name: str
    eval_runs: list[str] = field(default_factory=list)
    stair_runs: list[str] = field(default_factory=list)
    datasets: list[str] = field(default_factory=list)
    stair_datasets: list[str] = field(default_factory=list)

    @property
    def all_runs(self) -> list[str]:
        return [*self.eval_runs, *self.stair_runs]


def _stored(session: Session, ids: tuple[str, ...] | list[str]) -> list[str]:
    found = set(session.scalars(select(db.EvalRun.id).where(db.EvalRun.id.in_(list(ids)))))
    return [i for i in ids if i in found]


def _datasets_of(session: Session, run_ids: list[str]) -> list[str]:
    if not run_ids:
        return []
    return sorted(session.scalars(
        select(db.Scene.dataset_id).distinct()
        .join(db.Question, db.Question.scene_id == db.Scene.id)
        .join(db.Response, db.Response.question_id == db.Question.id)
        .where(db.Response.eval_run_id.in_(run_ids))))


def resolve(session: Session, run_id: str) -> RunRef:
    """`main`, a pipeline run id, or any stored evaluation run id."""
    if run_id == MAIN_ID:
        ref = RunRef(MAIN_ID, MAIN_NAME, _stored(session, MAIN_EVAL_RUNS),
                     _stored(session, MAIN_STAIR_RUNS))
    elif run_id.startswith(PIPELINE_PREFIX) and not run_id.endswith("-stairs"):
        try:
            state = store.load(run_id)
        except KeyError:
            raise HTTPException(404, f"There is no run called {run_id}.") from None
        ref = RunRef(run_id, state["name"], _stored(session, [run_id]),
                     _stored(session, [store.stairs_run_id(run_id)]))
        ref.datasets = list(state["datasets"].values())
    else:
        run = session.get(db.EvalRun, run_id)
        if run is None:
            raise HTTPException(404, f"There is no run called {run_id}.")
        is_stairs = session.scalar(select(db.StaircaseTrial.id).where(
            db.StaircaseTrial.eval_run_id == run_id).limit(1)) is not None
        ref = RunRef(run_id, run.name, [] if is_stairs else [run_id],
                     [run_id] if is_stairs else [])
    ref.datasets = ref.datasets or _datasets_of(session, ref.eval_runs)
    ref.stair_datasets = _datasets_of(session, ref.stair_runs)
    return ref
