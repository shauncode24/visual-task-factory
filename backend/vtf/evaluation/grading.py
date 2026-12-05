"""Deterministic grading (spec §5.4.4) and status assignment (spec §5.4.5). No LLM judge.

1. Parse the JSON answer; if there is none, a strict fallback takes the first
   option string, yes/no, or number in the text.
2. Normalise: case, whitespace, thousands separators, `%`.
3. Compare by answer format.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from vtf.core.schemas import AnswerFormat, AnswerValue, ResponseStatus

NOT_ANSWERABLE = "NOT_ANSWERABLE"
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCE = re.compile(r"```(?:json)?", re.I)
_JSON_OBJECT = re.compile(r"\{[^{}]*\"answer\"[^{}]*\}", re.S)
_NUMBER = re.compile(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[-+]?\d*\.?\d+")
_YES_NO = re.compile(r"\b(yes|no)\b", re.I)
_NOT_ANSWERABLE = re.compile(r"\bNOT[_ ]ANSWERABLE\b", re.I)
_REFUSAL = re.compile(
    r"\b(i\s+can(?:'|no)t|i\s+cannot|i\s+am\s+unable|i'm\s+unable|i\s+won't|"
    r"unable\s+to\s+(?:help|assist|answer|comply)|i\s+must\s+decline|as\s+an\s+ai)\b",
    re.I,
)
_NUMERIC_FORMATS = {AnswerFormat.INTEGER, AnswerFormat.NUMERIC}


@dataclass(frozen=True)
class Grade:
    status: ResponseStatus
    parsed_answer: AnswerValue | None
    is_correct: bool | None
    method: str  # "json", "fallback" or "none"


def normalise_text(value: str) -> str:
    return " ".join(str(value).split()).casefold()


def parse_number(value: object) -> float | None:
    """A number from an int/float or the first number in a string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).replace("−", "-").replace("%", " ")
    text = re.sub(r"(?<=\d)[   ](?=\d{3}\b)", "", text)
    match = _NUMBER.search(text)
    return float(match.group().replace(",", "")) if match else None


def _clean(raw: str) -> str:
    text = _THINK.sub(" ", raw)
    if "</think>" in text.lower():  # an unopened block: drop everything before it
        text = text[text.lower().rindex("</think>") + len("</think>") :]
    return _FENCE.sub(" ", text)


def _json_answer(text: str) -> tuple[bool, object]:
    candidates = [text.strip()] + [m.group() for m in _JSON_OBJECT.finditer(text)][::-1]
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict) and "answer" in data:
            return True, data["answer"]
    return False, None


def _match_option(value: str, options: list[str]) -> str | None:
    wanted = normalise_text(value).strip(" .\"'")
    return next((o for o in options if normalise_text(o) == wanted), None)


def _first_option(text: str, options: list[str]) -> str | None:
    lowered = text.casefold()
    found = []
    for option in options:
        pattern = r"(?<!\w)" + re.escape(option.casefold()) + r"(?!\w)"
        if match := re.search(pattern, lowered):
            found.append((match.start(), -len(option), option))
    return min(found)[2] if found else None


def _normalise_value(value: object, answer_format: AnswerFormat, options: list[str] | None) -> AnswerValue | None:
    """Normalise a JSON answer; None if it holds no answer of the expected kind."""
    if isinstance(value, str) and _NOT_ANSWERABLE.fullmatch(value.strip(" .\"'")):
        return NOT_ANSWERABLE
    if answer_format in _NUMERIC_FORMATS or answer_format is AnswerFormat.NOT_ANSWERABLE and not options:
        number = parse_number(value)
        if number is None:
            # "yes"/"no" to an unanswerable question is an answer (a hallucinated one)
            word = normalise_text(str(value)).strip(" .!\"'")
            return word if answer_format is AnswerFormat.NOT_ANSWERABLE and word in ("yes", "no") else None
        return int(number) if number.is_integer() else number
    if value is None or isinstance(value, list | dict):
        return None
    text = str(value)
    if answer_format is AnswerFormat.YES_NO:
        word = normalise_text(text).strip(" .!\"'")
        return word if word in ("yes", "no") else text
    if options:
        return _match_option(text, options) or text
    return text


def _fallback(text: str, answer_format: AnswerFormat, options: list[str] | None) -> AnswerValue | None:
    if _NOT_ANSWERABLE.search(text):
        return NOT_ANSWERABLE
    if answer_format is AnswerFormat.CHOICE and options:
        return _first_option(text, options)
    if answer_format is AnswerFormat.YES_NO:
        match = _YES_NO.search(text)
        return match.group(1).lower() if match else None
    number = parse_number(text)
    if number is None:
        if answer_format is AnswerFormat.NOT_ANSWERABLE and (match := _YES_NO.search(text)):
            return match.group(1).lower()
        return None
    return int(number) if number.is_integer() else number


def extract_answer(
    raw: str, answer_format: AnswerFormat, options: list[str] | None
) -> tuple[AnswerValue | None, str]:
    text = _clean(raw)
    found, value = _json_answer(text)
    if found:
        normalised = _normalise_value(value, answer_format, options)
        if normalised is not None:
            return normalised, "json"
    fallback = _fallback(text, answer_format, options)
    return (fallback, "fallback") if fallback is not None else (None, "none")


def is_correct(
    parsed: AnswerValue,
    expected: AnswerValue,
    answer_format: AnswerFormat,
    tolerance: float | None,
) -> bool:
    if expected == NOT_ANSWERABLE or parsed == NOT_ANSWERABLE:
        return parsed == expected
    if answer_format in (AnswerFormat.CHOICE, AnswerFormat.YES_NO):
        return normalise_text(str(parsed)) == normalise_text(str(expected))
    number = parse_number(parsed)
    if number is None or isinstance(parsed, str) and not _NUMBER.search(parsed):
        return False
    if answer_format is AnswerFormat.INTEGER:
        return number == float(expected)
    return abs(number - float(expected)) <= (tolerance or 0.0) + 1e-9


def grade(
    raw: str | None,
    *,
    api_error: bool,
    answer_format: AnswerFormat,
    options: list[str] | None,
    expected: AnswerValue,
    tolerance: float | None,
) -> Grade:
    """Grade one response. API failures are never graded (spec §5.4.5)."""
    if api_error or raw is None:
        return Grade(ResponseStatus.API_ERROR, None, None, "none")
    parsed, method = extract_answer(raw, answer_format, options)
    if parsed is None:
        status = ResponseStatus.REFUSED if _REFUSAL.search(raw) else ResponseStatus.UNPARSEABLE
        return Grade(status, None, False, "none")
    return Grade(
        ResponseStatus.COMPLETED,
        parsed,
        is_correct(parsed, expected, answer_format, tolerance),
        method,
    )
