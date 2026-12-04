"""The charts family plug-in (spec §5.1.1)."""

from __future__ import annotations

from pathlib import Path

from vtf.core import config
from vtf.core.pipeline import PlannedGroup, SceneRequest, group_id_for
from vtf.core.schemas import (
    Answer,
    ChartSpec,
    Difficulty,
    Family,
    FidelityReport,
    KnobSpec,
    ProfileSpec,
    QuestionRole,
    QuestionTemplate,
    RenderedImage,
)
from vtf.core.seeding import derive_seed
from vtf.plugins.charts import fidelity, generator, groundtruth, questions, renderer

_BAR_PROFILES: tuple[list[str], ...] = (
    [],
    ["near_identical_values"],
    ["one_extreme_value"],
    ["outlier"],
    ["duplicate_value"],
)
_DISTRIBUTIONS = ("uniform", "normal", "skewed", "clustered")
_DIFFICULTIES = (Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD)
FACTOR_SUBTYPES = ("bar", "grouped_bar", "line")  # minimal pairs (E2)


def _as_chart(spec: object) -> ChartSpec:
    if not isinstance(spec, ChartSpec):
        raise TypeError("the charts plug-in takes ChartSpec scenes")
    return spec


class ChartsPlugin:
    name = "charts"
    subtypes = ["bar", "grouped_bar", "line", "pie"]
    factors = {name: list(levels) for name, levels in renderer.FACTORS.items()}
    knobs = {
        "top2_gap_pct": KnobSpec(
            name="top2_gap_pct", levels=[50, 35, 25, 18, 12, 8, 5, 3, 2, 1], unit="% of max"
        ),
        "category_load": KnobSpec(
            name="category_load", levels=[4, 6, 8, 10, 12, 14, 16, 20], unit="bars"
        ),
    }

    def __init__(self, image_dir: Path | None = None) -> None:
        self.image_dir = image_dir if image_dir is not None else config.DATA_DIR / "images"

    # --- FamilyPlugin ---------------------------------------------------------

    def sample_spec(
        self,
        subtype: str,
        difficulty: Difficulty,
        profile: ProfileSpec,
        seed: int,
        knobs: dict[str, float] | None = None,
    ) -> ChartSpec:
        return generator.sample_spec(subtype, difficulty, profile, seed, knobs)

    def render(self, spec: ChartSpec, factors: dict[str, str]) -> RenderedImage:
        return renderer.render(_as_chart(spec), factors, self.image_dir)

    def fidelity_check(self, spec: ChartSpec, image_path: str | Path) -> FidelityReport:
        return fidelity.fidelity_check(_as_chart(spec), image_path)

    def question_templates(self, spec: ChartSpec) -> list[QuestionTemplate]:
        return questions.question_templates(_as_chart(spec))

    def compute_answer(self, spec: ChartSpec, q: QuestionTemplate) -> Answer:
        return groundtruth.compute_answer(_as_chart(spec), q)

    def serialize_for_text(self, spec: ChartSpec) -> str:
        return groundtruth.serialize_for_text(_as_chart(spec))

    # --- Optional hooks (see vtf.core.pipeline) -------------------------------

    def applicable_factors(self, subtype: str) -> list[tuple[str, str]]:
        return [
            (name, renderer.FACTORS[name][1])
            for name, subtypes in renderer.FACTOR_SUBTYPES.items()
            if subtype in subtypes
        ]

    def check_constraints(self, spec: ChartSpec) -> list[str]:
        chart = _as_chart(spec)
        try:
            factors = renderer.resolve_factors(chart)
        except ValueError as exc:
            return [str(exc)]
        if factors["baseline"] == "truncated" and renderer.truncated_lower(chart) is None:
            return ["the axis cannot be truncated for data reaching zero"]
        return []

    def readability_issues(self, spec: ChartSpec) -> list[str]:
        return renderer.check_readability(renderer.build_figure(_as_chart(spec)))

    def knob_check(self, spec: ChartSpec, image_path: str | Path) -> FidelityReport:
        return fidelity.knob_resolution_check(_as_chart(spec), image_path)

    def sample_control_spec(self, seed: int) -> ChartSpec:
        return generator.control_spec(seed)

    def question_types(self, subtype: str) -> tuple[str, ...]:
        return questions.QUESTION_TYPES[subtype]

    def build_question(self, spec: ChartSpec, question_type: str) -> QuestionTemplate | None:
        return questions.build_question(_as_chart(spec), question_type)

    def dataset_plan(self, dataset_id: str, n: int, seed: int) -> list[PlannedGroup]:
        """`n` minimal-pair groups (bar, grouped bar, line), about 2n/3 pies, and
        n/3 control scenes and n/3 scenes for unanswerable questions."""
        plan: list[PlannedGroup] = []

        def add(subtype: str, difficulty: Difficulty, profile: ProfileSpec,
                role: QuestionRole, factors: list[tuple[str, str]]) -> None:
            index = len(plan)
            request = SceneRequest(
                family=Family.CHARTS,
                subtype=subtype,
                difficulty=difficulty,
                profile=profile,
                seed=derive_seed(seed, "charts", index),
                role=role,
            )
            plan.append(
                PlannedGroup(
                    group_id=group_id_for(dataset_id, index), request=request, factors=factors
                )
            )

        for i in range(n):
            subtype = FACTOR_SUBTYPES[i % 3]
            k = i // 3
            if subtype == "line":
                characteristics = [generator.TRENDS[k % len(generator.TRENDS)]]
            else:
                characteristics = _BAR_PROFILES[k % len(_BAR_PROFILES)]
            profile = ProfileSpec(
                distribution=_DISTRIBUTIONS[k % len(_DISTRIBUTIONS)],
                characteristics=characteristics,
            )
            add(subtype, _DIFFICULTIES[k % 3], profile, QuestionRole.MAIN,
                self.applicable_factors(subtype))
        for i in range(max(1, round(n * 2 / 3))):
            profile = ProfileSpec(distribution=_DISTRIBUTIONS[i % len(_DISTRIBUTIONS)])
            add("pie", _DIFFICULTIES[i % 3], profile, QuestionRole.MAIN, [])
        for i in range(max(1, n // 3)):
            add("bar", Difficulty.EASY, ProfileSpec(), QuestionRole.CONTROL, [])
        for i in range(max(1, n // 3)):
            subtype = ("bar", "line")[i % 2]
            add(subtype, _DIFFICULTIES[i % 3], ProfileSpec(), QuestionRole.UNANSWERABLE, [])
        return plan
