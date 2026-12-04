"""M4 evaluation runner (spec §5.4).

Loops over question x model x condition, stores one `responses` row per call
and logs to `logs/evaluate.jsonl`. Resumable: calls already stored for the run
are skipped, and cached calls never reach the API. Grading reads the stored
ground truth; it never changes it.
"""

from __future__ import annotations

import asyncio
import hashlib
import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import config, db
from vtf.core.logging import log_event
from vtf.core.pipeline import resolve_image_path
from vtf.core.schemas import AnswerFormat, AuditStatus, Condition, QuestionRole, ResponseStatus
from vtf.evaluation.adapters import (
    MAX_OUTPUT_TOKENS,
    TEMPERATURE,
    ProviderAdapter,
    RawResult,
    make_adapter,
    split_model_id,
)
from vtf.evaluation.cache import ResponseCache, cache_key
from vtf.evaluation.grading import grade
from vtf.evaluation.limits import RateLimiter, call_with_retry, limits_for
from vtf.evaluation.prompts import PROMPT_VERSION, build_prompt

TEXT_TWIN_ROLES = {QuestionRole.MAIN.value}


@dataclass(frozen=True)
class EvalItem:
    question: db.Question
    scene: db.Scene
    condition: Condition


@dataclass
class RunSummary:
    run_id: str
    planned: int = 0
    skipped_existing: int = 0
    statuses: Counter = field(default_factory=Counter)
    cached: int = 0


def git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=config.ROOT_DIR, capture_output=True, text=True,
            timeout=10, check=True,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def select_items(
    session: Session,
    dataset_ids: list[str],
    conditions: list[Condition],
    *,
    roles: set[str] | None = None,
    question_types: set[str] | None = None,
    limit: int | None = None,
) -> list[EvalItem]:
    """Graded questions of accepted scenes; the text-twin only on clean main scenes."""
    rows = session.execute(
        select(db.Question, db.Scene)
        .join(db.Scene, db.Question.scene_id == db.Scene.id)
        .where(
            db.Scene.dataset_id.in_(dataset_ids),
            db.Scene.accepted.is_(True),
            db.Question.answer_hash.is_not(None),
            db.Question.audit_status != AuditStatus.REMOVE.value,
        )
        .order_by(db.Scene.group_id, db.Scene.factor_name.is_not(None), db.Question.id)
    ).all()
    items = []
    for question, scene in rows:
        if roles and question.role not in roles:
            continue
        if question_types and question.question_type not in question_types:
            continue
        for condition in conditions:
            if condition is Condition.TEXT_TWIN and (
                scene.factor_name is not None or question.role not in TEXT_TWIN_ROLES
            ):
                continue
            items.append(EvalItem(question, scene, condition))
    return items[:limit] if limit else items


def ensure_model(session: Session, full_id: str) -> None:
    if session.get(db.Model, full_id) is None:
        provider, model = split_model_id(full_id)
        session.add(
            db.Model(
                id=full_id,
                provider=provider,
                model_id=model,
                version_note=f"first used {datetime.now(UTC).date().isoformat()}",
                is_free=True,
                config_json={"temperature": TEMPERATURE, "max_tokens": MAX_OUTPUT_TOKENS},
            )
        )
        session.commit()


def ensure_run(
    session: Session,
    run_id: str,
    dataset_ids: list[str],
    models: list[str],
    conditions: list[Condition],
    name: str,
) -> db.EvalRun:
    run = session.get(db.EvalRun, run_id)
    if run is None:
        run = db.EvalRun(
            id=run_id,
            dataset_id=dataset_ids[0] if len(dataset_ids) == 1 else None,
            name=name,
            prompt_version=PROMPT_VERSION,
            config_json={
                "datasets": dataset_ids,
                "models": models,
                "conditions": [c.value for c in conditions],
                "temperature": TEMPERATURE,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "limits": {split_model_id(m)[0]: limits_for(split_model_id(m)[0]) for m in models},
            },
            git_commit=git_commit(),
            status="running",
        )
        session.add(run)
    else:
        run.status = "running"
        run.finished_at = None
    session.commit()
    return run


def response_id(run_id: str, question_id: str, model: str, condition: str, attempt: int) -> str:
    key = f"{run_id}|{question_id}|{model}|{condition}|{attempt}"
    return "R-" + hashlib.sha256(key.encode()).hexdigest()[:20]


def _existing(session: Session, run_id: str, attempt: int) -> set[tuple[str, str, str]]:
    rows = session.execute(
        select(db.Response.question_id, db.Response.model_id, db.Response.condition).where(
            db.Response.eval_run_id == run_id, db.Response.attempt_index == attempt
        )
    ).all()
    return {tuple(r) for r in rows}


