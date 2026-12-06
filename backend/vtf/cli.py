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
from vtf.core.pipeline import PIPELINE_PREFIX
from vtf.core.registry import get_plugin
from vtf.core.schemas import Condition
from vtf.evaluation.adapters import ModelUnavailable, preflight
from vtf.evaluation.runner import run_evaluation, select_items
from vtf.groundtruth.engine import fill_ground_truth
from vtf.jobs import store as job_store
from vtf.jobs.settings import RunSettings
from vtf.jobs.stages import ensure_dataset, generate_dataset, revalidate
from vtf.jobs.worker import execute
from vtf.plugins import load_plugins
from vtf.questions.engine import build_dataset_questions
from vtf.staircase_run import DEFAULT_KNOBS, KNOBS, run_staircases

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
        ensure_dataset(session, dataset_id, name=f"{family} n={n} seed={seed}", seed=seed,
                       config={"family": family, "n": n, "seed": seed})
        generate_dataset(session, plugin, dataset_id, plugin.dataset_plan(dataset_id, n, seed),
                         report=typer.echo)


@app.command()
def validate(dataset: str = typer.Option(...)) -> None:
    """Re-run the fidelity check on every accepted scene (report only)."""
    load_plugins()
    with _session() as session:
        checked, failed = revalidate(session, dataset)
    typer.echo(f"{checked - len(failed)}/{checked} accepted scenes pass again")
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
    knobs: str = typer.Option("", help=f"Default: {','.join(DEFAULT_KNOBS)}. Also: {','.join(k for k in KNOBS if k not in DEFAULT_KNOBS)}"),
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
            session, run_id=run, models=chosen, knobs=_split(knobs) or DEFAULT_KNOBS,
            seed=seed, max_trials=trials, report=typer.echo)
    expected = len(chosen) * len(_split(knobs) or DEFAULT_KNOBS)
    if len(results) < expected:
        typer.echo(f"{expected - len(results)} staircases unfinished; re-run to resume", err=True)
        raise typer.Exit(1)


@app.command()
def harden(
    model: str = typer.Option(..., help="Model whose weak spots to target, e.g. ollama/gemma3:4b"),
    run: str = typer.Option("main", help="Stored run to read: main, or a run id"),
    per_target: int = typer.Option(6, help="Scenes per breakpoint level and per weak skill"),
    seed: int = typer.Option(42),
    out: Path = typer.Option(config.DATA_DIR / "hardened", help="Folder; the set goes in <out>/<id>"),
) -> None:
    """Build a verified hard set aimed at one model's breakpoints and unreliable skills.

    Reads stored results only: it makes no model calls, so no API key or Ollama is needed.
    """
    from fastapi import HTTPException

    from vtf.api.runs import resolve
    from vtf.harden_run import NothingToHarden
    from vtf.harden_run import harden as build_hard_set

    load_plugins()
    with _session() as session:
        try:
            ref = resolve(session, run)
            result = build_hard_set(
                session, model=model, eval_runs=ref.eval_runs, stair_runs=ref.stair_runs,
                out=out, seed=seed, per_target=per_target, source=ref.id, report=typer.echo)
        except (HTTPException, NothingToHarden) as exc:
            typer.echo(getattr(exc, "detail", None) or str(exc), err=True)
            raise typer.Exit(1) from exc
    typer.echo(f"{result.items} items, {result.rejected} scene attempts rejected "
               f"(stored with their reasons). Answers are in {result.folder / 'answer_key.jsonl'}; "
               "never send that file to a model.")
    if not result.items:
        raise typer.Exit(1)


def _runs(session: Session, run: str) -> list[str]:
    """The named runs, or for "all" every stored run except pipeline runs."""
    if run == "all":
        return list(session.scalars(
            select(db.EvalRun.id).where(db.EvalRun.id.not_like(f"{PIPELINE_PREFIX}%"))
            .order_by(db.EvalRun.id)))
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


@app.command()
def snapshot(out: Path = typer.Option(None, help="Folder (default results/db_snapshot)")) -> None:
    """Copy every database table to gzipped JSONL, for `vtf seed` on another machine."""
    from vtf.core.snapshot import DEFAULT_DIR, write_snapshot

    target = out or DEFAULT_DIR
    counts = write_snapshot(db.make_engine(), target)
    log_event("seed", action="snapshot", out=target, tables=counts)
    for name, n in counts.items():
        typer.echo(f"{n:6}  {name}")
    typer.echo(f"-> {target}")


@app.command()
def seed(
    source: Path = typer.Option(None, help="Snapshot folder (default results/db_snapshot)"),
    if_empty: bool = typer.Option(False, "--if-empty",
                                  help="Skip loading, without error, when data already exists"),
    images: bool = typer.Option(True, help="Render missing images again from their specs"),
) -> None:
    """Load a stored snapshot into an empty database, then restore the images."""
    from vtf.core.snapshot import DEFAULT_DIR, is_empty, load_snapshot, restore_images

    source = source or DEFAULT_DIR
    engine = db.make_engine()
    db.init_db(engine)
    factory = db.make_session_factory(engine)
    with factory() as session:
        empty = is_empty(session)
    if not empty and not if_empty:
        raise typer.BadParameter("the database already holds datasets; seed only an empty one")
    if empty:
        counts = load_snapshot(engine, source)
        log_event("seed", action="load", source=source, tables=counts)
        typer.echo("loaded: " + ", ".join(f"{t} {n}" for t, n in counts.items()))
    else:
        typer.echo("database already holds data: snapshot not loaded")
    if images:
        with factory() as session:
            report = restore_images(session, source=source)
        log_event("seed", action="images", present=report.present, copied=report.copied,
                  rendered=report.rendered,
                  mismatched=report.mismatched)
        typer.echo(f"images: {report.present} present, {report.copied} copied, "
                   f"{report.rendered} rendered, {len(report.mismatched)} hash mismatches")
        if report.mismatched:
            typer.echo("Rendered bytes differ from the stored hashes for: "
                       + ", ".join(report.mismatched[:10])
                       + ". Those images are left out: the snapshot has no matching copy, and a "
                       "new render gives other PNG bytes here (versions or OS differ).", err=True)


@app.command()
def pipeline(
    job: str = typer.Option("", help="Run (or resume) a stored pipeline run"),
    settings: Path = typer.Option(None, help="JSON file of settings for a new run"),
) -> None:
    """Run the whole pipeline with filters: from a settings file, or a stored run id."""
    if bool(job) == bool(settings):
        raise typer.BadParameter("give exactly one of --job or --settings")
    if settings:
        chosen = RunSettings.model_validate_json(settings.read_text(encoding="utf-8"))
        job = job_store.create(chosen)["id"]
        typer.echo(f"created {job}")
    else:
        job_store.clear_control(job)
    engine = db.make_engine()
    db.init_db(engine)
    status = execute(job, session_factory=db.make_session_factory(engine))
    typer.echo(f"{job}: {status}")
    if status != "completed":
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
