"""`vtf harden`: turn one model's weak spots into a verified, exportable hard set.

An orchestrator like `staircase_run`: it reads stored results, plans where the model is weak
(`vtf.analysis.harden`), generates scenes there through the normal pipeline (every scene
passes config, data, margin, render, readability and fidelity checks; rejections are stored with a
reason), adds questions (M2) and ground truth (M3), and writes the set to disk. It never calls a
model. The export keeps the answers apart from what a model may see (spec rule 5).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis.data import load_responses
from vtf.analysis.harden import KnobTarget, Skipped, SkillTarget, knob_targets, skill_targets
from vtf.analysis.report import breakpoint_tables
from vtf.core import config, db
from vtf.core.logging import log_event
from vtf.core.pipeline import SceneRequest, group_id_for, scene_id, validate_and_store_scene
from vtf.core.registry import get_plugin
from vtf.core.schemas import Difficulty, Family, QuestionRole
from vtf.core.seeding import derive_seed
from vtf.core.versions import GENERATOR_VERSION, RENDERER_VERSION, library_versions
from vtf.groundtruth.engine import fill_ground_truth
from vtf.jobs.settings import KNOB_LABELS, SUBTYPE_LABELS
from vtf.jobs.stages import ensure_dataset
from vtf.questions.engine import add_question
from vtf.staircase_run import KNOBS, SCENE_TRIES, _question, _scene, plugin_knob

NOTE = ("items.jsonl is what a model may be shown: image, question and options only. "
        "answer_key.jsonl holds the ground truth, seeds and configs and must never be sent to a "
        "model. Images are named by their SHA-256.")


class NothingToHarden(ValueError):
    """The model has no breakpoint and no unreliable skill in these runs."""


@dataclass
class HardenResult:
    dataset_id: str
    folder: Path
    items: int = 0
    scenes_tried: int = 0
    rejected: int = 0
    targets: list[str] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)


def dataset_id_for(model: str, seed: int) -> str:
    return f"hardened-{re.sub(r'[^a-z0-9]+', '-', model.lower()).strip('-')}-s{seed}"


def _levels_of(knob: str) -> list[float]:
    return get_plugin(KNOBS[knob].family.value).knobs[plugin_knob(knob)].levels


def plan(
    session: Session, model: str, eval_runs: list[str], stair_runs: list[str]
) -> tuple[list[KnobTarget], list[SkillTarget], list[Skipped]]:
    """Where to aim, from the stored answers and breakpoint searches of `model`."""
    answers = load_responses(session, eval_runs) if eval_runs else pd.DataFrame()
    table = breakpoint_tables(session, stair_runs)[0] if stair_runs else pd.DataFrame()
    knobs, skipped = knob_targets(table, model, _levels_of, KNOB_LABELS)
    skills = skill_targets(answers, model, SUBTYPE_LABELS) if not answers.empty else []
    return knobs, skills, skipped


def _skill_scene(
    session: Session, dataset_id: str, seed: int, family: str, subtype: str, index: int,
    rejects: Counter,
) -> db.Scene | None:
    """The accepted hard scene `index` of a scene type, generated on first use."""
    plugin = get_plugin(family)
    group = group_id_for(f"{dataset_id}|skill|{family}|{subtype}", index)
    stored = session.get(db.Scene, scene_id(dataset_id, group, None))
    if stored is not None and stored.accepted:
        return stored
    for attempt in range(SCENE_TRIES):
        request = SceneRequest(
            family=Family(family), subtype=subtype, difficulty=Difficulty.HARD,
            seed=derive_seed(seed, "skill", family, subtype, index, attempt),
            role=QuestionRole.MAIN)
        row = validate_and_store_scene(session, plugin, dataset_id, request, group_id=group)
        if row.accepted:
            return row
        rejects[(row.reject_reason or "").split(":")[0] or "rejected"] += 1
    return None


def _image_file(scene: db.Scene) -> Path:
    path = Path(scene.image_path)
    return path if path.is_absolute() else config.ROOT_DIR / path


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows),
                    encoding="utf-8")


def export(
    session: Session, dataset_id: str, found: dict[str, dict], folder: Path, manifest: dict
) -> int:
    """Write items.jsonl (no answers), answer_key.jsonl, images/ and manifest.json."""
    (folder / "images").mkdir(parents=True, exist_ok=True)
    items, keys = [], []
    for qid, target in found.items():
        question, scene = session.execute(
            select(db.Question, db.Scene).join(db.Scene, db.Question.scene_id == db.Scene.id)
            .where(db.Question.id == qid)).one()
        if not scene.accepted or question.answer_hash is None:
            continue
        name = f"{scene.image_sha256}.png"
        source = _image_file(scene)
        if hashlib.sha256(source.read_bytes()).hexdigest() != scene.image_sha256:
            raise RuntimeError(f"{source}: the image does not match its stored SHA-256")
        shutil.copyfile(source, folder / "images" / name)
        items.append({"item_id": question.id, "image": f"images/{name}",
                      "question": question.question_text, "answer_format": question.answer_format,
                      "options": question.options_json})
        keys.append({
            "item_id": question.id, "expected_answer": question.expected_answer_json,
            "tolerance": question.tolerance, "answer_hash": question.answer_hash,
            "family": scene.family, "subtype": scene.subtype,
            "question_type": question.question_type, "difficulty": question.difficulty,
            "target": target, "scene_id": scene.id, "image_sha256": scene.image_sha256,
            "seed": scene.seed, "config": scene.config_json, "spec": scene.spec_json,
            "text_twin": question.text_twin, "fidelity": scene.fidelity_status,
            "generator_version": scene.generator_version,
            "renderer_version": scene.renderer_version,
            "library_versions": scene.library_versions_json,
        })
    _write_jsonl(folder / "items.jsonl", items)
    _write_jsonl(folder / "answer_key.jsonl", keys)
    manifest = {**manifest, "items": len(items), "note": NOTE}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str),
                                          encoding="utf-8")
    return len(items)


def harden(
    session: Session, *, model: str, eval_runs: list[str], stair_runs: list[str], out: Path,
    seed: int = 42, per_target: int = 6, source: str = "",
    report: Callable[[str], None] = print,
) -> HardenResult:
    knobs, skills, skipped = plan(session, model, eval_runs, stair_runs)
    if not knobs and not skills:
        why = "; ".join(f"{s.what} ({s.reason})" for s in skipped)
        raise NothingToHarden(
            f"{model} has no breakpoint to aim below and no unreliable skill in these runs"
            + (f": {why}" if why else ""))
    dataset_id = dataset_id_for(model, seed)
    folder = out / dataset_id
    result = HardenResult(dataset_id, folder, skipped=skipped)
    ensure_dataset(session, dataset_id, name=f"Hard set for {model}", seed=seed, config={
        "kind": "hardened", "model": model, "eval_runs": eval_runs, "stair_runs": stair_runs})
    aim = derive_seed(seed, "harden", model)  # not the staircase's own scenes
    found: dict[str, dict] = {}
    rejects: Counter = Counter()
    families: set[str] = set()

    for target in knobs:
        report(f"aiming below: {target.reason}")
        result.targets.append(target.reason)
        for level in target.levels:
            for trial in range(1, per_target + 1):
                result.scenes_tried += 1
                try:
                    scene = _scene(session, dataset_id, target.knob, level, trial, aim,
                                   QuestionRole.MAIN)
                    question = _question(session, dataset_id, target.knob, scene, QuestionRole.MAIN)
                except ValueError as exc:
                    rejects[str(exc).split("rendered: ")[-1][:80]] += 1
                    continue
                families.add(KNOBS[target.knob].family.value)
                found.setdefault(question.id, {"kind": "breakpoint", "knob": target.knob,
                                               "level": level})

    for target in skills:
        report(f"aiming at: {target.reason}")
        result.targets.append(target.reason)
        plugin = get_plugin(target.family)
        subtypes = ([target.subtype] if target.subtype else
                    [s for s in plugin.subtypes if target.question_type in plugin.question_types(s)])
        count = per_target if target.subtype else max(1, math.ceil(per_target / len(subtypes)))
        for subtype in subtypes:
            types = [target.question_type] if target.question_type else plugin.question_types(subtype)
            for index in range(count):
                result.scenes_tried += 1
                scene = _skill_scene(session, dataset_id, aim, target.family, subtype, index, rejects)
                if scene is None:
                    continue
                families.add(target.family)
                for qtype in types:
                    try:
                        question = add_question(session, plugin, scene, qtype, QuestionRole.MAIN)
                    except ValueError:  # no unambiguous question of this type on this scene
                        continue
                    found.setdefault(question.id, {"kind": "weak_skill", "skill": target.label,
                                                   "question_type": qtype})
    for family in sorted(families):
        fill_ground_truth(session, get_plugin(family), dataset_id)
    result.rejected = sum(rejects.values())
    manifest = {
        "dataset_id": dataset_id, "model": model, "source": source, "eval_runs": eval_runs,
        "stair_runs": stair_runs, "seed": seed, "per_target": per_target,
        "targets": result.targets,
        "skipped": [{"what": s.what, "reason": s.reason} for s in skipped],
        "scenes_tried": result.scenes_tried, "rejected": result.rejected,
        "reject_reasons": dict(rejects), "generator_version": GENERATOR_VERSION,
        "renderer_version": RENDERER_VERSION, "library_versions": library_versions(),
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    result.items = export(session, dataset_id, found, folder, manifest)
    log_event("harden", event="done", dataset_id=dataset_id, model=model, items=result.items,
              tried=result.scenes_tried, rejected=result.rejected)
    report(f"{result.items} verified items written to {folder}")
    return result
