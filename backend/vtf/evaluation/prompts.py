"""Prompt template p1 (spec §5.4.3), identical for every model."""

from __future__ import annotations

import json

PROMPT_VERSION = "p1"

_HEADER = (
    "You are answering a question about an image. Use only what is visible in the image."
)
_RULES = (
    "Rules:\n"
    "- If the image does not contain the information needed, answer exactly NOT_ANSWERABLE.\n"
    '- Respond with JSON only, no other text: {"answer": <value>}\n'
    "- For choices, answer with the exact option text. "
    'For yes/no, answer "yes" or "no". For numbers, answer with a number only.'
)


def options_line(options: list[str] | None) -> str | None:
    if not options:
        return None
    return "Options: " + json.dumps(options, ensure_ascii=False)


def build_prompt(question: str, options: list[str] | None, text_twin: str | None = None) -> str:
    """The p1 prompt. With `text_twin`, the data replaces the image (no image is sent)."""
    lines = [_HEADER]
    if text_twin is not None:
        lines += ["Here is the underlying data:", text_twin]
    lines.append(f"Question: {question}")
    if line := options_line(options):
        lines.append(line)
    lines.append(_RULES)
    return "\n".join(lines)
