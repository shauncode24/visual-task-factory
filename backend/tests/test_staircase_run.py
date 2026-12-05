"""`vtf staircase` end to end with a fake model (step 8.4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.evaluation.adapters import ProviderAdapter, RawResult
from vtf.evaluation.cache import ResponseCache
from vtf.plugins import load_plugins
from vtf.core.registry import get_plugin
from vtf.staircase_run import containment_residue, run_staircases

MODEL = "ollama/fake"


class Observer(ProviderAdapter):
    """Answers correctly exactly when the shown level is at least `threshold`."""

    provider = "ollama"

    def __init__(self, session: Session, threshold: float, fail: bool = False) -> None:
        self.session, self.threshold, self.fail, self.calls = session, threshold, fail, 0

    async def _ask(self, prompt: str, image_png: bytes | None) -> RawResult:
        self.calls += 1
        if self.fail:
            return RawResult(text=None, latency_ms=0, error="boom", status_code=400)
        question = self.session.scalars(
            select(db.Question).join(db.Scene).order_by(db.Question.id)).all()
        asked = [q for q in question if q.question_text in prompt]
        unanswered = [q for q in asked if not self.session.scalar(
            select(db.Response.id).where(
                db.Response.question_id == q.id, db.Response.status != "api_error"))]
        current = unanswered[0]
        scene = self.session.get(db.Scene, current.scene_id)
        level = next(iter(scene.config_json["knobs"].values()))
        answer = current.expected_answer_json if level >= self.threshold else "wrong"
        return RawResult(text=f'{{"answer": "{answer}"}}', latency_ms=1)


@pytest.fixture
def plugins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    load_plugins()
    for family in ("charts", "spatial"):
        monkeypatch.setattr(get_plugin(family), "image_dir", tmp_path / "images")


def run(session: Session, tmp_path: Path, observer: Observer, knob: str, trials: int = 30):
    return run_staircases(
        session, run_id="RUN-s", models=[MODEL], knobs=[knob], max_trials=trials,
        adapter_factory=lambda _: observer, cache=ResponseCache(tmp_path / "cache"),
        report=lambda _: None)


@pytest.mark.parametrize("knob, threshold, low, high", [
    ("top2_gap_pct", 12, 8, 18),
    ("containment_margin_px", 14, 10, 20),
])
def test_staircase_converges_and_stores_trials(
    db_session: Session, tmp_path: Path, plugins: None, knob, threshold, low, high
) -> None:
    observer = Observer(db_session, threshold)
    result = run(db_session, tmp_path, observer, knob)[(MODEL, knob)]
    assert low <= result.threshold <= high
    trials = db_session.scalars(select(db.StaircaseTrial)).all()
    assert len(trials) == len(result.trials) == observer.calls
    # resuming replays the stored trials without a single new call
    again = Observer(db_session, threshold)
    assert run(db_session, tmp_path, again, knob)[(MODEL, knob)].threshold == result.threshold
    assert again.calls == 0


def test_api_failures_stop_the_staircase_instead_of_counting_as_wrong(
    db_session: Session, tmp_path: Path, plugins: None
) -> None:
    assert run(db_session, tmp_path, Observer(db_session, 1, fail=True), "category_load") == {}
    assert db_session.scalars(select(db.StaircaseTrial)).all() == []


def test_resume_after_api_failures_makes_new_calls(
    db_session: Session, tmp_path: Path, plugins: None
) -> None:
    run(db_session, tmp_path, Observer(db_session, 8, fail=True), "category_load", trials=3)
    healthy = Observer(db_session, 8)
    result = run(db_session, tmp_path, healthy, "category_load", trials=3)
    assert len(result[(MODEL, "category_load")].trials) == healthy.calls == 3


def test_containment_cases_are_balanced() -> None:
    residues = [containment_residue(42, t) for t in range(1, 29)]
    assert residues.count(0) == residues.count(3) == 14
