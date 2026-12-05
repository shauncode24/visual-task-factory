"""Rule-based failure labels (spec §5.5.1). No LLM is involved.

The text-twin result of a minimal-pair group's clean question applies to every
sibling: the twin carries the same data and the same question.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.schemas import FailureLabel, ResponseStatus

NOT_ANSWERABLE = "NOT_ANSWERABLE"
UNATTRIBUTED = "unattributed"  # wrong, and no rule explains it (spec D25)
_RANKED = {"argmax", "argmin", "rank_k", "control"}


@dataclass
class FailureResult:
    primary: str
    secondary: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)


def runner_up(spec: dict, question_type: str, params: dict) -> list[str]:
    """The categories a near miss would pick: next to the correct rank."""
    kind = params.get("template", question_type)
    if "series" not in params:  # only chart questions rank categories
        return []
    values = spec["series"][params["series"]]
    order = sorted(range(len(values)), key=lambda i: -values[i])
    categories = spec["categories"]
    if kind in ("argmax", "control"):
        return [categories[order[1]]]
    if kind == "argmin":
        return [categories[order[-2]]]
    if kind == "rank_k":
        k = int(params["k"])
        near = [k - 2, k] if k < len(order) else [k - 2]
        return [categories[order[i]] for i in near]
    return []


def classify_pair(image_correct: bool | None, twin_correct: bool | None) -> str | None:
    """Spec §3.2: the label for an image result given the text-twin result."""
    if image_correct is None or twin_correct is None:
        return None
    if not image_correct:
        return FailureLabel.PERCEPTION.value if twin_correct else FailureLabel.REASONING.value
    return None if twin_correct else FailureLabel.ANOMALY.value


def classify(row: dict, twin_correct: bool | None) -> FailureResult | None:
    """Labels for one response, or None if it is correct and needs no label."""
    status = row["status"]
    if status != ResponseStatus.COMPLETED.value:
        return FailureResult(primary=status)
    parsed, expected = row["parsed_answer"], row["expected_answer"]

    if row["condition"] == "text_twin":
        twin_correct = None  # pair labels belong to the image response

    if row["is_correct"]:
        if twin_correct is False:
            return FailureResult(primary=FailureLabel.ANOMALY.value)
        return None

    labels: list[str] = []
    details: dict = {}
    if expected == NOT_ANSWERABLE:
        labels.append(FailureLabel.HALLUCINATION.value)
    elif parsed == NOT_ANSWERABLE:
        labels.append(FailureLabel.FALSE_ABSTAIN.value)
    if pair := classify_pair(False, twin_correct):
        labels.append(pair)
    if row["question_type"] in _RANKED or (row.get("params") or {}).get("template") in _RANKED:
        if parsed in runner_up(row["spec"], row["question_type"], row["params"]):
            labels.append(FailureLabel.ADJACENT_CONFUSION.value)
    if row["answer_format"] in ("numeric", "integer") and isinstance(parsed, int | float) \
            and isinstance(expected, int | float):
        error = float(parsed) - float(expected)
        labels.append(FailureLabel.VALUE_MISREAD.value)
        details.update({
            "error": error,
            "direction": "over" if error > 0 else "under",
            "relative_error": error / abs(expected) if expected else None,
        })
    if not labels:
        return FailureResult(primary=UNATTRIBUTED, details=details)
    return FailureResult(primary=labels[0], secondary=labels[1:], details=details)


def twin_results(frame: pd.DataFrame) -> dict[tuple[str, str], bool | None]:
    """(group id, model) -> text-twin correctness (None if not graded)."""
    twins = frame[(frame["condition"] == "text_twin")]
    out: dict[tuple[str, str], bool | None] = {}
    for _, row in twins.iterrows():
        graded = row["status"] != ResponseStatus.API_ERROR.value
        out[(row["group_id"], row["model"])] = bool(row["is_correct"]) if graded else None
    return out


def label_failures(frame: pd.DataFrame) -> list[tuple[str, FailureResult]]:
    twins = twin_results(frame)
    labelled = []
    for _, row in frame.iterrows():
        result = classify(row.to_dict(), twins.get((row["group_id"], row["model"])))
        if result is not None:
            labelled.append((row["response_id"], result))
    return labelled


def write_failures(session: Session, frame: pd.DataFrame) -> int:
    """Store (or refresh) the derived failure labels of the responses in `frame`."""
    labelled = label_failures(frame)
    for response_id, result in labelled:
        session.merge(db.Failure(
            response_id=response_id,
            primary_label=result.primary,
            secondary_labels=result.secondary,
            details_json=result.details,
        ))
    session.commit()
    return len(labelled)


def decomposition(frame: pd.DataFrame) -> pd.DataFrame:
    """E3: share of image-condition failures per label per model (graded pairs only)."""
    twins = twin_results(frame)
    rows = []
    for _, row in frame[frame["condition"] == "image"].iterrows():
        label = classify_pair(
            row["is_correct"] if row["status"] != ResponseStatus.API_ERROR.value else None,
            twins.get((row["group_id"], row["model"])),
        )
        if label is not None:
            rows.append({"model": row["model"], "label": label})
    if not rows:
        return pd.DataFrame(columns=["model", "label", "count", "share", "n"])
    counts = pd.DataFrame(rows).value_counts(["model", "label"]).rename("count").reset_index()
    totals = counts.groupby("model")["count"].transform("sum")
    return counts.assign(share=counts["count"] / totals, n=totals)
