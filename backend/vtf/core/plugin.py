"""The interface every image family implements (spec §5.1.1)."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from vtf.core.schemas import (
    Answer,
    Difficulty,
    FidelityReport,
    KnobSpec,
    ProfileSpec,
    QuestionTemplate,
    RenderedImage,
    SceneSpec,
)


@runtime_checkable
class FamilyPlugin(Protocol):
    name: str  # "charts" | "spatial"
    subtypes: list[str]
    factors: dict[str, list[str]]  # factor -> levels
    knobs: dict[str, KnobSpec]  # difficulty knobs for the staircase

    def sample_spec(
        self,
        subtype: str,
        difficulty: Difficulty,
        profile: ProfileSpec,
        seed: int,
        knobs: dict[str, float] | None = None,  # knob name -> level
    ) -> SceneSpec: ...

    def render(self, spec: SceneSpec, factors: dict[str, str]) -> RenderedImage: ...

    def fidelity_check(self, spec: SceneSpec, image_path: str | Path) -> FidelityReport: ...

    def question_templates(self, spec: SceneSpec) -> list[QuestionTemplate]: ...  # M2 hook

    def compute_answer(self, spec: SceneSpec, q: QuestionTemplate) -> Answer: ...  # M3 hook

    def serialize_for_text(self, spec: SceneSpec) -> str: ...  # text-twin
