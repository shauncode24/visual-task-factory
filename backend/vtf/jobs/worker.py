"""Executes one pipeline run (spec §9.1). Safe to stop at any point and resume."""

from __future__ import annotations

import asyncio
import os
import threading
import time
import traceback
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.report import analyze
from vtf.core import db
from vtf.core.registry import get_plugin
from vtf.core.schemas import Condition, QuestionRole, ResponseStatus
from vtf.evaluation.adapters import make_adapter, preflight
from vtf.evaluation.runner import EvalItem, run_evaluation, select_items
from vtf.groundtruth.engine import fill_ground_truth
from vtf.jobs import store
from vtf.jobs.problems import explain
from vtf.jobs.settings import CHECK_ROLES, RunSettings, plan_family
from vtf.jobs.stages import ensure_dataset, generate_dataset, revalidate
from vtf.plugins import load_plugins
from vtf.questions.engine import build_dataset_questions
from vtf.staircase_run import KNOBS, run_staircases

HEARTBEAT_S = 5.0


class _Job:
    """The live run: its state file, and a thread that reports it is alive."""

    def __init__(self, job_id: str) -> None:
        self.state = store.read_state(job_id)
        self.id = job_id
        self.lock = threading.Lock()
        self.finished = threading.Event()

    def save(self, **changes: object) -> None:
        with self.lock:
            self.state.update(changes, heartbeat=time.time())
            store.write_state(self.state)

    def stage(self, stage_id: str, status: str, detail: str = "") -> None:
        stage = next(s for s in self.state["stages"] if s["id"] == stage_id)
        stage.update(status=status, detail=detail)
        stage["finished_at" if status in ("done", "failed") else "started_at"] = store.now()
        self.save()

    def problem(self, message: str) -> None:
        if message not in self.state["problems"]:
            self.state["problems"].append(message)
            self.save()
        print(f"PROBLEM: {message}", flush=True)

    def watch(self) -> None:
        """Heartbeat, and obey pause / stop. Exits the process; stored work is kept."""
        beat = 0.0
        while not self.finished.wait(1.0):
            if action := store.read_control(self.id):
                status = "paused" if action == "pause" else "stopped"
                self.save(status=status, finished_at=store.now())
                print(f"{status} on request", flush=True)
                os._exit(0)
            if time.time() - beat >= HEARTBEAT_S:
                beat = time.time()
                self.save()


def _generate(job: _Job, session: Session, settings: RunSettings) -> str:
    details = []
    for family in settings.families:
        dataset_id, plan = plan_family(settings, family.value)
        ensure_dataset(
            session, dataset_id, name=f"{family.value} n={settings.n} seed={settings.seed}",
            seed=settings.seed,
            config={"family": family.value, "n": settings.n, "seed": settings.seed,
                    "source": "pipeline", "job": job.id,
                    "settings": settings.model_dump(mode="json")})
        summary = generate_dataset(session, get_plugin(family.value), dataset_id, plan)
        details.append(f"{dataset_id}: {summary['accepted']} accepted, "
                       f"{summary['rejected']} rejected")
    return "; ".join(details)


def _validate(job: _Job, session: Session, settings: RunSettings) -> str:
    checked, failed = 0, []
    for dataset_id in job.state["datasets"].values():
        n, bad = revalidate(session, dataset_id)
        checked, failed = checked + n, failed + bad
    if failed:
        job.problem(f"{len(failed)} stored images no longer pass the image check: "
                    f"{', '.join(failed[:5])}. See the log before trusting this run.")
    return f"{checked - len(failed)}/{checked} accepted images pass the check again"


def _questions(job: _Job, session: Session, settings: RunSettings) -> str:
    created = answers = 0
    types = set(settings.question_types) or None
    for family, dataset_id in job.state["datasets"].items():
        plugin = get_plugin(family)
        created += build_dataset_questions(
            session, plugin, dataset_id, settings.seed, types=types).created
        answers += fill_ground_truth(session, plugin, dataset_id)
    return f"{created} new questions, {answers} correct answers computed from the source data"


def _items(job: _Job, session: Session, settings: RunSettings) -> list[EvalItem]:
    conditions = [Condition.IMAGE] + ([Condition.TEXT_TWIN] if settings.text_twin else [])
    roles = {QuestionRole.MAIN.value, *(CHECK_ROLES if settings.include_checks else ())}
    items = select_items(session, list(job.state["datasets"].values()), conditions, roles=roles)
    if types := set(settings.question_types):
        items = [i for i in items
                 if i.question.role != QuestionRole.MAIN.value or i.question.question_type in types]
    return items


def _failed_attempts(session: Session, run_id: str, model: str, items: list[EvalItem]):
    """next attempt index -> the items whose latest attempt was an API failure."""
    rows = session.scalars(select(db.Response).where(
        db.Response.eval_run_id == run_id, db.Response.model_id == model)
        .order_by(db.Response.attempt_index)).all()
    latest = {(r.question_id, r.condition): r for r in rows}
    out: dict[int, list[EvalItem]] = {}
    for item in items:
        row = latest.get((item.question.id, item.condition.value))
        if row is not None and row.status == ResponseStatus.API_ERROR.value:
            out.setdefault(row.attempt_index + 1, []).append(item)
    return out


