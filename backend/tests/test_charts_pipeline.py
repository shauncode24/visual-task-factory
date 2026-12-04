"""Tests for the scene validation pipeline with the charts plug-in (steps 2.36-2.38)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.pipeline import (
    PlannedGroup,
    SceneRequest,
    generate_group,
    resolve_image_path,
    validate_and_store_scene,
)
from vtf.core.plugin import FamilyPlugin
from vtf.core.registry import get_plugin
from vtf.core.schemas import Difficulty, Family, ProfileSpec, QuestionRole, parse_scene_spec
from vtf.plugins import load_plugins
from vtf.plugins.charts import renderer
from vtf.plugins.charts.fidelity import same_data
from vtf.plugins.charts.plugin import ChartsPlugin


def request(subtype: str = "bar", **overrides: object) -> SceneRequest:
    data = {
        "family": Family.CHARTS,
        "subtype": subtype,
        "difficulty": Difficulty.MEDIUM,
        "seed": 7,
    } | overrides
    return SceneRequest(**data)


def test_plugin_implements_the_protocol_and_registers() -> None:
    assert isinstance(ChartsPlugin(), FamilyPlugin)
    load_plugins()
    load_plugins()
    assert get_plugin("charts").name == "charts"


def test_accepted_and_rejected_scenes_are_stored(
    db_session: Session, charts: ChartsPlugin, temp_logs: Path
) -> None:
    good = validate_and_store_scene(db_session, charts, "D-test", request(), group_id="G-1")
    zero = request(profile=ProfileSpec(characteristics=["zero_value"]))
    bad = validate_and_store_scene(
        db_session, charts, "D-test", zero, group_id="G-2", factor=("baseline", "truncated")
    )
    impossible = request(
        subtype="pie", profile=ProfileSpec(characteristics=["negative_value"])
    )
    no_data = validate_and_store_scene(
        db_session, charts, "D-test", impossible, group_id="G-3"
    )

    stored = {s.id: s for s in db_session.scalars(select(db.Scene))}
    assert stored[good.id].accepted and stored[good.id].reject_reason is None
    assert not stored[bad.id].accepted
    assert stored[bad.id].reject_reason.startswith("constraints:")
    assert not stored[no_data.id].accepted
    assert stored[no_data.id].reject_reason.startswith("data:")
    assert stored[no_data.id].spec_json is None
    lines = (temp_logs / "generate.jsonl").read_text().splitlines()
    assert [json.loads(line)["accepted"] for line in lines] == [True, False, False]


def test_fidelity_failure_is_rejected_with_reason(
    db_session: Session, charts: ChartsPlugin, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_render = renderer.render

    def wrong_data(spec, factors, out_dir):  # renders different values than the spec
        name = next(iter(spec.series))
        values = [v + 40 for v in spec.series[name]]
        return real_render(spec.model_copy(update={"series": {name: values}}), factors, out_dir)

    monkeypatch.setattr(renderer, "render", wrong_data)
    row = validate_and_store_scene(db_session, charts, "D-test", request(), group_id="G-1")
    assert not row.accepted
    assert row.reject_reason.startswith("fidelity:")
    assert row.fidelity_status == "failed"
    assert row.image_path is not None  # kept as evidence


def test_scene_row_has_every_reproducibility_field(
    db_session: Session, charts: ChartsPlugin
) -> None:
    row = validate_and_store_scene(db_session, charts, "D-test", request(), group_id="G-1")
    db_session.expire_all()
    row = db_session.get(db.Scene, row.id)
    assert row.seed == 7
    assert row.config_json["subtype"] == "bar"
    assert row.config_json["render_metadata"]["calibration"]["right"] > 0
    assert row.generator_version and row.renderer_version
    assert set(row.library_versions_json) >= {"matplotlib", "numpy", "pillow", "opencv"}
    assert parse_scene_spec(row.spec_json) == charts.sample_spec(
        "bar", Difficulty.MEDIUM, ProfileSpec(), 7
    )
    assert len(row.image_sha256) == 64
    assert resolve_image_path(row.image_path).stem == row.image_sha256
    assert row.fidelity_status == "passed" and row.fidelity_report_json["passed"]


@pytest.mark.parametrize(("subtype", "siblings"), [("bar", 4), ("grouped_bar", 5), ("line", 5)])
def test_minimal_pair_group_shares_data(
    db_session: Session, charts: ChartsPlugin, subtype: str, siblings: int
) -> None:
    group = PlannedGroup(
        group_id="G-pair",
        request=request(subtype),
        factors=charts.applicable_factors(subtype),
    )
    rows = generate_group(db_session, charts, "D-test", group)
    assert len(rows) == 1 + siblings
    assert all(r.accepted for r in rows), [r.reject_reason for r in rows]
    assert {r.group_id for r in rows} == {"G-pair"}
    assert len({r.image_sha256 for r in rows}) == len(rows)
    base = parse_scene_spec(rows[0].spec_json)
    for row in rows[1:]:
        variant = parse_scene_spec(row.spec_json)
        assert same_data(base, variant)
        assert variant.factors == {**base.factors, row.factor_name: row.factor_level}


def test_control_scene_passes(db_session: Session, charts: ChartsPlugin) -> None:
    for seed in range(10):
        row = validate_and_store_scene(
            db_session,
            charts,
            "D-test",
            request(difficulty=Difficulty.EASY, seed=seed, role=QuestionRole.CONTROL),
            group_id=f"G-control-{seed}",
        )
        assert row.accepted, row.reject_reason
        spec = parse_scene_spec(row.spec_json)
        values = sorted(spec.series[next(iter(spec.series))], reverse=True)
        assert len(values) == 3 and values[1] <= 0.5 * values[0]
        assert spec.factors == {"text_size": "large"}


def test_staircase_scene_runs_the_resolution_check(
    db_session: Session, charts: ChartsPlugin, monkeypatch: pytest.MonkeyPatch
) -> None:
    knob = request(knobs={"top2_gap_pct": 1.0}, role=QuestionRole.STAIRCASE)
    assert validate_and_store_scene(db_session, charts, "D-test", knob, group_id="G-k").accepted
    monkeypatch.setattr(
        "vtf.plugins.charts.fidelity.KNOB_MIN_SEPARATION_PX", 50.0
    )
    row = validate_and_store_scene(db_session, charts, "D-test", knob, group_id="G-k2")
    assert not row.accepted and "below render resolution" in row.reject_reason


def test_dataset_plan_shape() -> None:
    plan = ChartsPlugin().dataset_plan("D-x", 30, 42)
    roles = [g.request.role for g in plan]
    subtypes = [g.request.subtype for g in plan if g.request.role is QuestionRole.MAIN]
    assert roles.count(QuestionRole.MAIN) == 50
    assert roles.count(QuestionRole.CONTROL) == 10
    assert roles.count(QuestionRole.UNANSWERABLE) == 10
    assert subtypes.count("pie") == 20
    assert sum(1 + len(g.factors) for g in plan if g.request.subtype != "pie"
               and g.request.role is QuestionRole.MAIN) == 170
    assert len({g.group_id for g in plan}) == len(plan)
    assert plan == ChartsPlugin().dataset_plan("D-x", 30, 42)
