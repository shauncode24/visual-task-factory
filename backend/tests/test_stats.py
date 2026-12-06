"""Tests for the analysis package (steps 5.1-5.17)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.analysis import failures as fl
from vtf.analysis.data import load_responses
from vtf.analysis.effects import factor_effects
from vtf.analysis.staircase import fit_psychometric, run_staircase
from vtf.analysis.stats import (
    chance_baseline,
    chance_corrected,
    grouped_accuracy,
    holm,
    indistinguishable_from_chance,
    mcnemar_exact,
    paired_bootstrap_ci,
    wilson_ci,
)
from vtf.core import db
from vtf.core.pipeline import generate_group
from vtf.groundtruth.engine import fill_ground_truth
from vtf.plugins.charts.plugin import ChartsPlugin
from vtf.questions.engine import build_dataset_questions

# --- 5.1-5.5 -----------------------------------------------------------------


def test_wilson_ci_reference() -> None:
    low, high = wilson_ci(8, 10)
    assert low == pytest.approx(0.4902, abs=1e-3) and high == pytest.approx(0.9433, abs=1e-3)
    assert wilson_ci(0, 0) == (0.0, 1.0)
    assert wilson_ci(0, 20)[0] == 0.0 and wilson_ci(20, 20)[1] == 1.0
    assert wilson_ci(50, 100) == pytest.approx((0.4038, 0.5962), abs=1e-3)


def test_mcnemar_exact_reference() -> None:
    assert mcnemar_exact(1, 9) == pytest.approx(22 / 1024)  # 2 * P(X <= 1), X ~ Bin(10, .5)
    assert mcnemar_exact(5, 5) == 1.0
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(0, 6) == pytest.approx(2 / 64)


def test_holm_reference() -> None:
    assert holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])
    assert holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])
    assert holm([]) == []


def test_chance_baseline_and_correction() -> None:
    assert chance_baseline("choice", 4) == 0.25
    assert chance_baseline("yes_no") == 0.5
    assert chance_baseline("numeric") == chance_baseline("integer") == 0.0
    assert chance_baseline("not_answerable") == 0.0
    with pytest.raises(ValueError):
        chance_baseline("choice")
    assert chance_corrected(0.75, 0.5) == 0.5
    assert chance_corrected(0.5, 0.5) == 0.0
    assert chance_corrected(0.8, 0.0) == 0.8


# --- 5.6 ---------------------------------------------------------------------


def test_grouped_accuracy_matches_a_hand_calculation() -> None:
    frame = pd.DataFrame([
        # model A: 3 correct, 1 wrong, 1 unparseable, 1 api_error
        ("A", "completed", True, 0.25), ("A", "completed", True, 0.25),
        ("A", "completed", True, 0.25), ("A", "completed", False, 0.25),
        ("A", "unparseable", False, 0.25), ("A", "api_error", None, 0.25),
        # model B: 1 of 2
        ("B", "completed", True, 0.5), ("B", "refused", False, 0.5),
    ], columns=["model", "status", "is_correct", "chance"])
    table = grouped_accuracy(frame, ["model"]).set_index("model")
    a = table.loc["A"]
    assert (a["k"], a["n"], a["api_errors"], a["unparseable"]) == (3, 5, 1, 1)
    assert a["accuracy"] == 0.6 and a["n_parsed"] == 4 and a["accuracy_parsed"] == 0.75
    assert (a["ci_low"], a["ci_high"]) == wilson_ci(3, 5)
    assert a["chance_corrected"] == pytest.approx((0.6 - 0.25) / 0.75)
    b = table.loc["B"]
    assert (b["k"], b["n"], b["refused"], b["accuracy_parsed"]) == (1, 2, 1, 1.0)
    assert len(grouped_accuracy(frame, [])) == 1


# --- 5.7-5.10 ----------------------------------------------------------------

SPEC = {
    "categories": ["A", "B", "C", "D"],
    "series": {"s": [120.0, 250.0, 180.0, 310.0]},
}


def row(**overrides) -> dict:
    data = {
        "status": "completed",
        "condition": "image",
        "is_correct": False,
        "parsed_answer": "C",
        "expected_answer": "D",
        "question_type": "argmax",
        "answer_format": "choice",
        "params": {"series": "s"},
        "spec": SPEC,
    }
    return data | overrides


@pytest.mark.parametrize(
    ("image", "twin", "label"),
    [(True, True, None), (False, True, "perception"), (False, False, "reasoning"),
     (True, False, "anomaly"), (False, None, None)],
)
def test_perception_reasoning_truth_table(image, twin, label) -> None:
    assert fl.classify_pair(image, twin) == label


def test_image_failures_get_the_pair_label_first() -> None:
    assert fl.classify(row(), twin_correct=True).primary == "perception"
    assert fl.classify(row(), twin_correct=False).primary == "reasoning"
    anomaly = fl.classify(row(is_correct=True, parsed_answer="D"), twin_correct=False)
    assert anomaly.primary == "anomaly"
    assert fl.classify(row(is_correct=True, parsed_answer="D"), twin_correct=True) is None
    twin_row = row(condition="text_twin", parsed_answer="B")
    assert fl.classify(twin_row, twin_correct=None).primary == "adjacent_confusion"


def test_adjacent_confusion() -> None:
    assert fl.classify(row(parsed_answer="B"), None).primary == "adjacent_confusion"
    assert fl.classify(row(parsed_answer="A"), None).primary == "unattributed"
    argmin = row(question_type="argmin", expected_answer="A", parsed_answer="C")
    assert fl.classify(argmin, None).primary == "adjacent_confusion"
    rank = row(question_type="rank_k", params={"series": "s", "k": 2},
               expected_answer="B", parsed_answer="C")
    assert fl.runner_up(SPEC, "rank_k", {"series": "s", "k": 2}) == ["D", "C"]
    assert fl.classify(rank, None).primary == "adjacent_confusion"
    both = fl.classify(row(parsed_answer="B"), twin_correct=True)
    assert (both.primary, both.secondary) == ("perception", ["adjacent_confusion"])


def test_value_misread_records_magnitude_and_direction() -> None:
    numeric = row(question_type="read_value", answer_format="numeric",
                  parsed_answer=200, expected_answer=180)
    result = fl.classify(numeric, None)
    assert result.primary == "value_misread"
    assert result.details == {"error": 20.0, "direction": "over",
                              "relative_error": pytest.approx(20 / 180)}
    under = fl.classify(numeric | {"parsed_answer": 150}, None)
    assert under.details["direction"] == "under"


def test_hallucination_false_abstain_and_statuses() -> None:
    made_up = row(question_type="unanswerable", answer_format="not_answerable",
                  expected_answer="NOT_ANSWERABLE", parsed_answer=42, params={"series": "s"})
    assert fl.classify(made_up, None).primary == "hallucination"
    abstain = fl.classify(row(parsed_answer="NOT_ANSWERABLE"), None)
    assert abstain.primary == "false_abstain"
    for status in ("unparseable", "refused", "api_error"):
        assert fl.classify(row(status=status), None).primary == status


# --- 5.11-5.13 on stored data ------------------------------------------------


@pytest.fixture
def evaluated(db_session: Session, charts: ChartsPlugin) -> Session:
    """A small dataset with hand-set image and text-twin responses for one model."""
    for group in charts.dataset_plan("D-test", 3, 9)[:3]:
        generate_group(db_session, charts, "D-test", group)
    build_dataset_questions(db_session, charts, "D-test", seed=9)
    fill_ground_truth(db_session, charts, "D-test")
    db_session.add(db.Model(id="m/x", provider="m", model_id="x", is_free=True))
    db_session.add(db.EvalRun(id="RUN-a", name="a", prompt_version="p1", config_json={},
                              status="completed"))
    db_session.flush()
    pairs = db_session.execute(
        select(db.Question, db.Scene).join(db.Scene).order_by(db.Scene.id)
    ).all()
    for i, (question, scene) in enumerate(pairs):
        clean = scene.factor_name is None
        # Clean scenes right, every variant wrong: a perception effect of each factor.
        _respond(db_session, question, "image", correct=clean, index=i)
        if clean:
            _respond(db_session, question, "text_twin", correct=True, index=i)
    db_session.commit()
    return db_session


def _respond(session: Session, question: db.Question, condition: str, correct: bool,
             index: int) -> None:
    expected = question.expected_answer_json
    if correct:
        parsed = expected
    elif question.answer_format == "choice":
        parsed = next(o for o in question.options_json if o != expected)
    else:
        parsed = float(expected) + 1000
    session.add(db.Response(
        id=f"R-{index}-{condition}", eval_run_id="RUN-a", question_id=question.id,
        model_id="m/x", condition=condition, raw_response="{}", parsed_answer=parsed,
        status="completed", is_correct=correct,
    ))


def test_failures_effects_and_decomposition_on_stored_data(evaluated: Session) -> None:
    frame = load_responses(evaluated, ["RUN-a"])
    variants = frame[(frame["condition"] == "image") & (frame["factor_name"] != "clean")]
    assert len(variants) == 14  # bar 4 + grouped 5 + line 5

    written = fl.write_failures(evaluated, frame)
    stored = evaluated.scalars(select(db.Failure)).all()
    assert written == len(stored) == len(variants)
    assert {f.primary_label for f in stored} == {"perception"}
    assert fl.write_failures(evaluated, frame) == written  # recomputing replaces, no duplicates
    assert len(evaluated.scalars(select(db.Failure)).all()) == written

    effects = factor_effects(frame)
    assert set(effects["factor"]) == {"value_labels", "gridlines", "baseline",
                                      "color_similarity", "degrade"}
    assert (effects["delta"] == -1).all() and (effects["b_clean_only"] == effects["n_pairs"]).all()
    gridlines = effects.set_index("factor").loc["gridlines"]
    assert gridlines["n_pairs"] == 3 and gridlines["p_mcnemar"] == pytest.approx(0.25)
    assert (effects["p_holm"] >= effects["p_mcnemar"]).all()

    shares = fl.decomposition(frame)
    assert shares.to_dict("records") == [
        {"model": "m/x", "label": "perception", "count": 14, "share": 1.0, "n": 14}
    ]


def test_paired_bootstrap_ci() -> None:
    clean = [True] * 20
    variant = [True] * 10 + [False] * 10
    low, high = paired_bootstrap_ci(clean, variant, seed=1)
    assert -0.75 < low < -0.5 < high < -0.25
    assert paired_bootstrap_ci([True], [True]) == (0.0, 0.0)


# --- 5.14-5.16 ---------------------------------------------------------------

GAP_LEVELS = [50, 35, 25, 18, 12, 8, 5, 3, 2, 1]


def observer(threshold: float, chance: float, slope: float, seed: int):
    """A simulated model that is right 70.7% of the time at `threshold`."""
    share = (0.707 - chance) / (1 - chance)
    a = math.log(share / (1 - share)) - slope * math.log(threshold)
    rng = np.random.default_rng(seed)

    def p(level: float) -> float:
        return chance + (1 - chance) / (1 + math.exp(-(a + slope * math.log(level))))

    def ask_and_grade(level: float, trial: int) -> bool:
        return bool(rng.random() < p(level))

    return ask_and_grade, p


def test_staircase_follows_the_spec_rules() -> None:
    answers = iter([True, True, True, True, False, True, True, False])
    result = run_staircase(GAP_LEVELS, lambda level, trial: next(answers), max_trials=8)
    assert [t.level for t in result.trials] == [50, 50, 35, 35, 25, 35, 35, 25]
    assert result.reversals == [35, 25, 35]  # down at trial 5, up at 7, down at 8
    assert result.threshold == pytest.approx((35 + 25 + 35) / 3)


def test_staircase_stops_at_eight_reversals() -> None:
    flip = iter([True, True, False] * 40)
    result = run_staircase(GAP_LEVELS, lambda level, trial: next(flip), max_trials=200)
    assert len(result.reversals) == 8
    assert result.threshold == pytest.approx(np.mean(result.reversals[-6:]))


def test_staircase_converges_within_one_level() -> None:
    true_index = GAP_LEVELS.index(8)
    found = []
    for seed in range(40):
        ask, _ = observer(8, chance=1 / 6, slope=6, seed=seed)
        threshold = run_staircase(GAP_LEVELS, ask).threshold
        found.append(min(range(len(GAP_LEVELS)),
                         key=lambda i: abs(math.log(GAP_LEVELS[i]) - math.log(threshold))))
    assert abs(np.median(found) - true_index) <= 1


def test_psychometric_fit_recovers_the_threshold() -> None:
    ask, _ = observer(8, chance=1 / 6, slope=3, seed=3)
    rng = np.random.default_rng(4)
    levels = [float(rng.choice(GAP_LEVELS)) for _ in range(800)]
    correct = [ask(level, i) for i, level in enumerate(levels)]
    fit = fit_psychometric(levels, correct, chance=1 / 6)
    assert fit["crossing"] == pytest.approx(8, rel=0.25)
    flat = fit_psychometric([5, 5, 5], [True, False, True])
    assert flat["crossing"] is None


def test_indistinguishable_from_chance() -> None:
    assert indistinguishable_from_chance(11, 20, 0.5)
    assert not indistinguishable_from_chance(19, 20, 0.5)
    assert indistinguishable_from_chance(0, 0, 0.5)


def test_factor_effects_do_not_depend_on_row_order() -> None:
    """Postgres and SQLite return rows in different orders; the bootstrap CI must not change."""
    rows = []
    for g in range(30):
        clean_ok, variant_ok = g % 3 != 0, g % 4 != 0
        for factor, ok in (("clean", clean_ok), ("gridlines", variant_ok)):
            rows.append({"model": "m/x", "condition": "image", "role": "main", "status": "completed",
                         "factor_name": factor, "factor_level": "clean" if factor == "clean" else "off",
                         "group_id": f"G-{g:02d}", "question_id": f"Q-{g:02d}", "is_correct": ok})
    frame = pd.DataFrame(rows)
    expected = factor_effects(frame)
    for state in range(20):
        shuffled = frame.sample(frac=1, random_state=state).reset_index(drop=True)
        pd.testing.assert_frame_equal(factor_effects(shuffled), expected)