def _evaluate(job: _Job, session: Session, settings: RunSettings, adapter_factory) -> str:
    items = _items(job, session, settings)
    if not items:
        raise ValueError("there are no questions to ask; run the earlier stages first")
    datasets = list(job.state["datasets"].values())
    conditions = sorted({i.condition for i in items})
    common = dict(run_id=job.id, dataset_ids=datasets, conditions=conditions,
                  name=job.state["name"][:200], adapter_factory=adapter_factory)

    async def everything() -> tuple[int, int]:
        cached = retried = 0
        if job.state.get("retry_failed"):
            for model in settings.models:
                for attempt, todo in _failed_attempts(session, job.id, model, items).items():
                    summary = await run_evaluation(
                        session, models=[model], items=todo, attempt=attempt, **common)
                    retried += len(todo)
                    cached += summary.cached
        summary = await run_evaluation(session, models=settings.models, items=items, **common)
        return cached + summary.cached, retried

    cached, retried = asyncio.run(everything())
    run = session.get(db.EvalRun, job.id)
    rows = session.scalars(select(db.Response).where(db.Response.eval_run_id == job.id)
                           .order_by(db.Response.attempt_index)).all()
    latest = {(r.question_id, r.model_id, r.condition): r for r in rows}
    failed = [r for r in latest.values() if r.status == ResponseStatus.API_ERROR.value]
    for model in sorted({r.model_id for r in failed}):
        mine = [r for r in failed if r.model_id == model]
        job.problem(f"{len(mine)} calls failed and are not counted as wrong answers. "
                    + explain(model, mine[-1].error_message))
    if cached:
        job.state["notes"].append(f"{cached} answers were reused from identical earlier calls.")
    retry = f", {retried} failed calls retried" if retried else ""
    return (f"{len(latest) - len(failed)} answers graded, {len(failed)} failed calls{retry} "
            f"({run.status})")


def _staircase(job: _Job, session: Session, settings: RunSettings, adapter_factory) -> str:
    knobs = settings.active_knobs()
    results = run_staircases(
        session, run_id=store.stairs_run_id(job.id), models=settings.models, knobs=knobs,
        seed=settings.seed, max_trials=settings.trials, adapter_factory=adapter_factory,
        dataset_id=f"staircase-s{settings.seed}-{job.id}", report=print)
    expected = len(settings.models) * len([k for k in knobs if k in KNOBS])
    if len(results) < expected:
        job.problem(f"{expected - len(results)} breakpoint searches could not finish because "
                    "calls kept failing. Press “Retry failed calls” later.")
    return f"{len(results)}/{expected} breakpoint searches finished"


def _analyze(job: _Job, session: Session, settings: RunSettings) -> str:
    stairs = store.stairs_run_id(job.id)
    runs = [r for r in (job.id,) if session.get(db.EvalRun, r) is not None]
    answered = session.scalar(select(db.Response.id).where(db.Response.eval_run_id == job.id)
                              .limit(1))
    if not runs or answered is None:
        return "nothing to analyse: no answers in this run"
    out = store.job_dir(job.id) / "results"
    written = analyze(session, runs, out, staircase_runs=[stairs],
                      dataset_ids=list(job.state["datasets"].values()))
    return f"{len(written)} result tables written to {out}"


def execute(
    job_id: str,
    *,
    session_factory: Callable[[], Session],
    adapter_factory=make_adapter,
    check_models: Callable[[str], None] = preflight,
    controllable: bool = True,
) -> str:
    """Run every stage of the stored job; returns the final status."""
    load_plugins()
    job = _Job(job_id)
    settings = RunSettings.model_validate(job.state["settings"])
    job.save(status="running", started_at=job.state.get("started_at") or store.now(),
             pid=os.getpid())
    if controllable:
        threading.Thread(target=job.watch, daemon=True).start()
    current = None
    try:
        with session_factory() as session:
            wanted = [s["id"] for s in job.state["stages"]]
            if {"evaluate", "staircase"} & set(wanted):
                for model in settings.models:
                    check_models(model)  # raises with the specific fix (Ollama cases included)
            for current in wanted:
                job.stage(current, "running")
                print(f"== {current}", flush=True)
                if current in ("evaluate", "staircase"):
                    stage = _evaluate if current == "evaluate" else _staircase
                    detail = stage(job, session, settings, adapter_factory)
                else:
                    stage = {"generate": _generate, "validate": _validate,
                             "questions": _questions, "analyze": _analyze}[current]
                    detail = stage(job, session, settings)
                job.stage(current, "done", detail)
                print(detail, flush=True)
        status = "completed"
    except Exception as exc:  # reported to the user; stored work stays for resume
        traceback.print_exc()
        message = str(exc).split("\n")[0][:500]
        if current:
            job.stage(current, "failed", message)
        job.problem(f"The run stopped: {message}")
        status = "failed"
    finally:
        job.finished.set()
    job.save(status=status, finished_at=store.now(), retry_failed=False)
    return status
