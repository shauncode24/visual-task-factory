"""Setting up, starting, watching and controlling pipeline runs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.analysis.stats import grouped_accuracy
from vtf.api import schemas
from vtf.api.deps import clean, get_session, image_url, model_label, records, responses
from vtf.api.items import factor_label
from vtf.api.runs import MAIN_EVAL_RUNS, MAIN_ID, MAIN_STAIR_RUNS, resolve
from vtf.core import config, db
from vtf.core.logging import recent_events
from vtf.core.pipeline import PIPELINE_PREFIX
from vtf.evaluation.adapters import ModelUnavailable, preflight, split_model_id
from vtf.jobs import store
from vtf.jobs.problems import redact
from vtf.jobs.settings import (
    DAILY_CALLS,
    RunSettings,
    calls_last_day,
    estimate,
    pipeline_options,
)

router = APIRouter(prefix="/api")
NEWEST_IMAGES = 12
NEWEST_ANSWERS = 20


# --- Models and setup --------------------------------------------------------


def _unavailable_state(message: str) -> str:
    for needle, state in (("not installed", "not_installed"), ("not reachable", "server_down"),
                          ("not downloaded", "not_downloaded"), ("is empty", "key_missing")):
        if needle in message:
            return state
    return "unavailable"


def model_status(session: Session, model: str) -> dict:
    provider = split_model_id(model)[0]
    used = calls_last_day(session, model)
    limit = DAILY_CALLS.get(provider)
    state, message = "ready", "Ready."
    try:
        preflight(model)
    except (ModelUnavailable, ValueError) as exc:
        state, message = _unavailable_state(str(exc)), str(exc)
    if state == "ready":
        last = session.scalar(select(db.Response).where(db.Response.model_id == model)
                              .order_by(db.Response.created_at.desc()).limit(1))
        recent = last is not None and last.status == "api_error" and used > 0
        if recent and "429" in f"{last.error_message}" or (
                recent and "rate" in f"{last.error_message}".lower()) or (limit and used >= limit):
            state = "rate_limited"
            message = ("The free limit looks used up. You can still start; failed calls are not "
                       "counted as wrong and can be retried later.")
    return {"id": model, "label": model_label(model), "provider": provider,
            "local": provider == "ollama", "state": state,
            "selectable": state in ("ready", "rate_limited"), "message": message,
            "calls_last_24h": used, "daily_limit": limit}


@router.get("/models", response_model=list[schemas.ModelStatus])
def models(session: Session = Depends(get_session)):
    return [model_status(session, m) for m in config.MODELS]


@router.get("/pipeline/options")
def options() -> dict:
    return {**pipeline_options(),
            "models": [{"id": m, "label": model_label(m)} for m in config.MODELS]}


def _only_configured(settings: RunSettings) -> None:
    if unknown := [m for m in settings.models if m not in config.MODELS]:
        raise HTTPException(422, f"Not in MODELS in .env: {', '.join(unknown)}")


@router.post("/pipeline/estimate")
def estimate_run(settings: RunSettings, session: Session = Depends(get_session)) -> dict:
    """Starts nothing: images, model calls, rough time and quota warnings."""
    _only_configured(settings)
    return estimate(settings, session)


# --- Runs --------------------------------------------------------------------


def recent_scene_ids(lines: int) -> list[str]:
    """Scene ids from the generation log, newest first."""
    ids = [e.get("scene_id") for e in reversed(recent_events("generate", lines))]
    return list(dict.fromkeys(i for i in ids if i))


def _actions(status: str, failed: int, answers: int) -> list[str]:
    actions = []
    if status in store.ACTIVE:
        actions += ["pause", "stop"]
    if status in ("paused", "stopped", "interrupted", "failed"):
        actions.append("resume")
    if status == "paused":
        actions.append("stop")
    if status not in store.ACTIVE and failed:
        actions.append("retry-failed")
    if answers:
        actions.append("results")
    return actions


def _call_counts(session: Session) -> dict[str, tuple[int, int]]:
    """eval run -> (answers, failed calls), counting only the latest attempt."""
    rows = session.execute(select(
        db.Response.eval_run_id, db.Response.question_id, db.Response.model_id,
        db.Response.condition, db.Response.status).order_by(db.Response.attempt_index)).all()
    latest = {(r[0], r[1], r[2], r[3]): r[4] for r in rows}
    counts: dict[str, list[int]] = {}
    for key, status in latest.items():
        counts.setdefault(key[0], [0, 0])[status == "api_error"] += 1
    return {run: (a, f) for run, (a, f) in counts.items()}


def _pipeline_info(state: dict, counts: dict) -> dict:
    ids = (state["id"], store.stairs_run_id(state["id"]))
    answers = sum(counts.get(i, (0, 0))[0] for i in ids)
    failed = sum(counts.get(i, (0, 0))[1] for i in ids)
    return {
        "id": state["id"], "name": state["name"], "kind": "pipeline", "status": state["status"],
        "requested": state.get("requested"), "created_at": state["created_at"],
        "finished_at": state.get("finished_at"), "models": state["settings"]["models"],
        "datasets": list(state["datasets"].values()), "settings": state["settings"],
        "answers": answers, "failed_calls": failed,
        "actions": _actions(state["status"], failed, answers),
    }


def _stored_info(session: Session, run_id: str, counts: dict) -> dict:
    """The main results, or a run made with the individual CLI commands."""
    ref = resolve(session, run_id)
    runs = [session.get(db.EvalRun, i) for i in ref.all_runs]
    answers = sum(counts.get(i, (0, 0))[0] for i in ref.all_runs)
    failed = sum(counts.get(i, (0, 0))[1] for i in ref.all_runs)
    models = sorted({m for r in runs for m in (r.config_json or {}).get("models", [])})
    started = min((r.started_at for r in runs), default=None)
    finished = max((r.finished_at for r in runs if r.finished_at), default=None)
    status = "completed" if all(r.status == "completed" for r in runs) else "partial"
    return {
        "id": ref.id, "name": ref.name, "kind": "main" if ref.id == MAIN_ID else "stored",
        "status": status if runs else "empty", "requested": None,
        "created_at": started.isoformat() if started else None,
        "finished_at": finished.isoformat() if finished else None, "models": models,
        "datasets": ref.datasets,
        "settings": {"parts": [{"run": r.id, "prompt_version": r.prompt_version,
                                "git_commit": r.git_commit, "status": r.status,
                                "config": r.config_json} for r in runs]},
        "answers": answers, "failed_calls": failed,
        "actions": ["results"] if answers else [],
    }


@router.get("/eval-runs", response_model=list[schemas.RunInfo])
def list_runs(include_parts: bool = False, session: Session = Depends(get_session)):
    """History, newest first. The main results come first; `include_parts` also lists
    each stored run behind them."""
    counts = _call_counts(session)
    out = []
    if resolve(session, MAIN_ID).all_runs:
        out.append(_stored_info(session, MAIN_ID, counts))
    out += [_pipeline_info(s, counts) for s in store.list_jobs()]
    grouped = {*MAIN_EVAL_RUNS, *MAIN_STAIR_RUNS}
    others = session.scalars(select(db.EvalRun.id).order_by(db.EvalRun.started_at.desc()))
    out += [_stored_info(session, i, counts) for i in others
            if not i.startswith(PIPELINE_PREFIX) and (include_parts or i not in grouped)]
    return clean(out)


@router.get("/eval-runs/compare")
def compare(a: str, b: str, session: Session = Depends(get_session)) -> dict:
    """Clean-image accuracy of two runs side by side, with the settings that differ."""
    sides, settings = {}, {}
    for name, run_id in (("a", a), ("b", b)):
        ref = resolve(session, run_id)
        frame = responses(session, ref.eval_runs)
        if not frame.empty:
            frame = frame[(frame["role"] == "main") & (frame["factor_name"] == "clean")
                          & (frame["condition"] == "image")]
        table = grouped_accuracy(frame, ["model", "family"]) if not frame.empty else frame
        sides[name] = {(r["model"], r["family"]): r for r in records(table)}
        try:
            settings[name] = store.load(run_id)["settings"]
        except KeyError:
            settings[name] = None
    rows = [{"model": model, "model_label": model_label(model), "family": family,
             "a": sides["a"].get((model, family)), "b": sides["b"].get((model, family))}
            for model, family in sorted({*sides["a"], *sides["b"]})]
    different = {}
    if settings["a"] and settings["b"]:
        different = {k: [settings["a"][k], settings["b"].get(k)] for k in settings["a"]
                     if k != "name" and settings["a"][k] != settings["b"].get(k)}
    return {"a": a, "b": b, "rows": rows, "settings_that_differ": different,
            "note": "Runs may use different images; compare only when the settings match."}


def _progress(session: Session, state: dict) -> list[dict]:
    """The stages, with "x of y" counted from the database where it makes sense."""
    datasets = list(state["datasets"].values())
    planned = state["planned"]
    models = len(state["settings"]["models"])
    stairs = store.stairs_run_id(state["id"])
    counters = {
        "generate": (lambda: session.scalar(select(func.count()).select_from(db.Scene).where(
            db.Scene.dataset_id.in_(datasets))), planned["images"]),
        "evaluate": (lambda: len(session.execute(select(
            db.Response.question_id, db.Response.model_id, db.Response.condition)
            .where(db.Response.eval_run_id == state["id"]).distinct()).all()),
            planned["evaluate_calls_per_model"] * models),
        "staircase": (lambda: session.scalar(
            select(func.count()).select_from(db.StaircaseTrial)
            .where(db.StaircaseTrial.eval_run_id == stairs)),
            planned["breakpoint_calls_per_model"] * models),
    }
    out = []
    for stage in state["stages"]:
        entry = {k: stage[k] for k in ("id", "label", "status", "detail")}
        if stage["id"] in counters:
            count, total = counters[stage["id"]]
            done = count()
            # the plan is an upper estimate; a finished stage reports what it really did
            entry.update(done=done, total=done if stage["status"] == "done" else max(total, done))
        out.append(entry)
    return out


def _newest_images(session: Session, datasets: list[str]) -> list[dict]:
    rows = session.scalars(select(db.Scene).where(
        db.Scene.dataset_id.in_(datasets), db.Scene.image_sha256.is_not(None)))
    scenes = {s.id: s for s in rows}
    recent = [scenes[i] for i in recent_scene_ids(NEWEST_IMAGES * 20) if i in scenes]
    rest = [s for i, s in sorted(scenes.items()) if s not in recent]
    return [{"scene_id": s.id, "image_url": image_url(s.image_sha256), "family": s.family,
             "subtype": s.subtype, "factor": factor_label(s), "accepted": s.accepted,
             "reject_reason": s.reject_reason} for s in [*recent, *rest][:NEWEST_IMAGES]]


def _newest_answers(session: Session, run_ids: list[str]) -> list[dict]:
    rows = session.execute(
        select(db.Response, db.Question, db.Scene.image_sha256)
        .join(db.Question, db.Response.question_id == db.Question.id)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(db.Response.eval_run_id.in_(run_ids))
        .order_by(db.Response.created_at.desc()).limit(NEWEST_ANSWERS)).all()
    return [{"response_id": r.id, "question_id": q.id, "image_url": image_url(sha),
             "question": q.question_text, "condition": r.condition, "model": r.model_id,
             "model_label": model_label(r.model_id), "answer": r.parsed_answer,
             "expected": q.expected_answer_json, "status": r.status, "correct": r.is_correct}
            for r, q, sha in rows]


@router.get("/eval-runs/{run_id}", response_model=schemas.RunDetail)
def run_detail(run_id: str, session: Session = Depends(get_session)):
    """Everything the running screen shows; poll it every few seconds."""
    counts = _call_counts(session)
    if run_id.startswith(PIPELINE_PREFIX) and not run_id.endswith("-stairs"):
        ref = resolve(session, run_id)
        state = store.load(run_id)
        stairs = store.stairs_run_id(run_id)
        datasets = [*ref.datasets, *ref.stair_datasets]
        return clean({
            "run": _pipeline_info(state, counts), "stages": _progress(session, state),
            "problems": [redact(p) for p in state["problems"]]
            + (["The run stopped unexpectedly (the computer slept or the process was closed). "
                "Press Resume; finished work is kept."] if state["status"] == "interrupted" else []),
            "notes": state["notes"], "planned": state["planned"],
            "newest_images": _newest_images(session, datasets),
            "newest_answers": _newest_answers(session, [run_id, stairs]),
        })
    ref = resolve(session, run_id)
    return clean({"run": _stored_info(session, run_id, counts), "stages": [], "problems": [],
                  "notes": [], "planned": None,
                  "newest_images": _newest_images(session, ref.datasets),
                  "newest_answers": _newest_answers(session, ref.all_runs)})


@router.get("/eval-runs/{run_id}/log")
def run_log(run_id: str, lines: int = Query(200, ge=1, le=2000)) -> dict:
    try:
        store.read_state(run_id)
    except KeyError:
        raise HTTPException(404, "Only runs started with “vtf pipeline” keep a log.") from None
    return {"run": run_id, "lines": [redact(line) for line in store.tail_log(run_id, lines)]}


def _check_models(models: list[str]) -> None:
    problems = []
    for model in models:
        try:
            preflight(model)
        except (ModelUnavailable, ValueError) as exc:
            problems.append(f"{model}: {exc}")
    if problems:
        raise HTTPException(409, "Cannot start. " + " | ".join(problems))

@router.get("/eval-runs/{run_id}/grid")
def run_grid(run_id: str, session: Session = Depends(get_session)) -> dict:
    """Per model: one code per answer so far, in the order asked (the live answer grid)."""
    try:
        state = store.load(run_id)
    except KeyError:
        raise HTTPException(404, f"There is no run called {run_id}.") from None
    rows = session.execute(
        select(db.Response.model_id, db.Response.question_id, db.Response.condition,
               db.Response.status, db.Response.is_correct)
        .where(db.Response.eval_run_id == run_id).order_by(db.Response.created_at)).all()
    latest: dict[tuple, tuple] = {}
    for model, question, condition, status, correct in rows:
        latest[(model, question, condition)] = (status, correct)   # newest attempt wins
    codes: dict[str, list[str]] = {m: [] for m in state["settings"]["models"]}
    for (model, _, _), (status, correct) in latest.items():
        if status == "api_error":
            code = "failed"
        elif status in ("unparseable", "refused"):
            code = "unreadable"
        else:
            code = "right" if correct else "wrong"
        codes.setdefault(model, []).append(code)
    total = state["planned"]["evaluate_calls_per_model"]
    return {"run": run_id, "models": {m: {"codes": c, "total": total} for m, c in codes.items()}}
    
@router.post("/eval-runs", status_code=201, response_model=schemas.RunInfo)
def start_run(settings: RunSettings, session: Session = Depends(get_session)):
    """Start the pipeline with these filters, as a separate `vtf pipeline` process."""
    _only_configured(settings)
    if {"evaluate", "staircase"} & set(settings.active_stages()):
        _check_models(settings.models)
    try:
        state = store.start(settings, launch=store.spawn)
    except store.JobError as exc:
        raise HTTPException(409, str(exc)) from None
    return _pipeline_info(state, {})


def _control(session: Session, run_id: str, act) -> dict:
    try:
        state = act()
    except KeyError:
        raise HTTPException(404, f"There is no run called {run_id}.") from None
    except store.JobError as exc:
        raise HTTPException(409, str(exc)) from None
    return _pipeline_info(state, _call_counts(session))


@router.post("/eval-runs/{run_id}/pause", response_model=schemas.RunInfo)
def pause(run_id: str, session: Session = Depends(get_session)):
    return _control(session, run_id, lambda: store.request_halt(run_id, "pause"))


@router.post("/eval-runs/{run_id}/stop", response_model=schemas.RunInfo)
def stop(run_id: str, session: Session = Depends(get_session)):
    return _control(session, run_id, lambda: store.request_halt(run_id, "stop"))


@router.post("/eval-runs/{run_id}/resume", response_model=schemas.RunInfo)
def resume(run_id: str, session: Session = Depends(get_session)):
    return _control(session, run_id, lambda: store.resume(run_id, launch=store.spawn))


@router.post("/eval-runs/{run_id}/retry-failed", response_model=schemas.RunInfo)
def retry_failed(run_id: str, session: Session = Depends(get_session)):
    return _control(session, run_id,
                    lambda: store.resume(run_id, retry_failed=True, launch=store.spawn))
