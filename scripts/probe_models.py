"""Probe candidate vision models (steps 0.12-0.13).

Sends one tiny image of a red square to each model and prints the model id,
latency, response and any rate-limit headers.

Usage:
    python scripts/probe_models.py                      # all candidates
    python scripts/probe_models.py groq/<id> ollama/<id>  # selected models
"""

from __future__ import annotations

import base64
import io
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from PIL import Image, ImageDraw

QUESTION = "What colour is this square?"
EXPECTED = "red"
MAX_TOKENS = 1024  # generous: reasoning models spend tokens before answering

CANDIDATES = [
    "gemini/gemini-3.8-flash",
    "gemini/gemini-3.7-flash",
    "gemini/gemini-3.6-flash",
    "gemini/gemini-3.5-flash",
    "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-3.1-flash-lite",
    "gemini/gemini-2.5-flash",
    "gemini/gemma-4-31b-it",
    "groq/qwen/qwen3.8-27b",
    "openrouter/nvidia/nemotron-3.5-super-vl:free",
    "openrouter/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "openrouter/google/gemma-4-31b-it:free",
    "openrouter/google/gemma-4-26b-a4b-it:free",
    "openrouter/particle-ai/particle-1:free",
    "ollama/gemma3:4b",
]

OPENAI_STYLE = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}


def make_test_image() -> str:
    """Return a base64 PNG of a red square on a white background."""
    image = Image.new("RGB", (256, 256), "white")
    ImageDraw.Draw(image).rectangle((64, 64, 192, 192), fill=(220, 20, 20))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def call_gemini(model: str, image_b64: str) -> tuple[httpx.Response, str | None]:
    parts = [{"inline_data": {"mime_type": "image/png", "data": image_b64}}, {"text": QUESTION}]
    response = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
        json={
            "contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": MAX_TOKENS},
        },
        timeout=120,
    )
    if response.is_error:
        return response, None
    candidate = response.json()["candidates"][0]
    out = candidate.get("content", {}).get("parts", [])
    return response, "".join(p.get("text", "") for p in out if not p.get("thought"))


def call_openai_style(provider: str, model: str, image_b64: str) -> tuple[httpx.Response, str | None]:
    url, key_name = OPENAI_STYLE[provider]
    content = [
        {"type": "text", "text": QUESTION},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
    ]
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {os.environ[key_name]}"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
        },
        timeout=120,
    )
    # OpenRouter can return HTTP 200 with an error body.
    if response.is_error or "choices" not in response.json():
        return response, None
    return response, response.json()["choices"][0]["message"].get("content") or ""


def call_ollama(model: str, image_b64: str) -> tuple[httpx.Response, str | None]:
    host = os.environ.get("OLLAMA_HOST") or "http://localhost:11434"
    response = httpx.post(
        f"{host}/api/chat",
        json={
            "model": model,
            "messages": [{"role": "user", "content": QUESTION, "images": [image_b64]}],
            "stream": False,
            "options": {"temperature": 0, "num_predict": MAX_TOKENS},
        },
        timeout=600,  # first call loads the model into memory
    )
    if response.is_error:
        return response, None
    return response, response.json()["message"]["content"]


def rate_limit_headers(headers: Any) -> dict[str, str]:
    return {k: v for k, v in headers.items() if "ratelimit" in k.lower() or k.lower() == "retry-after"}


def clean_error(body: str) -> str:
    """Flatten an error body and drop account identifiers before it is logged."""
    return re.sub(r'"user_id":\s*"[^"]*"', '"user_id":"<redacted>"', " ".join(body.split()))[:700]


def probe(full_id: str, image_b64: str) -> bool:
    """Probe one `provider/model-id`. Return True if it saw the red square."""
    provider, model = full_id.split("/", 1)
    print(f"\n=== {full_id}")
    started = time.perf_counter()
    try:
        if provider == "gemini":
            response, text = call_gemini(model, image_b64)
        elif provider == "ollama":
            response, text = call_ollama(model, image_b64)
        else:
            response, text = call_openai_style(provider, model, image_b64)
    except Exception as error:  # a probe must carry on past any one failure
        print(f"latency : {time.perf_counter() - started:.1f}s")
        print(f"ERROR   : {type(error).__name__}: {error}")
        return False
    print(f"latency : {time.perf_counter() - started:.1f}s")
    print(f"http    : {response.status_code}")
    print(f"limits  : {rate_limit_headers(response.headers) or 'none reported'}")
    if text is None:
        print(f"ERROR   : {clean_error(response.text)}")
        return False
    print(f"response: {text.strip()[:300]!r}")
    return EXPECTED in text.lower()


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    models = sys.argv[1:] or CANDIDATES
    print(f"Probe run {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print(f"Question: {QUESTION!r} (expected: {EXPECTED})")
    image_b64 = make_test_image()
    passed = [m for m in models if probe(m, image_b64)]
    print(f"\n=== Vision OK: {len(passed)}/{len(models)}")
    for model in passed:
        print(f"  {model}")


if __name__ == "__main__":
    main()
