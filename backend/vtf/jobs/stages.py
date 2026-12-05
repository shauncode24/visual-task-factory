"""The pipeline stages shared by the CLI commands and pipeline runs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.logging import log_event
from vtf.core.pipeline import PlannedGroup, generate_group, resolve_image_path
from vtf.core.registry import get_plugin
from vtf.core.schemas import QuestionRole, parse_scene_spec
from vtf.core.versions import GENERATOR_VERSION


def ensure_dataset(
    session: Session, dataset_id: str, *, name: str, seed: int, config: dict
) -> db.Dataset:
    """The dataset row, created with `config` if new. An existing one is left as it is."""
    stored = session.get(db.Dataset, dataset_id)
    if stored is None:
        stored = db.Dataset(
            id=dataset_id, name=name, version=GENERATOR_VERSION, seed=seed,
            config_json=config, generator_version=GENERATOR_VERSION)
        session.add(stored)
        session.commit()
    return stored


def _complete_groups(session: Session, dataset_id: str, plan: list[PlannedGroup]) -> set[str]:
    """Groups already stored in full: every variant, or a rejected base scene."""
    counts = dict(session.execute(
        select(db.Scene.group_id, func.count()).where(db.Scene.dataset_id == dataset_id)
        .group_by(db.Scene.group_id)).all())
    rejected = set(session.scalars(select(db.Scene.group_id).where(
        db.Scene.dataset_id == dataset_id, db.Scene.factor_name.is_(None),
        db.Scene.accepted.is_(False))))
    return {g.group_id for g in plan
            if g.group_id in rejected or counts.get(g.group_id, 0) >= 1 + len(g.factors)}


def generate_dataset(
    session: Session,
    plugin,
    dataset_id: str,
    plan: list[PlannedGroup],
    *,
    report: Callable[[str], None] = print,
) -> dict:
    """Generate, validate and store every group of the plan that is not stored yet."""
    done = _complete_groups(session, dataset_id, plan)
    for k, group in enumerate(plan, 1):
        if group.group_id in done:
            continue
        rows = generate_group(session, plugin, dataset_id, group)
        rejected = [r.reject_reason for r in rows if not r.accepted]
        report(f"[{k}/{len(plan)}] {group.request.subtype:<11} {group.request.role.value:<12}"
               f" {len(rows) - len(rejected)}/{len(rows)} accepted"
               + (f"  rejected: {rejected[0][:90]}" if rejected else ""))
    return summarise(session, dataset_id, report=report)


def summarise(session: Session, dataset_id: str, *, report: Callable[[str], None] = print) -> dict:
    scenes = session.scalars(select(db.Scene).where(
        db.Scene.dataset_id == dataset_id,
    )).all()
    scenes = [s for s in scenes if s.config_json.get("role") != QuestionRole.STAIRCASE.value]
    accepted = sum(s.accepted for s in scenes)
    reasons = Counter(s.reject_reason.split(":")[0] for s in scenes if not s.accepted)
    report(f"Dataset {dataset_id}: {accepted} accepted, {len(scenes) - accepted} rejected "
           f"{dict(reasons)}")
    summary = {"scenes": len(scenes), "accepted": accepted, "rejected": len(scenes) - accepted,
               "reject_stages": dict(reasons)}
    log_event("generate", event="summary", dataset_id=dataset_id, **summary)
    return summary


def revalidate(session: Session, dataset_id: str) -> tuple[int, list[str]]:
    """Re-run the fidelity check on every accepted scene; returns (checked, failed ids)."""
    scenes = session.scalars(select(db.Scene).where(
        db.Scene.dataset_id == dataset_id, db.Scene.accepted.is_(True))).all()
    failed = []
    for scene in scenes:
        report = get_plugin(scene.family).fidelity_check(
            parse_scene_spec(scene.spec_json), resolve_image_path(scene.image_path))
        if not report.passed:
            failed.append(scene.id)
        log_event("validate", scene_id=scene.id, passed=report.passed)
    log_event("validate", event="summary", dataset_id=dataset_id, checked=len(scenes),
              failed=failed)
    return len(scenes), failed
