"""M2 Question Engine (spec §5.2): decides what to ask, never the answer.

One question per scene variant: a question is built once from the clean base
scene of a minimal-pair group and stored for every accepted sibling, so the
question is identical across the pair. Main question types are stratified
across groups. This module must not import the ground-truth engine.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
from scipy.stats import chi2
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.logging import log_event
from vtf.core.plugin import FamilyPlugin
from vtf.core.schemas import (
    Family,
    QuestionRecord,
    QuestionRole,
    QuestionTemplate,
    parse_scene_spec,
)
from vtf.core.seeding import derive_seed, make_rng

SPECIAL_TYPE = {QuestionRole.CONTROL: "control", QuestionRole.UNANSWERABLE: "unanswerable"}


@dataclass
class QuestionStats:
    created: int = 0
    duplicates: int = 0
    skipped_groups: list[str] = field(default_factory=list)
    by_type: Counter = field(default_factory=Counter)


def canonical_hash(spec_json: dict, template: QuestionTemplate) -> str:
    """Dedupe key (spec §5.2.2): spec (with factors), question type and referents."""
    payload = {
        "spec": spec_json,
        "type": template.question_type,
        "params": template.params,
        "referents": sorted(template.referents),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def question_id(scene_id: str, question_type: str) -> str:
    digest = hashlib.sha256(f"{scene_id}|{question_type}".encode()).hexdigest()
    return "Q-" + digest[:16]


def stratified_types(
    subtypes: list[str], types_for: dict[str, tuple[str, ...]], seed: int
) -> list[str]:
    """Assign one type per group so every subtype covers its types evenly."""
    rng = make_rng(derive_seed(seed, "stratify"))
    queues: dict[str, list[str]] = defaultdict(list)
    assigned = []
    for subtype in subtypes:
        if not queues[subtype]:
            queues[subtype] = [types_for[subtype][i] for i in rng.permutation(len(types_for[subtype]))]
        assigned.append(queues[subtype].pop())
    return assigned


def _choose(
    plugin: FamilyPlugin, spec, wanted: str, candidates: tuple[str, ...], counts: Counter
) -> QuestionTemplate | None:
    """The wanted type, or else the least-used type that can be asked unambiguously."""
    fallback = sorted((t for t in candidates if t != wanted), key=lambda t: (counts[t], t))
    for question_type in [wanted, *fallback]:
        template = plugin.build_question(spec, question_type)
        if template is not None:
            return template
    return None


def build_dataset_questions(
    session: Session, plugin: FamilyPlugin, dataset_id: str, seed: int,
    *, types: set[str] | None = None,
) -> QuestionStats:
    """Create question rows (with no answer) for every accepted scene of the dataset.

    `types` restricts the main questions to the chosen types where a scene allows one.
    """
    scenes = session.scalars(
        select(db.Scene)
        .where(db.Scene.dataset_id == dataset_id, db.Scene.family == plugin.name)
        .order_by(db.Scene.id)
    ).all()
    groups: dict[str, list[db.Scene]] = defaultdict(list)
    for scene in scenes:
        groups[scene.group_id].append(scene)
    bases = sorted(
        (s for s in scenes if s.factor_name is None and s.accepted), key=lambda s: s.group_id
    )
    main = [b for b in bases if b.config_json.get("role", "main") == QuestionRole.MAIN.value]
    table = _types_table(plugin, main)
    if types:
        table = {s: tuple(t for t in allowed if t in types) or allowed
                 for s, allowed in table.items()}
    wanted = dict(
        zip(
            (b.group_id for b in main),
            stratified_types([b.subtype for b in main], table, seed),
        )
    )

    stats = QuestionStats()
    seen: set[str] = set()
    for base in bases:
        role = QuestionRole(base.config_json.get("role", "main"))
        spec = parse_scene_spec(base.spec_json)
        if role in SPECIAL_TYPE:
            template = plugin.build_question(spec, SPECIAL_TYPE[role])
        else:
            template = _choose(
                plugin, spec, wanted[base.group_id], table[base.subtype], stats.by_type,
            )
        if template is None:
            stats.skipped_groups.append(base.group_id)
            log_event("questions", event="skipped_group", group_id=base.group_id)
            continue
        stats.by_type[template.question_type] += 1
        for scene in groups[base.group_id]:
            if not scene.accepted:
                continue
            key = canonical_hash(scene.spec_json, template)
            if key in seen or session.get(db.Question, question_id(scene.id, template.question_type)):
                stats.duplicates += 1
                log_event("questions", event="duplicate", scene_id=scene.id)
                continue
            seen.add(key)
            _store(session, scene, template)
            stats.created += 1
    session.commit()
    log_event(
        "questions",
        event="summary",
        dataset_id=dataset_id,
        family=plugin.name,
        created=stats.created,
        duplicates=stats.duplicates,
        skipped_groups=len(stats.skipped_groups),
        by_type=dict(stats.by_type),
    )
    return stats


def add_question(
    session: Session, plugin: FamilyPlugin, scene: db.Scene, question_type: str,
    role: QuestionRole,
) -> db.Question:
    """The stored question of one scene, built on first use (the staircase)."""
    key = question_id(scene.id, question_type)
    if (stored := session.get(db.Question, key)) is not None:
        return stored
    template = plugin.build_question(parse_scene_spec(scene.spec_json), question_type)
    if template is None:
        raise ValueError(f"{scene.id}: no unambiguous {question_type} question")
    _store(session, scene, template.model_copy(update={"role": role}))
    session.commit()
    return session.get(db.Question, key)


def _types_table(plugin: FamilyPlugin, bases: list[db.Scene]) -> dict[str, tuple[str, ...]]:
    return {b.subtype: plugin.question_types(b.subtype) for b in bases}


def _store(session: Session, scene: db.Scene, template: QuestionTemplate) -> None:
    record = QuestionRecord(
        question_id=question_id(scene.id, template.question_type),
        scene_id=scene.id,
        family=Family(scene.family),
        subtype=scene.subtype,
        question_type=template.question_type,
        difficulty=scene.difficulty,
        question=template.question,
        answer_format=template.answer_format,
        options=template.options,
        role=template.role,
    )
    session.add(
        db.Question(
            id=record.question_id,
            scene_id=record.scene_id,
            question_type=record.question_type,
            difficulty=record.difficulty.value,
            question_text=record.question,
            answer_format=record.answer_format.value,
            options_json=record.options,
            params_json=dict(template.params),
            role=record.role.value,
        )
    )
    log_event(
        "questions",
        event="question",
        question_id=record.question_id,
        scene_id=scene.id,
        question_type=record.question_type,
        role=record.role.value,
    )


def yes_no_shares(answers: list[tuple[str, str, str]]) -> dict[tuple[str, str], float]:
    """Share of "yes" per (question type, difficulty); spec §5.2.2 requires 0.5.

    Takes (question_type, difficulty, expected answer) triples, so the check
    runs in tests and reports, never inside question generation.
    """
    totals: Counter = Counter()
    yes: Counter = Counter()
    for question_type, difficulty, answer in answers:
        totals[(question_type, difficulty)] += 1
        yes[(question_type, difficulty)] += answer == "yes"
    return {key: yes[key] / totals[key] for key in totals}


def position_balance_pvalue(positions: list[int], n_options: list[int]) -> float:
    """Chi-square p-value that the correct option's position is uniform.

    Positions are compared with a uniform spread separately for each number of
    options, and the statistics are pooled.
    """
    statistic, dof = 0.0, 0
    for n in sorted(set(n_options)):
        observed = np.bincount(
            [p for p, k in zip(positions, n_options) if k == n], minlength=n
        )
        expected = observed.sum() / n
        if expected < 5:
            continue  # too few questions with this many options to test
        statistic += float(((observed - expected) ** 2 / expected).sum())
        dof += n - 1
    return float(chi2.sf(statistic, dof)) if dof else 1.0
