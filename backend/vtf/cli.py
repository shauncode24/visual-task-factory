"""`vtf` command line: runs the whole pipeline headless (spec §11.2)."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import typer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.analysis.audit import audit_queue, manual_fixes_markdown, record_decision
from vtf.analysis.report import analyze as write_results
from vtf.analysis.report import export_responses
from vtf.core import config, db
from vtf.core.logging import log_event
from vtf.core.pipeline import generate_group, resolve_image_path
from vtf.core.registry import get_plugin
from vtf.core.schemas import Condition, parse_scene_spec
from vtf.core.versions import GENERATOR_VERSION
from vtf.evaluation.adapters import ModelUnavailable, preflight
from vtf.evaluation.runner import run_evaluation, select_items
from vtf.groundtruth.engine import fill_ground_truth
from vtf.plugins import load_plugins
from vtf.questions.engine import build_dataset_questions
from vtf.staircase_run import KNOBS, run_staircases

app = typer.Typer(help="Visual Task Factory: generate, verify, ask, grade, explain.",
                  no_args_is_help=True)


def _session() -> Session:
    engine = db.make_engine()
    db.init_db(engine)
    return db.make_session_factory(engine)()


def _plugin(family: str, out: Path | None = None):
    load_plugins()
    plugin = get_plugin(family)
    if out is not None and hasattr(plugin, "image_dir"):
        plugin.image_dir = out / "images"
    return plugin


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@app.command()
def generate(
    family: str = typer.Option(..., help="charts | spatial"),
    n: int = typer.Option(30, help="Number of minimal-pair base scenes"),
    seed: int = typer.Option(42),
    out: Path = typer.Option(config.DATA_DIR, help="Data folder; images go to <out>/images"),
) -> None:
    """Generate, validate and store a dataset (base scenes + minimal-pair variants)."""
    plugin = _plugin(family, out)
    dataset_id = f"{family}-n{n}-s{seed}"
    with _session() as session:
        if session.get(db.Dataset, dataset_id) is None:
            session.add(db.Dataset(
                id=dataset_id, name=f"{family} n={n} seed={seed}", version=GENERATOR_VERSION,
                seed=seed, config_json={"family": family, "n": n, "seed": seed},
                generator_version=GENERATOR_VERSION,
            ))
            session.commit()
        done = set(session.scalars(
            select(db.Scene.group_id).where(db.Scene.dataset_id == dataset_id,
                                            db.Scene.factor_name.is_(None))
        ))
        plan = plugin.dataset_plan(dataset_id, n, seed)
        for k, group in enumerate(plan, 1):
            if group.group_id in done:
                continue
            rows = generate_group(session, plugin, dataset_id, group)
            rejected = [r.reject_reason for r in rows if not r.accepted]
            typer.echo(f"[{k}/{len(plan)}] {group.request.subtype:<11} {group.request.role.value:<12}"
                       f" {len(rows) - len(rejected)}/{len(rows)} accepted"
                       + (f"  rejected: {rejected[0][:90]}" if rejected else ""))
        _summarise(session, dataset_id)


def _summarise(session: Session, dataset_id: str) -> None:
    scenes = session.scalars(select(db.Scene).where(db.Scene.dataset_id == dataset_id)).all()
    accepted = sum(s.accepted for s in scenes)
    reasons = Counter(s.reject_reason.split(":")[0] for s in scenes if not s.accepted)
    typer.echo(f"\nDataset {dataset_id}: {accepted} accepted, {len(scenes) - accepted} rejected "
               f"{dict(reasons)}")
    log_event("generate", event="summary", dataset_id=dataset_id, scenes=len(scenes),
              accepted=accepted, rejected=len(scenes) - accepted,
              reject_stages=dict(reasons))


@app.command()
def validate(dataset: str = typer.Option(...)) -> None:
    """Re-run the fidelity check on every accepted scene (report only)."""
    with _session() as session:
        scenes = session.scalars(select(db.Scene).where(
            db.Scene.dataset_id == dataset, db.Scene.accepted.is_(True))).all()
        failed = []
        for scene in scenes:
            plugin = _plugin(scene.family)
            report = plugin.fidelity_check(parse_scene_spec(scene.spec_json),
                                           resolve_image_path(scene.image_path))
            if not report.passed:
                failed.append(scene.id)
            log_event("validate", scene_id=scene.id, passed=report.passed)
        typer.echo(f"{len(scenes) - len(failed)}/{len(scenes)} accepted scenes pass again")
        log_event("validate", event="summary", dataset_id=dataset, checked=len(scenes),
                  failed=failed)
        if failed:
            raise typer.Exit(1)


@app.command()
def questions(dataset: str = typer.Option(...), seed: int = typer.Option(42)) -> None:
    """Build questions (M2), then ground truth and text-twins (M3)."""
    with _session() as session:
        families = session.scalars(select(db.Scene.family).where(
            db.Scene.dataset_id == dataset).distinct()).all()
        for family in families:
            plugin = _plugin(family)
            stats = build_dataset_questions(session, plugin, dataset, seed)
            filled = fill_ground_truth(session, plugin, dataset)
            typer.echo(f"{family}: {stats.created} questions created, {stats.duplicates} duplicates "
                       f"dropped, {len(stats.skipped_groups)} groups skipped, {filled} answers")
            typer.echo(f"  types: {dict(stats.by_type)}")
        roles = session.execute(
            select(db.Question.role, func.count()).join(db.Scene)
            .where(db.Scene.dataset_id == dataset).group_by(db.Question.role)).all()
        typer.echo(f"questions by role: {dict(roles)}")


def _preflight_all(models: list[str]) -> None:
    problems = []
    for model in models:
        try:
            preflight(model)
        except (ModelUnavailable, ValueError) as exc:
            problems.append(f"{model}: {exc}")
    if problems:
        typer.echo("Cannot start; fix these first (or pass --models without them):", err=True)
        for problem in problems:
            typer.echo(f"  - {problem}", err=True)
        raise typer.Exit(2)


@app.command()
def evaluate(
    dataset: str = typer.Option(..., help="Dataset id(s), comma-separated"),
    models: str = typer.Option("", help="Comma-separated; default MODELS from .env"),
    conditions: str = typer.Option("image", help="image,text_twin"),
    run: str = typer.Option("", help="Run id to create or resume"),
    roles: str = typer.Option("", help="Only these roles (main,control,unanswerable)"),
    types: str = typer.Option("", help="Only these question types"),
    limit: int = typer.Option(0, help="At most this many items (0 = all)"),
    attempt: int = typer.Option(0, help="Attempt index (re-runs of api_error items)"),
) -> None:
    """Ask every model every question; resumable."""
    chosen = _split(models) or config.MODELS
    _preflight_all(chosen)
    conds = [Condition(c) for c in _split(conditions)]
    run_id = run or f"RUN-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    with _session() as session:
        items = select_items(session, _split(dataset), conds, roles=set(_split(roles)) or None,
                             question_types=set(_split(types)) or None, limit=limit or None)
        typer.echo(f"{run_id}: {len(items)} items x {len(chosen)} models")
        summary = asyncio.run(run_evaluation(
            session, run_id=run_id, dataset_ids=_split(dataset), models=chosen, items=items,
            conditions=conds, name=f"{dataset} {conditions}", attempt=attempt,
        ))
    typer.echo(f"done: {dict(summary.statuses)}, {summary.skipped_existing} already stored, "
               f"{summary.cached} from cache")


def _not_yet(step: str) -> None:
    typer.echo(f"Not implemented yet ({step}).", err=True)
    raise typer.Exit(2)


@app.command()
def staircase(
    models: str = typer.Option("", help="Comma-separated; default MODELS from .env"),
    knobs: str = typer.Option("", help=f"Default: {','.join(KNOBS)}"),
    trials: int = typer.Option(30, help="Maximum trials per knob and model"),
    seed: int = typer.Option(42),
    run: str = typer.Option("RUN-staircase-1", help="Run id to create or resume"),
) -> None:
    """Adaptive staircase per knob and model (E4); resumable."""
    chosen = _split(models) or config.MODELS
    _preflight_all(chosen)
    load_plugins()
    with _session() as session:
        results = run_staircases(
            session, run_id=run, models=chosen, knobs=_split(knobs) or list(KNOBS),
            seed=seed, max_trials=trials, report=typer.echo)
    expected = len(chosen) * len(_split(knobs) or list(KNOBS))
    if len(results) < expected:
        typer.echo(f"{expected - len(results)} staircases unfinished; re-run to resume", err=True)
        raise typer.Exit(1)


def _runs(session: Session, run: str) -> list[str]:
    """The named runs, or every stored run for "all"."""
    if run == "all":
        return list(session.scalars(select(db.EvalRun.id).order_by(db.EvalRun.id)))
    return _split(run)


@app.command()
def analyze(run: str = typer.Option("all", help="Run id(s), comma-separated, or all")) -> None:
    """Stats, failure labels and thresholds; writes results/."""
    load_plugins()
    with _session() as session:
        written = write_results(session, _runs(session, run), config.RESULTS_DIR)
    for name, rows in written.items():
        typer.echo(f"{rows:6}  {name}")


@app.command()
def audit(
    queue: str = typer.Option("all_fail"),
    item: str = typer.Option("", help="Question id(s) to decide on, comma-separated"),
    decision: str = typer.Option("", help="keep | fix | remove"),
    reason: str = typer.Option(""),
    reviewer: str = typer.Option(""),
) -> None:
    """List suspect items (all models failed, control failures) or record decisions."""
    with _session() as session:
        if item:
            for question_id in _split(item):
                record_decision(session, question_id, reviewer=reviewer, decision=decision,
                                reason=reason)
            fixes = config.ROOT_DIR / "docs" / "MANUAL_FIXES.md"
            fixes.write_text(manual_fixes_markdown(session), encoding="utf-8")
            typer.echo(f"recorded {len(_split(item))} decisions; wrote {fixes.name}")
            return
        if queue != "all_fail":
            raise typer.BadParameter("only the all_fail queue exists")
        items = audit_queue(session)
        config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        path = config.RESULTS_DIR / "audit_queue.csv"
        pd.DataFrame(items).to_csv(path, index=False)
        counts = Counter((i["family"], i["question_type"], i["condition"], i["why"]) for i in items)
        for key, n in sorted(counts.items()):
            typer.echo(f"{n:4}  {' | '.join(key)}")
        typer.echo(f"{len(items)} items -> {path}")


@app.command()
def export(run: str = typer.Option("all"), format: str = typer.Option("csv")) -> None:
    """Export the responses of a run as csv | json."""
    if format == "pdf":
        _not_yet("IMPLEMENTATION_STEPS 13.6")
    with _session() as session:
        typer.echo(export_responses(session, _runs(session, run), format, config.RESULTS_DIR))


if __name__ == "__main__":
    app()
