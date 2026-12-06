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
from vtf.staircase_run import (
    DEFAULT_KNOBS, KNOBS, _scene, containment_residue, plugin_knob, run_staircases)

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


@pytest.mark.parametrize("knob", ["top2_gap_pct_nolabels", "category_load_nolabels"])
def test_label_free_levels_render_and_pass_the_fidelity_check(
    db_session: Session, tmp_path: Path, plugins: None, knob: str
) -> None:
    """Every level of a value-labels-hidden staircase is a valid scene (spec §3.4)."""
    db_session.add(db.Dataset(
        id="d", name="d", version="t", seed=42, config_json={}, generator_version="t"))
    db_session.commit()
    for level in get_plugin("charts").knobs[plugin_knob(knob)].levels:
        scene = _scene(db_session, "d", knob, level, 1, 42)
        assert scene.accepted, (level, scene.reject_reason)
        assert scene.factor_name == "value_labels" and scene.factor_level == "hidden"
        assert scene.spec_json["factors"]["value_labels"] == "hidden"


def test_label_free_scene_has_the_data_of_its_labelled_twin(
    db_session: Session, tmp_path: Path, plugins: None
) -> None:
    """Same seed and level, so only the value labels differ (a minimal pair)."""
    db_session.add(db.Dataset(
        id="d", name="d", version="t", seed=42, config_json={}, generator_version="t"))
    db_session.commit()
    shown = _scene(db_session, "d", "top2_gap_pct", 5, 1, 42)
    hidden = _scene(db_session, "d", "top2_gap_pct_nolabels", 5, 1, 42)
    assert shown.spec_json["series"] == hidden.spec_json["series"]
    assert shown.image_sha256 != hidden.image_sha256


def test_label_free_knobs_are_opt_in() -> None:
    assert not [k for k in DEFAULT_KNOBS if k.endswith("_nolabels")]
    assert {"top2_gap_pct_nolabels", "category_load_nolabels"} <= set(KNOBS)


def test_harden_builds_a_verified_set_below_the_breakpoint(
    db_session: Session, tmp_path: Path, plugins: None
) -> None:
    """Aim at the model's breakpoint: verified scenes, answers kept out of items.jsonl."""
    import json

    from vtf.harden_run import NothingToHarden, harden

    run(db_session, tmp_path, Observer(db_session, 12), "top2_gap_pct")
    out = tmp_path / "hard"
    result = harden(db_session, model=MODEL, eval_runs=[], stair_runs=["RUN-s"], out=out,
                    per_target=2, report=lambda _: None)
    assert result.items > 0 and result.rejected == 0
    items = [json.loads(l) for l in (result.folder / "items.jsonl").read_text().splitlines()]
    keys = [json.loads(l) for l in (result.folder / "answer_key.jsonl").read_text().splitlines()]
    assert len(items) == len(keys) == result.items
    assert set(items[0]) == {"item_id", "image", "question", "answer_format", "options"}
    for item, key in zip(items, keys):
        assert item["item_id"] == key["item_id"]
        assert key["expected_answer"] is not None and key["fidelity"] == "passed"
        assert key["target"]["kind"] == "breakpoint" and key["target"]["knob"] == "top2_gap_pct"
        assert (result.folder / item["image"]).name == f"{key['image_sha256']}.png"
        assert (result.folder / item["image"]).exists()
    # aimed at and below the breakpoint (about 12), not at the easy end
    assert max(k["target"]["level"] for k in keys) <= 18
    assert min(k["target"]["level"] for k in keys) <= 8
    # a hard set is its own dataset: none of the staircase's own scenes
    staircase_hashes = set(db_session.scalars(select(db.Scene.image_sha256).where(
        db.Scene.dataset_id == "staircase-s42")))
    assert not staircase_hashes & {k["image_sha256"] for k in keys}
    # running again reuses the stored scenes and gives the same set
    again = harden(db_session, model=MODEL, eval_runs=[], stair_runs=["RUN-s"], out=tmp_path / "b",
                   per_target=2, report=lambda _: None)
    assert [json.loads(l)["item_id"] for l in (again.folder / "items.jsonl").read_text()
            .splitlines()] == [i["item_id"] for i in items]
    with pytest.raises(NothingToHarden):
        harden(db_session, model="ollama/unknown", eval_runs=[], stair_runs=["RUN-s"],
               out=tmp_path / "c", report=lambda _: None)
