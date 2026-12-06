"""Snapshot and seed (step 13.4): copy a database, load it into an empty one, restore images."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vtf.core import db
from vtf.core.pipeline import SceneRequest, validate_and_store_scene
from vtf.core.schemas import Difficulty, Family
from vtf.core.snapshot import load_snapshot, restore_images, write_snapshot
from vtf.plugins import load_plugins
from vtf.plugins.charts.plugin import ChartsPlugin


def _count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_round_trip_keeps_rows_and_rebuilds_identical_images(
    db_session: Session, charts: ChartsPlugin, tmp_path: Path
) -> None:
    load_plugins()
    request = SceneRequest(family=Family.CHARTS, subtype="bar",
                           difficulty=Difficulty.MEDIUM, seed=7)
    scene = validate_and_store_scene(db_session, charts, "D-test", request, group_id="G-1")
    assert scene.accepted
    db_session.add(db.AuditLog(item_type="question", item_id="Q-1", reviewer="t",
                               decision="keep", reason="ok"))
    db_session.commit()

    counts = write_snapshot(db_session.get_bind(), tmp_path / "snap", charts.image_dir)
    assert (tmp_path / "snap" / "images" / f"{scene.image_sha256}.png").exists()
    assert counts["scenes"] == 1 and counts["datasets"] == 1 and counts["audit_log"] == 1

    target = db.make_engine(f"sqlite:///{(tmp_path / 'copy.sqlite').as_posix()}")
    assert load_snapshot(target, tmp_path / "snap") == counts
    with db.make_session_factory(target)() as copy:
        stored = copy.get(db.Scene, scene.id)
        assert stored.spec_json == scene.spec_json
        assert copy.get(db.Dataset, "D-test").created_at is not None

        images = tmp_path / "restored"
        report = restore_images(copy, images, tmp_path / "snap")
        assert (report.copied, report.rendered, report.mismatched) == (1, 0, [])
        assert (images / f"{scene.image_sha256}.png").exists()
        assert restore_images(copy, images).present == 1

        # Without a stored copy the image is rendered again from its spec.
        rendered = restore_images(copy, tmp_path / "rendered", source=None)
        assert (rendered.copied, rendered.rendered, rendered.mismatched) == (0, 1, [])

        # New audit rows continue after the loaded ids.
        copy.add(db.AuditLog(item_type="question", item_id="Q-2", reviewer="t",
                             decision="keep", reason="ok"))
        copy.commit()
        assert _count(copy, db.AuditLog) == 2

    with pytest.raises(ValueError, match="already holds datasets"):
        load_snapshot(target, tmp_path / "snap")
    target.dispose()
