"""What a pipeline run can be told to do, and what it will cost (spec §9.1)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.pipeline import PlannedGroup
from vtf.core.registry import get_plugin
from vtf.core.schemas import Difficulty, Family, QuestionRole
from vtf.evaluation.adapters import split_model_id
from vtf.evaluation.limits import limits_for
from vtf.plugins import load_plugins
from vtf.staircase_run import DEFAULT_KNOBS, KNOBS, plugin_knob

STAGES = ("generate", "validate", "questions", "evaluate", "staircase", "analyze")
STAGE_LABELS = {
    "generate": "Create images",
    "validate": "Check images",
    "questions": "Write questions and correct answers",
    "evaluate": "Ask the models (answers are graded as they arrive)",
    "staircase": "Find breakpoints",
    "analyze": "Analyse",
}
CHECK_ROLES = (QuestionRole.CONTROL.value, QuestionRole.UNANSWERABLE.value)

# Plain-English names for the form and the results.
FAMILY_LABELS = {"charts": "Charts", "spatial": "Shape scenes"}
SUBTYPE_LABELS = {
    "bar": "Bar chart", "grouped_bar": "Grouped bar chart", "line": "Line chart",
    "pie": "Pie chart", "containment": "Is one shape inside another?",
    "count_shape": "Counting shapes",
}
FACTOR_LABELS = {
    "baseline": "Truncated axis", "gridlines": "Gridlines off",
    "value_labels": "Value labels hidden", "color_similarity": "Similar colours",
    "degrade": "Blur / JPEG compression", "distractors": "Extra shapes",
    "background_noise": "Image noise",
}
KNOB_LABELS = {
    "top2_gap_pct": "Gap between the top two bars",
    "category_load": "Number of bars",
    "top2_gap_pct_nolabels": "Gap between the top two bars, value labels hidden",
    "category_load_nolabels": "Number of bars, value labels hidden",
    "containment_margin_px": "Containment margin",
}

# requests per day allowed by the free tier (docs/MODEL_REGISTRY.md); a warning only
DAILY_CALLS = {"gemini": 500, "groq": 85}
DEFAULT_LATENCY_S = {"gemini": 3.0, "groq": 3.0, "openrouter": 5.0, "nvidia": 8.0,
                     "ollama": 20.0}
SECONDS_PER_IMAGE = 0.6  # render plus fidelity check

PRESETS = {
    "quick": {"n": 6, "factors": [], "text_twin": True, "include_checks": True,
              "staircase": False},
    "full": {"n": 30, "factors": None, "text_twin": True, "include_checks": True,
             "staircase": True},
}


class RunSettings(BaseModel):
    """Every filter of one pipeline run. An empty list means "all"."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field("", max_length=120)
    families: list[Family] = Field(default_factory=lambda: [Family.CHARTS], min_length=1)
    models: list[str] = Field(default_factory=list)
    n: int = Field(6, ge=3, le=60, description="Base scenes per family")
    seed: int = Field(42, ge=0, le=2**31 - 1)
    subtypes: list[str] = Field(default_factory=list)
    difficulties: list[Difficulty] = Field(default_factory=list)
    factors: list[str] | None = Field(None, description="Visual changes; null = all, [] = none")
    question_types: list[str] = Field(default_factory=list)
    include_checks: bool = Field(True, description="Control and unanswerable questions")
    text_twin: bool = Field(True, description="Also ask with the data as text")
    staircase: bool = False
    knobs: list[str] = Field(default_factory=list)
    trials: int = Field(30, ge=8, le=30)
    stages: list[Literal["generate", "validate", "questions", "evaluate", "staircase",
                         "analyze"]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _known_values(self) -> RunSettings:
        load_plugins()
        families = [f.value for f in self.families]
        plugins = [get_plugin(f) for f in families]
        subtypes = {s for p in plugins for s in p.subtypes}
        if unknown := set(self.subtypes) - subtypes:
            raise ValueError(f"unknown scene types for {families}: {sorted(unknown)}")
        factors = {f for p in plugins for f in p.factors}
        if unknown := set(self.factors or []) - factors:
            raise ValueError(f"unknown visual changes for {families}: {sorted(unknown)}")
        types = {t for p in plugins for s in p.subtypes for t in p.question_types(s)}
        if unknown := set(self.question_types) - types:
            raise ValueError(f"unknown question types for {families}: {sorted(unknown)}")
        if unknown := set(self.knobs) - set(self.available_knobs()):
            raise ValueError(f"unknown breakpoint knobs for {families}: {sorted(unknown)}")
        for model in self.models:
            split_model_id(model)
        if not self.models and set(self.active_stages()) & {"evaluate", "staircase"}:
            raise ValueError("choose at least one model")
        for family in families:
            if not plan_family(self, family)[1]:
                raise ValueError(f"these filters leave no {family} scenes; relax them")
        return self

    def available_knobs(self) -> list[str]:
        families = {f.value for f in self.families}
        return [name for name, knob in KNOBS.items() if knob.family.value in families]

    def active_knobs(self) -> list[str]:
        return self.knobs or [k for k in self.available_knobs() if k in DEFAULT_KNOBS]

    def active_stages(self) -> list[str]:
        """The stages to run, in pipeline order."""
        chosen = self.stages or [s for s in STAGES if s != "staircase" or self.staircase]
        return [s for s in STAGES if s in chosen]


def dataset_id_for(settings: RunSettings, family: str) -> str:
    """Unfiltered settings name the standard dataset; any filter gets its own id."""
    plugin = get_plugin(family)
    filters = {
        "subtypes": sorted(set(settings.subtypes) & set(plugin.subtypes)),
        "difficulties": sorted(d.value for d in settings.difficulties),
        "factors": None if settings.factors is None
        else sorted(set(settings.factors) & set(plugin.factors)),
        "question_types": sorted(settings.question_types),
        "include_checks": settings.include_checks,
    }
    base = f"{family}-n{settings.n}-s{settings.seed}"
    plain = {"subtypes": [], "difficulties": [], "factors": None, "question_types": [],
             "include_checks": True}
    if filters == plain:
        return base
    digest = hashlib.sha256(json.dumps(filters, sort_keys=True).encode()).hexdigest()
    return f"{base}-f{digest[:6]}"


def plan_family(settings: RunSettings, family: str) -> tuple[str, list[PlannedGroup]]:
    """The dataset id and the filtered generation plan of one family.

    Filtering keeps the plug-in's seeds, so a filtered run renders the same data
    as the matching part of the full dataset.
    """
    load_plugins()
    plugin = get_plugin(family)
    dataset_id = dataset_id_for(settings, family)
    # A subtype or question-type filter that names nothing in this family does not apply to it.
    subtypes = set(settings.subtypes) & set(plugin.subtypes)
    types = set(settings.question_types) & {
        t for s in plugin.subtypes for t in plugin.question_types(s)}
    difficulties = set(settings.difficulties)
    plan = []
    for group in plugin.dataset_plan(dataset_id, settings.n, settings.seed):
        request = group.request
        if request.role.value in CHECK_ROLES:
            if not settings.include_checks:
                continue
        else:
            if subtypes and request.subtype not in subtypes:
                continue
            if difficulties and request.difficulty not in difficulties:
                continue
            if types and not types & set(plugin.question_types(request.subtype)):
                continue
        if settings.factors is not None:
            group = group.model_copy(update={
                "factors": [f for f in group.factors if f[0] in settings.factors]})
        plan.append(group)
    if not any(g.request.role is QuestionRole.MAIN for g in plan):
        return dataset_id, []
    return dataset_id, plan


def pipeline_options() -> dict:
    """Everything the New Run form offers."""
    load_plugins()
    families = []
    for family in Family:
        plugin = get_plugin(family.value)
        families.append({
            "id": family.value,
            "label": FAMILY_LABELS[family.value],
            "subtypes": [{"id": s, "label": SUBTYPE_LABELS.get(s, s),
                          "question_types": list(plugin.question_types(s))}
                         for s in plugin.subtypes],
            "factors": [{"id": f, "label": FACTOR_LABELS.get(f, f), "levels": list(levels)}
                        for f, levels in plugin.factors.items()],
            "knobs": [{"id": name, "label": KNOB_LABELS[name], "unit": plugin.knobs[plugin_knob(name)].unit,
                       "default": name in DEFAULT_KNOBS,
                       "levels": plugin.knobs[plugin_knob(name)].levels}
                      for name, knob in KNOBS.items() if knob.family is family],
        })
    return {
        "families": families,
        "difficulties": [d.value for d in Difficulty],
        "presets": PRESETS,
        "stages": [{"id": s, "label": STAGE_LABELS[s]} for s in STAGES],
        "defaults": {"seed": 42, "n": 6, "trials": 30},
        "limits": {"n": [3, 60], "trials": [8, 30]},
        "promise": "Correct answers, seeds and settings are never sent to a model. "
                   "No AI writes the questions, the answers or the grades.",
    }


def _latency_s(session: Session | None, model: str) -> float:
    if session is not None:
        value = session.scalar(select(func.avg(db.Response.latency_ms)).where(
            db.Response.model_id == model, db.Response.status != "api_error"))
        if value:
            return float(value) / 1000
    return DEFAULT_LATENCY_S[split_model_id(model)[0]]


def calls_last_day(session: Session, model: str) -> int:
    since = datetime.now(UTC) - timedelta(hours=24)
    return session.scalar(select(func.count()).select_from(db.Response).where(
        db.Response.model_id == model, db.Response.created_at >= since)) or 0


def planned_counts(settings: RunSettings) -> dict:
    """Images and calls per model that these settings lead to (an upper estimate)."""
    stages = settings.active_stages()
    families = []
    for family in settings.families:
        dataset_id, plan = plan_family(settings, family.value)
        images = sum(1 + len(g.factors) for g in plan)
        twins = sum(g.request.role is QuestionRole.MAIN for g in plan) if settings.text_twin else 0
        families.append({"family": family.value, "dataset_id": dataset_id, "scenes": len(plan),
                         "images": images, "text_questions": twins})
    images = sum(f["images"] for f in families)
    twins = sum(f["text_questions"] for f in families)
    evaluate = images + twins if "evaluate" in stages else 0
    stairs = len(settings.active_knobs()) * settings.trials if "staircase" in stages else 0
    return {"families": families, "images": images, "image_questions": images,
            "text_questions": twins, "evaluate_calls_per_model": evaluate,
            "breakpoint_calls_per_model": stairs}


def estimate(settings: RunSettings, session: Session | None = None) -> dict:
    counts = planned_counts(settings)
    per_model = counts["evaluate_calls_per_model"] + counts["breakpoint_calls_per_model"]
    models, warnings, seconds = [], [], []
    for model in settings.models:
        provider = split_model_id(model)[0]
        per_minute, concurrency = limits_for(provider)
        rate = min(per_minute / 60, concurrency / max(_latency_s(session, model), 0.1))
        time_s = per_model / rate if per_model else 0.0
        seconds.append(time_s)
        models.append({"model": model, "calls": per_model, "minutes": round(time_s / 60, 1)})
        if limit := DAILY_CALLS.get(provider):
            used = calls_last_day(session, model) if session is not None else 0
            if used + per_model > limit:
                warnings.append(
                    f"{model}: about {per_model} calls planned and {used} made in the last 24 "
                    f"hours; the free tier allows about {limit} a day. The run may stall; it can "
                    "be resumed later.")
    if session is not None:
        for family in counts["families"]:
            if session.get(db.Dataset, family["dataset_id"]) is not None:
                warnings.append(f"Images of {family['dataset_id']} already exist and are reused. "
                                "Identical earlier model calls are answered from the cache.")
    total = counts["images"] * SECONDS_PER_IMAGE + max(seconds, default=0.0)
    return {**counts, "models": models, "total_calls": per_model * len(settings.models),
            "minutes": round(total / 60, 1), "warnings": warnings,
            "note": "An estimate: calls and time are upper bounds before cached answers."}
