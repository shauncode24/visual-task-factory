"""Runs the E4 staircase end to end (spec §6.1): generate, validate, ask, grade, store.

An orchestrator like the CLI: it calls the pipeline, M2, M3 and M4 in turn and
leaves the 2-down/1-up rule to `vtf.analysis.staircase`. Every model sees the
same scene at the same (knob, level, trial). Resumable: stored trials are
replayed from their responses without calling the API again.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.staircase import StaircaseResult, run_staircase
from vtf.core import db
from vtf.core.logging import log_event
from vtf.core.pipeline import SceneRequest, group_id_for, scene_id, validate_and_store_scene
from vtf.core.registry import get_plugin
from vtf.core.schemas import (
    Condition,
    Difficulty,
    Family,
    QuestionRole,
    ResponseStatus,
)
from vtf.core.seeding import derive_seed, make_rng
from vtf.core.versions import GENERATOR_VERSION
from vtf.evaluation.adapters import ProviderAdapter, make_adapter, split_model_id
from vtf.evaluation.limits import RateLimiter, limits_for
from vtf.evaluation.runner import EvalItem, response_id, run_evaluation
from vtf.groundtruth.engine import fill_ground_truth
from vtf.questions.engine import add_question

SCENE_TRIES = 8  # seeds tried before a level counts as impossible to render
CALL_ATTEMPTS = 3  # api_error is retried, never graded


@dataclass(frozen=True)
class Knob:
    family: Family
    subtype: str
    question_type: str
    # A variant reuses the plug-in knob `base` (its levels and its scene data) and
    # changes one visual factor, so it is a minimal pair of the base staircase.
    base: str | None = None
    factor: tuple[str, str] | None = None


KNOBS: dict[str, Knob] = {
    "top2_gap_pct": Knob(Family.CHARTS, "bar", "argmax"),
    "category_load": Knob(Family.CHARTS, "bar", "argmax"),
    # Same scenes as the two knobs above with the value labels hidden, so a model has
    # to compare bar heights instead of reading the printed numbers.
    "top2_gap_pct_nolabels": Knob(
        Family.CHARTS, "bar", "argmax", "top2_gap_pct", ("value_labels", "hidden")),
    "category_load_nolabels": Knob(
        Family.CHARTS, "bar", "argmax", "category_load", ("value_labels", "hidden")),
    "containment_margin_px": Knob(Family.SPATIAL, "containment", "containment"),
}


# What runs when no knob is named: the variants are opt-in, as they double the calls.
DEFAULT_KNOBS: list[str] = [name for name, knob in KNOBS.items() if knob.base is None]


def plugin_knob(name: str) -> str:
    """The plug-in knob whose levels and scene data this staircase uses."""
    return KNOBS[name].base or name


class ModelStopped(RuntimeError):
    """The API kept failing, so the staircase cannot continue for now."""


def containment_residue(seed: int, trial: int) -> int:
    """Inside (0) or protrude (3), balanced in blocks of four trials.

    Disjoint cases are left out: their gap does not shrink with the knob.
    """
    block, place = divmod(trial - 1, 4)
    order = make_rng(derive_seed(seed, "staircase-case", block)).permutation(4)
    return (0, 0, 3, 3)[int(order[place])]


def _scene(
    session: Session, dataset_id: str, name: str, level: float, trial: int, seed: int,
    role: QuestionRole = QuestionRole.STAIRCASE,
) -> db.Scene:
    """The accepted scene of this (knob, level, trial), generated on first use."""
    knob = KNOBS[name]
    plugin = get_plugin(knob.family.value)
    group = group_id_for(f"{dataset_id}|{name}|{level}", trial)
    stored = session.get(db.Scene, scene_id(dataset_id, group, knob.factor))
    if stored is not None and stored.accepted:
        return stored
    reason = ""
    for attempt in range(SCENE_TRIES):
        scene_seed = derive_seed(seed, plugin_knob(name), str(level), trial, attempt)
        if knob.subtype == "containment":
            scene_seed = scene_seed - scene_seed % 4 + containment_residue(seed, trial)
        request = SceneRequest(
            family=knob.family, subtype=knob.subtype, difficulty=Difficulty.MEDIUM,
            seed=scene_seed, knobs={plugin_knob(name): level}, role=role,
        )
        row = validate_and_store_scene(
            session, plugin, dataset_id, request, group_id=group, factor=knob.factor)
        if row.accepted:
            return row
        reason = row.reject_reason or ""
    raise ValueError(f"{name} level {level} could not be rendered: {reason}")


def _question(
    session: Session, dataset_id: str, name: str, scene: db.Scene,
    role: QuestionRole = QuestionRole.STAIRCASE,
) -> db.Question:
    knob = KNOBS[name]
    plugin = get_plugin(knob.family.value)
    question = add_question(session, plugin, scene, knob.question_type, role)
    if question.answer_hash is None:
        fill_ground_truth(session, plugin, dataset_id)
        session.refresh(question)
    return question


def run_knob(
    session: Session,
    runner: asyncio.Runner,
    *,
    run_id: str,
    dataset_id: str,
    model: str,
    name: str,
    seed: int,
    adapter: ProviderAdapter,
    limiter: RateLimiter,
    max_trials: int = 30,
    cache=None,
) -> StaircaseResult:
    """One staircase for one model and knob."""
    knob = KNOBS[name]
    levels = get_plugin(knob.family.value).knobs[plugin_knob(name)].levels

    def ask_and_grade(level: float, trial: int) -> bool:
        scene = _scene(session, dataset_id, name, level, trial, seed)
        question = _question(session, dataset_id, name, scene)
        item = EvalItem(question, scene, Condition.IMAGE)
        stored = session.scalars(select(db.Response).where(
            db.Response.eval_run_id == run_id, db.Response.model_id == model,
            db.Response.question_id == question.id)).all()
        answered = [r.attempt_index for r in stored if r.status != ResponseStatus.API_ERROR.value]
        # replay a stored answer, or make new attempts after any failed ones
        first = answered[0] if answered else len(stored)
        for attempt in range(first, first + CALL_ATTEMPTS):
            runner.run(run_evaluation(
                session, run_id=run_id, dataset_ids=[dataset_id], models=[model], items=[item],
                conditions=[Condition.IMAGE], name="staircase", attempt=attempt,
                cache=cache, adapter_factory=lambda _: adapter,
                limiter_factory=lambda _: limiter,
            ))
            row = session.get(
                db.Response,
                response_id(run_id, question.id, model, Condition.IMAGE.value, attempt))
            if row.status != ResponseStatus.API_ERROR.value:
                break
        else:
            raise ModelStopped(f"{model}: {(row.error_message or '')[:200]}")
        correct = bool(row.is_correct)
        recorded = session.scalar(select(db.StaircaseTrial).where(
            db.StaircaseTrial.eval_run_id == run_id, db.StaircaseTrial.model_id == model,
            db.StaircaseTrial.knob == name, db.StaircaseTrial.trial_index == trial))
        if recorded is None:
            session.add(db.StaircaseTrial(
                eval_run_id=run_id, model_id=model, knob=name, trial_index=trial,
                level=level, question_id=question.id, response_id=row.id, correct=correct))
            session.commit()
        log_event("staircase", event="trial", run_id=run_id, model=model, knob=name,
                  trial=trial, level=level, correct=correct, status=row.status)
        return correct

    result = run_staircase(levels, ask_and_grade, max_trials=max_trials)
    log_event("staircase", event="result", run_id=run_id, model=model, knob=name,
              trials=len(result.trials), reversals=result.reversals,
              threshold=result.threshold)
    return result


def run_staircases(
    session: Session,
    *,
    run_id: str,
    models: list[str],
    knobs: list[str],
    seed: int = 42,
    max_trials: int = 30,
    adapter_factory: Callable[[str], ProviderAdapter] = make_adapter,
    cache=None,
    report: Callable[[str], None] = print,
    dataset_id: str | None = None,
) -> dict[tuple[str, str], StaircaseResult]:
    if unknown := set(knobs) - set(KNOBS):
        raise ValueError(f"unknown or out-of-scope knobs: {sorted(unknown)}")
    config = {"kind": "staircase", "knobs": knobs}
    if dataset_id is not None:
        config["source"] = "pipeline"
    dataset_id = dataset_id or f"staircase-s{seed}"
    if session.get(db.Dataset, dataset_id) is None:
        session.add(db.Dataset(
            id=dataset_id, name=dataset_id, version=GENERATOR_VERSION, seed=seed,
            config_json=config,
            generator_version=GENERATOR_VERSION))
        session.commit()
    results: dict[tuple[str, str], StaircaseResult] = {}
    with asyncio.Runner() as runner:  # one event loop, so clients and limits persist
        for model in models:
            adapter = adapter_factory(model)
            limiter = RateLimiter(*limits_for(split_model_id(model)[0]))
            for name in knobs:
                try:
                    result = run_knob(
                        session, runner, run_id=run_id, dataset_id=dataset_id, model=model,
                        name=name, seed=seed, adapter=adapter, limiter=limiter,
                        max_trials=max_trials, cache=cache)
                except ModelStopped as exc:
                    report(f"stopped {name}: {exc}")
                    break
                results[(model, name)] = result
                report(f"{model} {name}: {len(result.trials)} trials, "
                       f"{len(result.reversals)} reversals, threshold {result.threshold}")
    return results
