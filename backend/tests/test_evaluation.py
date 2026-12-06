"""Tests for the M4 evaluation engine (steps 4.1-4.16). No network access."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import config, db
from vtf.core.pipeline import generate_group
from vtf.core.schemas import AnswerFormat, Condition, ResponseStatus
from vtf.evaluation import adapters as ad
from vtf.evaluation.cache import ResponseCache
from vtf.evaluation.encode import from_data_url, to_data_url
from vtf.evaluation.grading import extract_answer, grade, is_correct, parse_number
from vtf.evaluation.limits import RateLimiter, call_with_retry
from vtf.evaluation.prompts import PROMPT_VERSION, build_prompt
from vtf.evaluation.runner import run_evaluation, select_items
from vtf.groundtruth.engine import fill_ground_truth
from vtf.plugins.charts.plugin import ChartsPlugin
from vtf.questions.engine import build_dataset_questions

# --- Prompts and encoding ----------------------------------------------------

P1 = """You are answering a question about an image. Use only what is visible in the image.
Question: Which product has the highest sales?
Options: ["A", "B"]
Rules:
- If the image does not contain the information needed, answer exactly NOT_ANSWERABLE.
- Respond with JSON only, no other text: {"answer": <value>}
- For choices, answer with the exact option text. For yes/no, answer "yes" or "no". For numbers, answer with a number only."""


def test_prompt_p1_matches_the_spec() -> None:
    assert PROMPT_VERSION == "p1"
    assert build_prompt("Which product has the highest sales?", ["A", "B"]) == P1
    assert "Options" not in build_prompt("How many?", None)


def test_text_twin_prompt_carries_the_data_instead_of_an_image() -> None:
    prompt = build_prompt("Q?", ["A", "B"], text_twin="Chart: t\nA: 1")
    assert "Here is the underlying data:\nChart: t\nA: 1\nQuestion: Q?" in prompt
    assert prompt.replace("Here is the underlying data:\nChart: t\nA: 1\n", "") == build_prompt(
        "Q?", ["A", "B"]
    )


def test_data_url_round_trip() -> None:
    data = bytes(range(256))
    assert from_data_url(to_data_url(data)) == data


# --- Adapters ----------------------------------------------------------------


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _run(coro):
    return asyncio.run(coro)


def test_gemini_adapter_sends_temperature_zero_and_reads_text() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [
                {"text": "thinking", "thought": True}, {"text": '{"answer": "A"}'}]}}],
            "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 5},
        })

    result = _run(ad.GeminiAdapter("m", _client(handler)).ask("hi", b"png"))
    assert result.ok and result.text == '{"answer": "A"}'
    assert (result.input_tokens, result.output_tokens) == (100, 5)
    assert seen["generationConfig"]["temperature"] == 0
    assert seen["contents"][0]["parts"][0]["inline_data"]["mime_type"] == "image/png"


@pytest.mark.parametrize("cls", [ad.GroqAdapter, ad.OpenRouterAdapter, ad.NvidiaAdapter])
def test_openai_style_adapters(cls) -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"answer": 3}'}}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 2},
        })

    result = _run(cls("vendor/model", _client(handler)).ask("hi", None))
    assert result.text == '{"answer": 3}' and result.input_tokens == 9
    assert seen["temperature"] == 0 and seen["model"] == "vendor/model"
    assert [c["type"] for c in seen["messages"][0]["content"]] == ["text"]  # no image sent


def test_openrouter_error_in_a_200_body_is_an_api_error() -> None:
    def handler(request):
        return httpx.Response(200, json={"error": {"code": 429, "message": "rate limited"}})

    result = _run(ad.OpenRouterAdapter("m", _client(handler)).ask("hi", None))
    assert not result.ok and result.status_code == 429 and result.retryable


def test_ollama_adapter() -> None:
    def handler(request):
        body = json.loads(request.content)
        assert body["options"]["temperature"] == 0 and body["messages"][0]["images"]
        return httpx.Response(200, json={"message": {"content": "yes"}, "eval_count": 1})

    assert _run(ad.OllamaAdapter("gemma3:4b", _client(handler)).ask("q", b"x")).text == "yes"


def test_network_failure_becomes_a_retryable_error() -> None:
    def handler(request):
        raise httpx.ConnectTimeout("slow")

    result = _run(ad.GroqAdapter("m", _client(handler)).ask("q", None))
    assert not result.ok and result.retryable and "ConnectTimeout" in result.error


def test_ollama_problems_each_get_their_own_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(ad.httpx, "get", down)
    missing = ad.ollama_problem("gemma3:4b", which=lambda name: None)
    assert "not installed" in missing and "ollama.com/download" in missing
    stopped = ad.ollama_problem("gemma3:4b", which=lambda name: "/bin/ollama")
    assert "not reachable" in stopped and "ollama serve" in stopped

    tags = httpx.Response(200, json={"models": [{"name": "llava:7b"}]},
                          request=httpx.Request("GET", "http://x"))
    monkeypatch.setattr(ad.httpx, "get", lambda *a, **k: tags)
    absent = ad.ollama_problem("gemma3:4b", which=lambda name: "/bin/ollama")
    assert "not downloaded" in absent and "ollama pull gemma3:4b" in absent
    assert ad.ollama_problem("llava:7b") is None


def test_preflight_reports_a_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ad.ModelUnavailable, match="GROQ_API_KEY"):
        ad.preflight("groq/some-model")
    with pytest.raises(ValueError):
        ad.split_model_id("nowhere/model")


# --- Retries and rate limits -------------------------------------------------


def _sequence(*results: ad.RawResult):
    queue = list(results)
    calls = []

    async def call() -> ad.RawResult:
        calls.append(1)
        return queue.pop(0)

    return call, calls


def test_retry_on_429_then_success() -> None:
    sleeps = []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    limited = ad.RawResult(None, 0, error="429", status_code=429, retry_after=7)
    call, calls = _sequence(limited, ad.RawResult("ok", 0))
    result, tries = _run(call_with_retry(call, sleep=sleep))
    assert result.text == "ok" and tries == 2 and sleeps == [7]


def test_retries_stop_after_four_attempts_and_skip_client_errors() -> None:
    async def sleep(seconds: float) -> None:
        pass

    server = ad.RawResult(None, 0, error="503", status_code=503)
    call, calls = _sequence(*[server] * 6)
    result, tries = _run(call_with_retry(call, sleep=sleep))
    assert not result.ok and tries == 4 and len(calls) == 4

    bad_request = ad.RawResult(None, 0, error="400", status_code=400)
    call, calls = _sequence(bad_request)
    assert _run(call_with_retry(call, sleep=sleep))[1] == 1


def test_rate_limiter_never_exceeds_its_budget() -> None:
    now = [0.0]
    starts = []

    async def sleep(seconds: float) -> None:
        now[0] += seconds

    async def main() -> None:
        limiter = RateLimiter(3, 2, clock=lambda: now[0], sleep=sleep)

        async def request() -> None:
            async with limiter:
                starts.append(now[0])
                await sleep(1)

        await asyncio.gather(*(request() for _ in range(10)))

    _run(main())
    assert len(starts) == 10
    for start in starts:
        assert sum(1 for s in starts if start <= s < start + 60) <= 3


# --- Grading -----------------------------------------------------------------

OPTIONS = ["Laptop", "Phone", "Phone case"]


@pytest.mark.parametrize(
    ("raw", "fmt", "options", "expected"),
    [
        ('{"answer": "Phone"}', AnswerFormat.CHOICE, OPTIONS, "Phone"),
        ('```json\n{"answer": " phone case "}\n```', AnswerFormat.CHOICE, OPTIONS, "Phone case"),
        ("<think>maybe Laptop</think>The answer is Phone case.", AnswerFormat.CHOICE, OPTIONS,
         "Phone case"),
        ("I think it is Laptop, not Phone", AnswerFormat.CHOICE, OPTIONS, "Laptop"),
        ('{"answer": "Yes."}', AnswerFormat.YES_NO, None, "yes"),
        ("No, it is not.", AnswerFormat.YES_NO, None, "no"),
        ('{"answer": "1,234.5"}', AnswerFormat.NUMERIC, None, 1234.5),
        ('{"answer": 12.5}', AnswerFormat.NUMERIC, None, 12.5),
        ('{"answer": "-12.5%"}', AnswerFormat.NUMERIC, None, -12.5),
        ("About 180 units.", AnswerFormat.NUMERIC, None, 180),
        ('{"answer": "−5"}', AnswerFormat.INTEGER, None, -5),
        ('{"answer": "NOT_ANSWERABLE"}', AnswerFormat.NUMERIC, None, "NOT_ANSWERABLE"),
        ("not answerable from the image", AnswerFormat.NOT_ANSWERABLE, None, "NOT_ANSWERABLE"),
        ('{"answer": 42}', AnswerFormat.NOT_ANSWERABLE, None, 42),
        ('{"answer": "Tablet"}', AnswerFormat.CHOICE, OPTIONS, "Tablet"),
    ],
)
def test_extract_answer(raw, fmt, options, expected) -> None:
    assert extract_answer(raw, fmt, options)[0] == expected


def test_normalisation() -> None:
    assert parse_number("1 234") == 1234
    assert parse_number("$2,500") == 2500
    assert parse_number(True) is None


@pytest.mark.parametrize(
    ("parsed", "expected", "fmt", "tol", "correct"),
    [
        ("phone", "Phone", AnswerFormat.CHOICE, None, True),
        ("Tablet", "Phone", AnswerFormat.CHOICE, None, False),
        ("yes", "yes", AnswerFormat.YES_NO, None, True),
        (3, 3, AnswerFormat.INTEGER, None, True),
        (3.5, 3, AnswerFormat.INTEGER, None, False),
        (105, 100, AnswerFormat.NUMERIC, 5.0, True),
        (105.1, 100, AnswerFormat.NUMERIC, 5.0, False),
        (100, 100, AnswerFormat.NUMERIC, 0.0, True),
        ("NOT_ANSWERABLE", "NOT_ANSWERABLE", AnswerFormat.NOT_ANSWERABLE, None, True),
        (42, "NOT_ANSWERABLE", AnswerFormat.NOT_ANSWERABLE, None, False),
        ("NOT_ANSWERABLE", 100, AnswerFormat.NUMERIC, 5.0, False),
    ],
)
def test_compare_by_format(parsed, expected, fmt, tol, correct) -> None:
    assert is_correct(parsed, expected, fmt, tol) is correct


def test_every_status_is_reachable() -> None:
    kwargs = dict(answer_format=AnswerFormat.CHOICE, options=OPTIONS, expected="Phone",
                  tolerance=None)
    assert grade('{"answer": "Phone"}', api_error=False, **kwargs).status is ResponseStatus.COMPLETED
    assert grade("The chart is blue.", api_error=False, **kwargs).status is ResponseStatus.UNPARSEABLE
    refused = grade("I'm sorry, I can't help with that.", api_error=False, **kwargs)
    assert refused.status is ResponseStatus.REFUSED and refused.is_correct is False
    failed = grade(None, api_error=True, **kwargs)
    assert failed.status is ResponseStatus.API_ERROR and failed.is_correct is None


# --- Runner ------------------------------------------------------------------


class FakeAdapter(ad.ProviderAdapter):
    provider = "fake"

    def __init__(self, model: str, calls: list, fail: bool = False) -> None:
        self.model, self.calls, self.fail = model, calls, fail

    async def _ask(self, prompt: str, image_png: bytes | None) -> ad.RawResult:
        self.calls.append((self.model, image_png is not None))
        if self.fail:
            return ad.RawResult(None, 0, error="server error", status_code=400)
        return ad.RawResult('{"answer": "NOT_ANSWERABLE"}', 0, 1, 1)


@pytest.fixture
def graded(db_session: Session, charts: ChartsPlugin) -> Session:
    for group in charts.dataset_plan("D-test", 3, 5):
        generate_group(db_session, charts, "D-test", group)
    build_dataset_questions(db_session, charts, "D-test", seed=5)
    fill_ground_truth(db_session, charts, "D-test")
    return db_session


def _evaluate(session, items, models, calls, tmp_path, fail=(), run_id="RUN-t"):
    return _run(run_evaluation(
        session,
        run_id=run_id,
        dataset_ids=["D-test"],
        models=models,
        items=items,
        conditions=[Condition.IMAGE, Condition.TEXT_TWIN],
        cache=ResponseCache(tmp_path / "cache"),
        adapter_factory=lambda m: FakeAdapter(m, calls, fail=m in fail),
        limiter_factory=lambda p: RateLimiter(1000, 4),
    ))


def test_runner_stores_resumes_and_caches(graded: Session, tmp_path: Path, temp_logs: Path) -> None:
    items = select_items(graded, ["D-test"], [Condition.IMAGE, Condition.TEXT_TWIN])
    twins = [i for i in items if i.condition is Condition.TEXT_TWIN]
    assert twins and all(i.scene.factor_name is None for i in twins)
    models = ["groq/a", "gemini/b"]
    calls: list = []
    half = items[: len(items) // 2]
    _evaluate(graded, half, models, calls, tmp_path)
    assert len(calls) == len(half) * 2

    # Restart with everything: only the missing half is called.
    summary = _evaluate(graded, items, models, calls, tmp_path)
    assert summary.skipped_existing == len(half) * 2
    assert len(calls) == len(items) * 2
    rows = graded.scalars(select(db.Response)).all()
    assert len(rows) == len(items) * 2
    assert all(r.raw_response == '{"answer": "NOT_ANSWERABLE"}' for r in rows)
    text_calls = [c for c in calls if not c[1]]
    assert len(text_calls) == len(twins) * 2

    # A new run of the same calls is served from the cache.
    _evaluate(graded, items, models, calls, tmp_path, run_id="RUN-2")
    assert len(calls) == len(items) * 2

    run = graded.get(db.EvalRun, "RUN-t")
    assert run.prompt_version == "p1" and run.status == "completed"
    assert run.config_json["temperature"] == 0 and run.config_json["models"] == models
    assert run.git_commit and run.finished_at
    events = [json.loads(line)["event"] for line in (temp_logs / "evaluate.jsonl").open()]
    assert events.count("start") == 3 and "response" in events


def test_api_errors_are_never_graded(graded: Session, tmp_path: Path) -> None:
    items = select_items(graded, ["D-test"], [Condition.IMAGE])[:3]
    calls: list = []
    _evaluate(graded, items, ["groq/a"], calls, tmp_path, fail={"groq/a"})
    rows = graded.scalars(select(db.Response)).all()
    assert {r.status for r in rows} == {"api_error"}
    assert all(r.is_correct is None and r.error_message for r in rows)
    assert not list((tmp_path / "cache").rglob("*.json"))  # failures are not cached


def test_ollama_in_docker_names_the_host_not_the_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VTF_IN_DOCKER", "1")
    message = ad.ollama_problem("gemma3:4b", host="http://127.0.0.1:9", which=lambda name: None)
    assert "from the container" in message and "ollama pull gemma3:4b" in message
    assert "command not found" not in message


def test_nvidia_uses_the_hosted_catalog_and_needs_its_own_key(monkeypatch: pytest.MonkeyPatch) -> None:
    assert ad.NvidiaAdapter.url == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert ad.split_model_id("nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b") == (
        "nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b")
    monkeypatch.setattr(config, "NVIDIA_API_KEY", "")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    with pytest.raises(ad.ModelUnavailable, match="NVIDIA_API_KEY"):
        ad.preflight("nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b")


def test_only_the_reasoning_model_gets_a_larger_output_cap() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})

    _run(ad.NvidiaAdapter("m", _client(handler)).ask("q", None))
    assert seen["max_tokens"] == 16384 and seen["temperature"] == 0
    _run(ad.GroqAdapter("m", _client(handler)).ask("q", None))
    assert seen["max_tokens"] == ad.MAX_OUTPUT_TOKENS == 2048
