"""Provider adapters (spec §5.4.1): one call in, one raw result out.

Every adapter uses temperature 0 and the same output-token cap. The raw text is
returned exactly as received.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass

import httpx

from vtf.core import config
from vtf.evaluation.encode import to_base64, to_data_url

MAX_OUTPUT_TOKENS = 2048  # room for models that reason before answering
TEMPERATURE = 0
TIMEOUT_S = 180.0
OLLAMA_TIMEOUT_S = 600.0  # the first call loads the model into memory
RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


@dataclass
class RawResult:
    text: str | None
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    error: str | None = None
    status_code: int | None = None
    retry_after: float | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def retryable(self) -> bool:
        return not self.ok and (self.status_code is None or self.status_code in RETRYABLE_STATUS)

    def to_dict(self) -> dict:
        return asdict(self)


def _clean_error(body: str) -> str:
    """Flatten an error body and drop account identifiers."""
    text = re.sub(r'"user_id":\s*"[^"]*"', '"user_id":"<redacted>"', " ".join(body.split()))
    return re.sub(r"org_[A-Za-z0-9]+", "org_<redacted>", text)[:800]


def _retry_after(headers: httpx.Headers) -> float | None:
    value = headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


class ProviderAdapter(ABC):
    provider: str

    def __init__(self, model: str, client: httpx.AsyncClient | None = None) -> None:
        self.model = model
        self.client = client or httpx.AsyncClient(timeout=TIMEOUT_S)

    async def ask(self, prompt: str, image_png: bytes | None) -> RawResult:
        started = time.perf_counter()
        try:
            result = await self._ask(prompt, image_png)
        except httpx.HTTPError as exc:  # timeouts and connection failures
            result = RawResult(text=None, latency_ms=0, error=f"{type(exc).__name__}: {exc}")
        result.latency_ms = int((time.perf_counter() - started) * 1000)
        return result

    @abstractmethod
    async def _ask(self, prompt: str, image_png: bytes | None) -> RawResult: ...

    def _error(self, response: httpx.Response, status: int | None = None) -> RawResult:
        return RawResult(
            text=None,
            latency_ms=0,
            error=_clean_error(response.text),
            status_code=status or response.status_code,
            retry_after=_retry_after(response.headers),
        )


class GeminiAdapter(ProviderAdapter):
    provider = "gemini"
    url = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    async def _ask(self, prompt: str, image_png: bytes | None) -> RawResult:
        parts: list[dict] = []
        if image_png is not None:
            parts.append({"inline_data": {"mime_type": "image/png", "data": to_base64(image_png)}})
        parts.append({"text": prompt})
        response = await self.client.post(
            self.url.format(model=self.model),
            headers={"x-goog-api-key": config.GEMINI_API_KEY},
            json={
                "contents": [{"parts": parts}],
                "generationConfig": {
                    "temperature": TEMPERATURE,
                    "maxOutputTokens": MAX_OUTPUT_TOKENS,
                },
            },
        )
        if response.is_error:
            return self._error(response)
        body = response.json()
        candidates = body.get("candidates") or [{}]
        out = candidates[0].get("content", {}).get("parts", [])
        usage = body.get("usageMetadata", {})
        return RawResult(
            text="".join(p.get("text", "") for p in out if not p.get("thought")),
            latency_ms=0,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
        )


class OpenAIStyleAdapter(ProviderAdapter):
    url: str
    key_name: str
    max_output_tokens = MAX_OUTPUT_TOKENS

    async def _ask(self, prompt: str, image_png: bytes | None) -> RawResult:
        content: list[dict] = [{"type": "text", "text": prompt}]
        if image_png is not None:
            content.append({"type": "image_url", "image_url": {"url": to_data_url(image_png)}})
        response = await self.client.post(
            self.url,
            headers={"Authorization": f"Bearer {getattr(config, self.key_name)}"},
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": content}],
                "temperature": TEMPERATURE,
                "max_tokens": self.max_output_tokens,
            },
        )
        if response.is_error:
            return self._error(response)
        body = response.json()
        if "choices" not in body:  # OpenRouter can send an error with HTTP 200
            code = (body.get("error") or {}).get("code")
            return self._error(response, status=code if isinstance(code, int) else 502)
        usage = body.get("usage") or {}
        return RawResult(
            text=body["choices"][0]["message"].get("content") or "",
            latency_ms=0,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
        )


class GroqAdapter(OpenAIStyleAdapter):
    provider = "groq"
    url = "https://api.groq.com/openai/v1/chat/completions"
    key_name = "GROQ_API_KEY"


class OpenRouterAdapter(OpenAIStyleAdapter):
    provider = "openrouter"
    url = "https://openrouter.ai/api/v1/chat/completions"
    key_name = "OPENROUTER_API_KEY"


class NvidiaAdapter(OpenAIStyleAdapter):
    """NVIDIA's hosted catalog (build.nvidia.com): same request format, free rate-limited key."""

    provider = "nvidia"
    url = "https://integrate.api.nvidia.com/v1/chat/completions"
    key_name = "NVIDIA_API_KEY"
    # Nemotron reasons before it answers: 14 of 260 chart answers used all 2,048 tokens on
    # reasoning and returned an empty reply, and 4 of those needed more than 8,192 (D37).
    # 16,384 is the cap in NVIDIA's own example. Temperature and prompt stay the same.
    max_output_tokens = 16384


