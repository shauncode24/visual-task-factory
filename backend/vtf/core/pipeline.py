"""Scene validation pipeline (spec §5.1.6) and minimal-pair groups (spec §3.1).

Family-agnostic: everything family-specific goes through the plug-in. Besides
the `FamilyPlugin` protocol, plug-ins may offer these optional hooks:

- `check_constraints(spec) -> list[str]`: margin rules and factor applicability
- `readability_issues(spec) -> list[str]`: clipped or overlapping text
- `knob_check(spec, image_path) -> FidelityReport`: staircase render resolution
- `sample_control_spec(seed) -> SceneSpec`: a trivially easy control scene
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image
from pydantic import Field, ValidationError
from sqlalchemy.orm import Session

from vtf.core import config, db
from vtf.core.logging import log_event
from vtf.core.plugin import FamilyPlugin
from vtf.core.schemas import (
    Difficulty,
    Family,
    FidelityReport,
    NonEmptyStr,
    ProfileSpec,
    QuestionRole,
    RenderedImage,
    SceneSpec,
    VTFModel,
    parse_scene_spec,
)
from vtf.core.versions import GENERATOR_VERSION, RENDERER_VERSION, library_versions


# Runs started through `vtf pipeline` / the API; left out of the reported results.
PIPELINE_PREFIX = "PIPE-"


class SceneRequest(VTFModel):
    """Generation config for one base scene (validated in step 1 of §5.1.6)."""

    family: Family
    subtype: NonEmptyStr
    difficulty: Difficulty
    profile: ProfileSpec = Field(default_factory=ProfileSpec)
    seed: int = Field(ge=0)
    knobs: dict[str, float] | None = None
    role: QuestionRole = QuestionRole.MAIN


class PlannedGroup(VTFModel):
    """A base scene and the factor variants to render from the same data."""

    group_id: NonEmptyStr
    request: SceneRequest
    factors: list[tuple[str, str]] = Field(default_factory=list)


class _Rejected(Exception):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(f"{stage}: {message}")


def _digest(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()


def scene_id(dataset_id: str, group_id: str, factor: tuple[str, str] | None) -> str:
    return "S-" + _digest(dataset_id, group_id, factor)[:16]


def group_id_for(dataset_id: str, index: int) -> str:
    return "G-" + _digest(dataset_id, index)[:16]


def _stored_path(path: str) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(config.ROOT_DIR).as_posix()
    except ValueError:
        return resolved.as_posix()


def resolve_image_path(stored: str) -> Path:
    path = Path(stored)
    return path if path.is_absolute() else config.ROOT_DIR / path


def check_image_file(image: RenderedImage) -> list[str]:
    """Format, dimensions and metadata of the saved file (spec §5.1.6 step 5)."""
    issues: list[str] = []
    with Image.open(image.path) as opened:
        if opened.format != "PNG":
            issues.append(f"format is {opened.format}, not PNG")
        if opened.size != (image.width, image.height):
            issues.append(f"size is {opened.size}, expected {(image.width, image.height)}")
        if opened.info or opened.getexif():
            issues.append(f"metadata present: {sorted(opened.info)}")
    digest = hashlib.sha256(Path(image.path).read_bytes()).hexdigest()
    if digest != image.sha256 or Path(image.path).stem != digest:
        issues.append("file name or hash does not match the image bytes")
    return issues


def _hook(plugin: FamilyPlugin, name: str, *args: object) -> object | None:
    method = getattr(plugin, name, None)
    return method(*args) if callable(method) else None


def _sample(plugin: FamilyPlugin, request: SceneRequest) -> SceneSpec:
    if request.role is QuestionRole.CONTROL:
        sampler = getattr(plugin, "sample_control_spec", None)
        if sampler is None:
            raise ValueError(f"plug-in {plugin.name!r} has no control scenes")
        return sampler(request.seed)
    return plugin.sample_spec(
        request.subtype, request.difficulty, request.profile, request.seed, request.knobs
    )


def _with_factor(spec: SceneSpec, factor: tuple[str, str] | None) -> SceneSpec:
    if factor is None:
        return spec
    data = spec.model_dump(mode="json")
    data["factors"] = {**data["factors"], factor[0]: factor[1]}
    return parse_scene_spec(data)


def _fidelity_summary(report: FidelityReport) -> str:
    bad = [
        f"{e.item} ({e.metric}: expected {e.expected}, measured {e.measured})"
        for e in report.errors
        if e.error is None or e.error > report.tolerance.get(e.metric, 0)
    ]
    return "; ".join([*report.notes, *bad][:5]) or "failed"


def _run_stages(
    plugin: FamilyPlugin,
    request: SceneRequest,
    row: db.Scene,
    factor: tuple[str, str] | None,
    base_spec: SceneSpec | None,
) -> None:
    # 2. Structured data (Pydantic validation and verified characteristics).
    try:
        spec = _with_factor(base_spec or _sample(plugin, request), factor)
    except (ValueError, ValidationError) as exc:
        raise _Rejected("data", str(exc).splitlines()[0]) from exc
    row.spec_json = spec.model_dump(mode="json")

    # 3. Category-specific constraints and margin rules.
    if issues := _hook(plugin, "check_constraints", spec):
        raise _Rejected("constraints", "; ".join(issues))

    # 4. Render.
    try:
        image = plugin.render(spec, {})
    except ValueError as exc:
        raise _Rejected("render", str(exc)) from exc
    row.image_path = _stored_path(image.path)
    row.image_sha256 = image.sha256
    if image.calibration is not None:
        row.config_json = {
            **row.config_json,
            "render_metadata": {"calibration": image.calibration.model_dump()},
        }

    # 5. Dimensions, format, metadata, readability.
    issues = check_image_file(image) + list(_hook(plugin, "readability_issues", spec) or [])
    if issues:
        raise _Rejected("readability", "; ".join(issues))

    # 6. Fidelity (CV re-extraction), plus render resolution for staircase levels.
    report = plugin.fidelity_check(spec, image.path)
    if request.knobs and report.passed:
        knob = _hook(plugin, "knob_check", spec, image.path)
        if isinstance(knob, FidelityReport) and not knob.passed:
            report = report.model_copy(
                update={"passed": False, "notes": [*report.notes, *knob.notes]}
            )
    row.fidelity_status = "passed" if report.passed else "failed"
    row.fidelity_report_json = report.model_dump(mode="json")
    if not report.passed:
        raise _Rejected("fidelity", _fidelity_summary(report))


def validate_and_store_scene(
    session: Session,
    plugin: FamilyPlugin,
    dataset_id: str,
    request: SceneRequest,
    *,
    group_id: str,
    factor: tuple[str, str] | None = None,
    base_spec: SceneSpec | None = None,
) -> db.Scene:
    """Run every validation step and store the scene, accepted or rejected."""
    row = db.Scene(
        id=scene_id(dataset_id, group_id, factor),
        dataset_id=dataset_id,
        family=request.family.value,
        subtype=request.subtype,
        seed=request.seed,
        difficulty=request.difficulty.value,
        config_json=request.model_dump(mode="json"),
        generator_version=GENERATOR_VERSION,
        renderer_version=RENDERER_VERSION,
        library_versions_json=library_versions(),
        characteristics_json=request.profile.model_dump(mode="json"),
        group_id=group_id,
        factor_name=factor[0] if factor else None,
        factor_level=factor[1] if factor else None,
        accepted=False,
    )
    try:
        _run_stages(plugin, request, row, factor, base_spec)
        row.accepted, row.reject_reason = True, None
    except _Rejected as exc:
        row.accepted, row.reject_reason = False, str(exc)[:2000]
    session.merge(row)
    session.commit()
    log_event(
        "generate",
        event="scene",
        dataset_id=dataset_id,
        scene_id=row.id,
        group_id=group_id,
        subtype=row.subtype,
        role=request.role.value,
        factor=f"{factor[0]}={factor[1]}" if factor else "clean",
        accepted=row.accepted,
        reject_reason=row.reject_reason,
    )
    return row


def generate_group(
    session: Session, plugin: FamilyPlugin, dataset_id: str, group: PlannedGroup
) -> list[db.Scene]:
    """Store the clean base scene, then one sibling per factor from the same data."""
    base = validate_and_store_scene(
        session, plugin, dataset_id, group.request, group_id=group.group_id
    )
    if not base.accepted or base.spec_json is None:
        return [base]
    spec = parse_scene_spec(base.spec_json)
    siblings = [
        validate_and_store_scene(
            session,
            plugin,
            dataset_id,
            group.request,
            group_id=group.group_id,
            factor=factor,
            base_spec=spec,
        )
        for factor in group.factors
    ]
    return [base, *siblings]
