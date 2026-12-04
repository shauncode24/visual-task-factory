"""Pydantic schemas shared across the pipeline and the API."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    TypeAdapter,
    model_validator,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
NonEmptyStr = Annotated[str, Field(min_length=1)]
AnswerValue = StrictStr | StrictInt | StrictFloat


class VTFModel(BaseModel):
    """Base model: unknown fields and non-finite numbers are rejected."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# --- Enums -----------------------------------------------------------------


class Family(StrEnum):
    CHARTS = "charts"
    SPATIAL = "spatial"


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class QuestionRole(StrEnum):
    MAIN = "main"
    CONTROL = "control"
    UNANSWERABLE = "unanswerable"
    STAIRCASE = "staircase"


class AnswerFormat(StrEnum):
    CHOICE = "choice"
    YES_NO = "yes_no"
    INTEGER = "integer"
    NUMERIC = "numeric"
    NOT_ANSWERABLE = "not_answerable"


class Condition(StrEnum):
    IMAGE = "image"
    TEXT_TWIN = "text_twin"


class ResponseStatus(StrEnum):
    COMPLETED = "completed"
    UNPARSEABLE = "unparseable"
    REFUSED = "refused"
    API_ERROR = "api_error"


class AuditStatus(StrEnum):
    """`unreviewed` until audited, then the audit_log decision."""

    UNREVIEWED = "unreviewed"
    KEEP = "keep"
    FIX = "fix"
    REMOVE = "remove"


class FailureLabel(StrEnum):
    PERCEPTION = "perception"
    REASONING = "reasoning"
    ANOMALY = "anomaly"
    ADJACENT_CONFUSION = "adjacent_confusion"
    VALUE_MISREAD = "value_misread"
    HALLUCINATION = "hallucination"
    FALSE_ABSTAIN = "false_abstain"
    UNPARSEABLE = "unparseable"
    REFUSED = "refused"
    API_ERROR = "api_error"


# --- Generation inputs -----------------------------------------------------


class KnobSpec(VTFModel):
    """A difficulty knob for the staircase; levels are ordered easy -> hard."""

    name: NonEmptyStr
    levels: list[StrictInt | StrictFloat] = Field(min_length=2)
    unit: str

    @model_validator(mode="after")
    def _levels_unique(self) -> KnobSpec:
        if len(set(self.levels)) != len(self.levels):
            raise ValueError("knob levels must be unique")
        return self


Distribution = Literal["uniform", "normal", "skewed", "clustered"]

Characteristic = Literal[
    # value variations
    "near_identical_values",
    "one_extreme_value",
    "zero_value",
    "negative_value",
    # trends
    "increasing",
    "decreasing",
    "fluctuating",
    "cyclic",
    # anomalies
    "outlier",
    "duplicate_value",
    "tied_max",
]

Relationship = Literal["percentage_difference", "ratio", "cumulative"]


class ProfileSpec(VTFModel):
    """Data characteristic profile (spec §5.1.3)."""

    distribution: Distribution = "uniform"
    characteristics: list[Characteristic] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)


# --- Scene specs -----------------------------------------------------------


ChartSubtype = Literal["bar", "grouped_bar", "line", "pie"]


class ChartSpec(VTFModel):
    """Structured source data for a business chart."""

    family: Literal["charts"] = "charts"
    subtype: ChartSubtype
    title: str
    x_label: str
    y_label: str
    categories: list[NonEmptyStr] = Field(min_length=2)
    series: dict[NonEmptyStr, list[float]] = Field(min_length=1)
    y_min: float | None = None
    y_max: float | None = None
    factors: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _consistent(self) -> ChartSpec:
        if len(set(self.categories)) != len(self.categories):
            raise ValueError("categories must be unique")
        for name, values in self.series.items():
            if len(values) != len(self.categories):
                raise ValueError(
                    f"series {name!r} has {len(values)} values for "
                    f"{len(self.categories)} categories"
                )
        if self.y_min is not None and self.y_max is not None and self.y_min >= self.y_max:
            raise ValueError("y_min must be below y_max")
        if self.subtype in ("bar", "pie") and len(self.series) != 1:
            raise ValueError(f"{self.subtype} charts take exactly one series")
        if self.subtype == "grouped_bar" and not 2 <= len(self.series) <= 4:
            raise ValueError("grouped_bar charts take 2-4 series")
        if self.subtype == "pie":
            values = next(iter(self.series.values()))
            if any(v < 0 for v in values) or sum(values) <= 0:
                raise ValueError("pie values must be non-negative with a total above 0")
        return self


ShapeKind = Literal["circle", "rectangle", "triangle"]

ColourName = Literal[
    "red",
    "orange",
    "pink",
    "blue",
    "cyan",
    "purple",
    "green",
    "yellow",
    "brown",
    "grey",
]


class SpatialShape(VTFModel):
    """One shape on the canvas, in pixel coordinates.

    Circles are described by `size` (diameter); rectangles and triangles by
    their `vertices`.
    """

    id: NonEmptyStr
    shape: ShapeKind
    colour: ColourName
    cx: float
    cy: float
    size: float | None = Field(default=None, gt=0)
    vertices: list[tuple[float, float]] | None = None

    @model_validator(mode="after")
    def _geometry(self) -> SpatialShape:
        if self.shape == "circle":
            if self.size is None or self.vertices is not None:
                raise ValueError("a circle needs `size` and no `vertices`")
            return self
        expected = 4 if self.shape == "rectangle" else 3
        if self.vertices is None or len(self.vertices) != expected:
            raise ValueError(f"a {self.shape} needs exactly {expected} vertices")
        return self