def _request_for(item: EvalItem) -> tuple[str, bytes | None, str]:
    """Prompt, image bytes and the content hash used in the cache key."""
    q = item.question
    if item.condition is Condition.TEXT_TWIN:
        prompt = build_prompt(q.question_text, q.options_json, text_twin=q.text_twin)
        return prompt, None, hashlib.sha256(q.text_twin.encode()).hexdigest()
    image = resolve_image_path(item.scene.image_path).read_bytes()
    return build_prompt(q.question_text, q.options_json), image, item.scene.image_sha256


def _store(
    session: Session,
    run_id: str,
    model: str,
    item: EvalItem,
    attempt: int,
    result: RawResult,
) -> db.Response:
    q = item.question
    graded = grade(
        result.text,
        api_error=not result.ok,
        answer_format=AnswerFormat(q.answer_format),
        options=q.options_json,
        expected=q.expected_answer_json,
        tolerance=q.tolerance,
    )
    row = db.Response(
        id=response_id(run_id, q.id, model, item.condition.value, attempt),
        eval_run_id=run_id,
        question_id=q.id,
        model_id=model,
        condition=item.condition.value,
        attempt_index=attempt,
        raw_response=result.text,
        parsed_answer=graded.parsed_answer,
        status=graded.status.value,
        is_correct=graded.is_correct,
        latency_ms=result.latency_ms,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        error_message=result.error,
    )
    session.add(row)
    session.commit()
    return row


async def _run_model(
    session: Session,
    run_id: str,
    model: str,
    items: list[EvalItem],
    *,
    adapter: ProviderAdapter,
    limiter: RateLimiter,
    cache: ResponseCache,
    attempt: int,
    summary: RunSummary,
    db_lock: asyncio.Lock,
) -> None:
    async def one(item: EvalItem) -> None:
        prompt, image, content_hash = _request_for(item)
        key = cache_key(model, PROMPT_VERSION, content_hash, item.question.id,
                        item.condition.value, attempt)
        result = cache.get(key)
        from_cache = result is not None
        if result is None:
            async with limiter:
                result, tries = await call_with_retry(lambda: adapter.ask(prompt, image))
            cache.put(key, result)
        else:
            tries = 0
        async with db_lock:
            row = _store(session, run_id, model, item, attempt, result)
        summary.statuses[row.status] += 1
        summary.cached += from_cache
        log_event(
            "evaluate",
            event="response",
            run_id=run_id,
            model=model,
            question_id=item.question.id,
            condition=item.condition.value,
            status=row.status,
            is_correct=row.is_correct,
            latency_ms=row.latency_ms,
            tries=tries,
            cached=from_cache,
            error=(result.error or "")[:300] or None,
        )

    await asyncio.gather(*(one(item) for item in items))


async def run_evaluation(
    session: Session,
    *,
    run_id: str,
    dataset_ids: list[str],
    models: list[str],
    items: list[EvalItem],
    conditions: list[Condition],
    name: str = "evaluation",
    attempt: int = 0,
    cache: ResponseCache | None = None,
    adapter_factory: Callable[[str], ProviderAdapter] = make_adapter,
    limiter_factory: Callable[[str], RateLimiter] | None = None,
) -> RunSummary:
    """Evaluate `items` on every model; safe to stop and restart with the same run id."""
    cache = cache or ResponseCache()
    for model in models:
        ensure_model(session, model)
    run = ensure_run(session, run_id, dataset_ids, models, conditions, name)
    summary = RunSummary(run_id=run_id, planned=len(items) * len(models))
    done = _existing(session, run_id, attempt)
    limiters: dict[str, RateLimiter] = {}
    db_lock = asyncio.Lock()
    tasks = []
    for model in models:
        provider, _ = split_model_id(model)
        if provider not in limiters:
            limiters[provider] = (
                limiter_factory(provider) if limiter_factory else RateLimiter(*limits_for(provider))
            )
        todo = [i for i in items if (i.question.id, model, i.condition.value) not in done]
        summary.skipped_existing += len(items) - len(todo)
        tasks.append(
            _run_model(
                session, run_id, model, todo,
                adapter=adapter_factory(model), limiter=limiters[provider], cache=cache,
                attempt=attempt, summary=summary, db_lock=db_lock,
            )
        )
    log_event("evaluate", event="start", run_id=run_id, planned=summary.planned,
              skipped_existing=summary.skipped_existing, models=models)
    try:
        await asyncio.gather(*tasks)
        run.status = "completed"
    except BaseException:
        run.status = "interrupted"
        raise
    finally:
        run.finished_at = datetime.now(UTC)
        session.commit()
        api_errors = summary.statuses[ResponseStatus.API_ERROR.value]
        log_event("evaluate", event="finish", run_id=run_id, status=run.status,
                  statuses=dict(summary.statuses), cached=summary.cached, api_errors=api_errors)
    return summary
