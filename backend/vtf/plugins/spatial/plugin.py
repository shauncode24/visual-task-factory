"""The spatial family plug-in (spec §5.1.1), scoped to D24."""

from __future__ import annotations

from pathlib import Path

from vtf.core import config
from vtf.core.pipeline import PlannedGroup, SceneRequest, group_id_for
from vtf.core.schemas import (
    Answer,
    Difficulty,
    Family,
    FidelityReport,
    KnobSpec,
    ProfileSpec,
    QuestionRole,
    QuestionTemplate,
    RenderedImage,
    SpatialSpec,
)
from vtf.core.seeding import derive_seed
from vtf.plugins.spatial import fidelity, generator, groundtruth, questions, renderer

_DIFFICULTIES = (Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD)


def _as_spatial(spec: object) -> SpatialSpec:
    if not isinstance(spec, SpatialSpec):
        raise TypeError("the spatial plug-in takes SpatialSpec scenes")
    return spec


def seed_for_case(base: int, residue: int, *labels: object) -> int:
    """A derived seed whose containment case is `generator.CASES[residue]`."""
    value = derive_seed(base, *labels)
    return value - value % len(generator.CASES) + residue


class SpatialPlugin:
    name = "spatial"
    subtypes = ["containment", "count_shape"]
    factors = {name: list(levels) for name, levels in renderer.FACTORS.items()}
    knobs = {
        "containment_margin_px": KnobSpec(
            name="containment_margin_px", levels=[40, 30, 20, 14, 10, 7, 5, 3], unit="px"
        ),
    }

    def __init__(self, image_dir: Path | None = None) -> None:
        self.image_dir = image_dir if image_dir is not None else config.DATA_DIR / "images"

    def sample_spec(
        self,
        subtype: str,
        difficulty: Difficulty,
        profile: ProfileSpec,
        seed: int,
        knobs: dict[str, float] | None = None,
    ) -> SpatialSpec:
        return generator.sample_spec(subtype, difficulty, profile, seed, knobs)

    def render(self, spec: SpatialSpec, factors: dict[str, str]) -> RenderedImage:
        return renderer.render(_as_spatial(spec), factors, self.image_dir)

    def fidelity_check(self, spec: SpatialSpec, image_path: str | Path) -> FidelityReport:
        return fidelity.fidelity_check(_as_spatial(spec), image_path)

    def question_templates(self, spec: SpatialSpec) -> list[QuestionTemplate]:
        return questions.question_templates(_as_spatial(spec))

    def compute_answer(self, spec: SpatialSpec, q: QuestionTemplate) -> Answer:
        return groundtruth.compute_answer(_as_spatial(spec), q)

    def serialize_for_text(self, spec: SpatialSpec) -> str:
        return groundtruth.serialize_for_text(_as_spatial(spec))

    # --- Optional hooks (see vtf.core.pipeline) -------------------------------

    def applicable_factors(self, subtype: str) -> list[tuple[str, str]]:
        return [(name, levels[1]) for name, levels in renderer.FACTORS.items()]

    def check_constraints(self, spec: SpatialSpec) -> list[str]:
        return generator.check_constraints(_as_spatial(spec))

    def sample_control_spec(self, seed: int) -> SpatialSpec:
        return generator.control_spec(seed)

    def question_types(self, subtype: str) -> tuple[str, ...]:
        return questions.QUESTION_TYPES[subtype]

    def build_question(self, spec: SpatialSpec, question_type: str) -> QuestionTemplate | None:
        return questions.build_question(_as_spatial(spec), question_type)

    def dataset_plan(self, dataset_id: str, n: int, seed: int) -> list[PlannedGroup]:
        """`n` minimal-pair groups (3/5 containment, 2/5 counting), plus n/3 control
        and n/3 unanswerable scenes. Containment cases alternate within each
        difficulty, so yes and no are balanced."""
        plan: list[PlannedGroup] = []

        def add(subtype: str, difficulty: Difficulty, scene_seed: int,
                role: QuestionRole, factors: list[tuple[str, str]]) -> None:
            index = len(plan)
            request = SceneRequest(family=Family.SPATIAL, subtype=subtype, difficulty=difficulty,
                                   seed=scene_seed, role=role)
            plan.append(PlannedGroup(group_id=group_id_for(dataset_id, index),
                                     request=request, factors=factors))

        containment = round(n * 3 / 5)
        for i in range(containment):
            # per difficulty: inside, disjoint, inside, protrude, inside, ...
            residue = (i // 3) % len(generator.CASES)
            add("containment", _DIFFICULTIES[i % 3],
                seed_for_case(seed, residue, "spatial", len(plan)),
                QuestionRole.MAIN, self.applicable_factors("containment"))
        for i in range(n - containment):
            add("count_shape", _DIFFICULTIES[i % 3], derive_seed(seed, "spatial", len(plan)),
                QuestionRole.MAIN, self.applicable_factors("count_shape"))
        for i in range(max(1, n // 3)):
            add("containment", Difficulty.EASY, seed_for_case(seed, i % 2, "spatial", len(plan)),
                QuestionRole.CONTROL, [])
        for i in range(max(1, n // 3)):
            add("containment", _DIFFICULTIES[i % 3], derive_seed(seed, "spatial", len(plan)),
                QuestionRole.UNANSWERABLE, [])
        return plan