class SpatialSpec(VTFModel):
    """Structured source data for a spatial scene."""

    family: Literal["spatial"] = "spatial"
    subtype: NonEmptyStr
    canvas_width: int = Field(default=640, gt=0)
    canvas_height: int = Field(default=640, gt=0)
    shapes: list[SpatialShape] = Field(min_length=1)
    factors: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _unique_ids(self) -> SpatialSpec:
        ids = [s.id for s in self.shapes]
        if len(set(ids)) != len(ids):
            raise ValueError("shape ids must be unique")
        return self


SceneSpec = Annotated[ChartSpec | SpatialSpec, Field(discriminator="family")]

_SCENE_SPEC_ADAPTER: TypeAdapter[ChartSpec | SpatialSpec] = TypeAdapter(SceneSpec)


def parse_scene_spec(data: object) -> ChartSpec | SpatialSpec:
    """Parse a dict (or JSON string) into the spec class named by `family`."""
    if isinstance(data, (str, bytes)):
        return _SCENE_SPEC_ADAPTER.validate_json(data)
    return _SCENE_SPEC_ADAPTER.validate_python(data)


# --- Rendering and validation ----------------------------------------------


class FidelityItemError(VTFModel):
    """Re-extraction result for one element; `measured` is None if not found."""

    item: NonEmptyStr
    metric: NonEmptyStr
    expected: float | None = None
    measured: float | None = None
    error: float | None = Field(default=None, ge=0)


class FidelityReport(VTFModel):
    passed: bool
    errors: list[FidelityItemError] = Field(default_factory=list)
    tolerance: dict[str, float] = Field(default_factory=dict)  # metric -> limit
    notes: list[str] = Field(default_factory=list)


class AxisCalibration(VTFModel):
    """Plot-area pixel bounds (origin top-left) and the data limits they span."""

    left: float
    top: float
    right: float
    bottom: float
    x_lower: float
    x_upper: float
    y_lower: float
    y_upper: float


class RenderedImage(VTFModel):
    path: NonEmptyStr
    sha256: Sha256Hex
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    calibration: AxisCalibration | None = None  # render metadata, never sent to a model


# --- Questions and answers -------------------------------------------------


class QuestionTemplate(VTFModel):
    """M2 output before IDs are assigned. Carries no answer."""

    question_type: NonEmptyStr
    question: NonEmptyStr
    answer_format: AnswerFormat
    options: list[str] | None = None
    referents: list[str] = Field(default_factory=list)
    params: dict[str, StrictStr | StrictInt | StrictFloat] = Field(default_factory=dict)
    role: QuestionRole = QuestionRole.MAIN


class QuestionRecord(VTFModel):
    """Question record (spec §5.2.3). Deliberately has no answer field."""

    question_id: NonEmptyStr
    scene_id: NonEmptyStr
    family: Family
    subtype: NonEmptyStr
    question_type: NonEmptyStr
    difficulty: Difficulty
    question: NonEmptyStr
    answer_format: AnswerFormat
    options: list[str] | None = None
    role: QuestionRole

    @model_validator(mode="after")
    def _choice_has_options(self) -> QuestionRecord:
        if self.answer_format is AnswerFormat.CHOICE:
            if self.options is None or len(self.options) < 2:
                raise ValueError("choice questions need at least two options")
            if len(set(self.options)) != len(self.options):
                raise ValueError("options must be unique")
        return self


class Answer(VTFModel):
    """M3 result for one question."""

    value: AnswerValue
    tolerance: float | None = Field(default=None, ge=0)


class GroundTruthRecord(VTFModel):
    """Ground-truth record (spec §5.3.1)."""

    question_id: NonEmptyStr
    expected_answer: AnswerValue
    tolerance: float | None = Field(default=None, ge=0)
    answer_hash: Sha256Hex
    text_twin: NonEmptyStr


# --- Evaluation ------------------------------------------------------------


class TokenUsage(VTFModel):
    input: int | None = Field(default=None, ge=0)
    output: int | None = Field(default=None, ge=0)


class ResponseRecord(VTFModel):
    """Result record (spec §5.4.6)."""

    response_id: NonEmptyStr
    eval_run_id: NonEmptyStr
    question_id: NonEmptyStr
    model: NonEmptyStr
    condition: Condition
    raw_response: str | None = None
    parsed_answer: AnswerValue | None = None
    expected_answer: AnswerValue
    is_correct: bool | None = None
    status: ResponseStatus
    latency_ms: int | None = Field(default=None, ge=0)
    tokens: TokenUsage = Field(default_factory=TokenUsage)

    @model_validator(mode="after")
    def _status_consistent(self) -> ResponseRecord:
        if self.status is ResponseStatus.API_ERROR and self.is_correct is not None:
            raise ValueError("api_error responses are never graded")
        if self.status is ResponseStatus.COMPLETED and (
            self.raw_response is None or self.is_correct is None
        ):
            raise ValueError("completed responses need raw_response and is_correct")
        return self