class OllamaAdapter(ProviderAdapter):
    provider = "ollama"

    def __init__(self, model: str, client: httpx.AsyncClient | None = None) -> None:
        super().__init__(model, client or httpx.AsyncClient(timeout=OLLAMA_TIMEOUT_S))

    async def _ask(self, prompt: str, image_png: bytes | None) -> RawResult:
        message: dict = {"role": "user", "content": prompt}
        if image_png is not None:
            message["images"] = [to_base64(image_png)]
        response = await self.client.post(
            f"{config.OLLAMA_HOST.rstrip('/')}/api/chat",
            json={
                "model": self.model,
                "messages": [message],
                "stream": False,
                "options": {"temperature": TEMPERATURE, "num_predict": MAX_OUTPUT_TOKENS},
            },
        )
        if response.is_error:
            return self._error(response)
        body = response.json()
        return RawResult(
            text=body.get("message", {}).get("content", ""),
            latency_ms=0,
            input_tokens=body.get("prompt_eval_count"),
            output_tokens=body.get("eval_count"),
        )


ADAPTERS: dict[str, type[ProviderAdapter]] = {
    "gemini": GeminiAdapter,
    "groq": GroqAdapter,
    "openrouter": OpenRouterAdapter,
    "nvidia": NvidiaAdapter,
    "ollama": OllamaAdapter,
}
API_KEYS = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY",
            "nvidia": "NVIDIA_API_KEY"}


def split_model_id(full_id: str) -> tuple[str, str]:
    """`provider/model-id` -> (provider, model-id)."""
    provider, _, model = full_id.partition("/")
    if provider not in ADAPTERS or not model:
        known = ", ".join(ADAPTERS)
        raise ValueError(f"model ids look like <provider>/<model>, provider one of {known}: {full_id!r}")
    return provider, model


def make_adapter(full_id: str, client: httpx.AsyncClient | None = None) -> ProviderAdapter:
    provider, model = split_model_id(full_id)
    return ADAPTERS[provider](model, client)


class ModelUnavailable(RuntimeError):
    """A model cannot be called; the message says exactly how to fix it."""


def ollama_problem(model: str, host: str | None = None, which=shutil.which) -> str | None:
    """None if Ollama can serve `model`, else which of the three cases applies and the fix."""
    host = (host or config.OLLAMA_HOST).rstrip("/")
    try:
        response = httpx.get(f"{host}/api/tags", timeout=5)
        response.raise_for_status()
        names = {m.get("name") for m in response.json().get("models", [])}
    except (httpx.HTTPError, ValueError):
        if os.getenv("VTF_IN_DOCKER"):
            # Inside the container the `ollama` command says nothing about the host.
            return (
                f"Ollama is not reachable from the container at OLLAMA_HOST={host}. On the "
                "host machine: install it from https://ollama.com/download if needed, start "
                f"the Ollama app (or `ollama serve`), and run `ollama pull {model}`. If it "
                "runs elsewhere, set DOCKER_OLLAMA_HOST in .env."
            )
        if which("ollama") is None:
            return (
                "Ollama is not installed (`ollama` command not found). Install it from "
                "https://ollama.com/download, reopen the terminal, then run "
                f"`ollama pull {model}`."
            )
        return (
            f"The Ollama server is not reachable at OLLAMA_HOST={host}. Start the Ollama app "
            "or run `ollama serve`, and check OLLAMA_HOST in .env."
        )
    if model not in names and f"{model}:latest" not in names:
        return (
            f"The Ollama model {model!r} is not downloaded (missing from `ollama list`). "
            f"Run `ollama pull {model}` (the id in MODELS / docs/MODEL_REGISTRY.md)."
        )
    return None


def preflight(full_id: str) -> None:
    """Raise ModelUnavailable with a specific fix if `full_id` cannot be called."""
    provider, model = split_model_id(full_id)
    if provider == "ollama":
        if problem := ollama_problem(model):
            raise ModelUnavailable(problem)
        return
    key = API_KEYS[provider]
    if not (getattr(config, key, "") or os.getenv(key)):
        raise ModelUnavailable(f"{key} is empty: add your free-tier key to .env.")
