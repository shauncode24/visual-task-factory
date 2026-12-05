"""Plain-language explanations of model and API failures (never graded as wrong)."""

from __future__ import annotations

import re

_ACCOUNT_ID = re.compile(r"\borg_[A-Za-z0-9]+")
_RATE = re.compile(r"\b429\b|rate.?limit|quota|resource.?exhausted|tokens per day", re.I)
_KEY = re.compile(r"\b40[13]\b|api.?key|unauthori[sz]ed|permission.?denied|invalid_api_key", re.I)
_OFFLINE = re.compile(r"connecterror|connection refused|getaddrinfo|network", re.I)
_SLOW = re.compile(r"timeout|timed out", re.I)


def redact(text: str | None) -> str | None:
    """Drop provider account ids before an error is shown."""
    return _ACCOUNT_ID.sub("org_<redacted>", text) if text else text


def explain(model: str, error: str | None, status_code: int | None = None) -> str:
    """One sentence: what happened and what to do."""
    text = error or ""
    local = model.startswith("ollama/")
    if status_code == 429 or _RATE.search(text):
        return (f"{model}: the free limit is used up for now. Wait for it to reset, then press "
                "“Retry failed calls”.")
    if local and _OFFLINE.search(text):
        return (f"{model}: the Ollama server is not reachable. Start the Ollama app or run "
                "`ollama serve`, check OLLAMA_HOST in .env, then retry.")
    if _KEY.search(text):
        return f"{model}: the API key was rejected. Check the key for this provider in .env."
    if _OFFLINE.search(text):
        return f"{model}: could not connect. Check the internet connection, then retry."
    if _SLOW.search(text):
        return f"{model}: the model took too long to answer. Retry later."
    return f"{model}: the model's server returned an error. See the item or the log, then retry."
