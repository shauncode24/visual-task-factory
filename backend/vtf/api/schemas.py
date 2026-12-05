"""Response shapes of the API (the TypeScript types are generated from these)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

Row = dict[str, Any]


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    detail: str = ""


class ModelStatus(BaseModel):
    id: str
    label: str
    provider: str
    local: bool
    state: Literal["ready", "rate_limited", "not_installed", "server_down", "not_downloaded",
                   "key_missing", "unavailable"]
    selectable: bool
    message: str
    calls_last_24h: int
    daily_limit: int | None


class Stage(BaseModel):
    id: str
    label: str
    status: Literal["waiting", "running", "done", "failed"]
    detail: str = ""
    done: int | None = None
    total: int | None = None


class RunInfo(BaseModel):
    id: str
    name: str
    kind: Literal["main", "pipeline", "stored"]
    status: str
    requested: str | None = None
    created_at: str | None = None
    finished_at: str | None = None
    models: list[str] = []
    datasets: list[str] = []
    settings: Row | None = None
    answers: int = 0
    failed_calls: int = 0
    actions: list[str] = []


class LiveScene(BaseModel):
    scene_id: str
    image_url: str | None
    family: str
    subtype: str
    factor: str
    accepted: bool
    reject_reason: str | None


class LiveAnswer(BaseModel):
    response_id: str
    question_id: str
    image_url: str | None
    question: str
    condition: str
    model: str
    model_label: str
    answer: Any = None
    expected: Any = None
    status: str
    correct: bool | None


class RunDetail(BaseModel):
    run: RunInfo
    stages: list[Stage]
    problems: list[str]
    notes: list[str]
    planned: Row | None
    newest_images: list[LiveScene]
    newest_answers: list[LiveAnswer]


class CardAnswer(BaseModel):
    model: str
    model_label: str
    answer: Any = None
    status: str
    correct: bool | None


class Card(BaseModel):
    scene_id: str
    question_id: str | None
    image_url: str | None
    family: str
    subtype: str
    subtype_label: str
    difficulty: str
    factor: str
    factor_label: str
    role: str
    question_type: str | None
    question: str | None
    expected: Any = None
    answers: list[CardAnswer]
    rejected: bool
    reject_reason: str | None
    needs_review: bool
    audit_status: str | None


class ExplorePage(BaseModel):
    run: str
    total: int
    page: int
    page_size: int
    items: list[Card]
    facets: dict[str, list[str]]


class Attempt(BaseModel):
    response_id: str
    run_id: str
    attempt: int
    condition: str
    status: str
    answer: Any = None
    correct: bool | None
    prompt: str
    image_sent: bool
    raw_reply: str | None
    error: str | None
    graded_by: str
    why: str | None
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    asked_at: str


class ModelAnswers(BaseModel):
    model: str
    model_label: str
    verdict: Literal["right", "wrong", "no_answer", "not_asked"]
    why: str | None
    labels: list[str]
    attempts: list[Attempt]


class Step(BaseModel):
    title: str
    summary: str
    data: Row


class Sibling(BaseModel):
    scene_id: str
    question_id: str | None
    factor: str
    factor_label: str
    image_url: str | None
    current: bool
    answers: list[CardAnswer]


class Item(BaseModel):
    run: str
    question_id: str
    scene_id: str
    image_url: str | None
    question: str
    options: list[str] | None
    expected: Any = None
    family: str
    subtype_label: str
    question_type: str
    difficulty: str
    role: str
    factor_label: str
    audit_status: str
    models: list[ModelAnswers]
    steps: list[Step]
    siblings: list[Sibling]
    reviews: list[Row]
    promise: str


class Section(BaseModel):
    id: str
    title: str
    answers: list[str]
    notes: list[str]
    rows: list[Row]
    examples: Row


class Summary(BaseModel):
    run: str
    name: str
    models: list[Row]
    sections: list[Section]
