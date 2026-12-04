"""Shared fixtures: a temporary database, image folder and log folder."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from vtf.core import config, db
from vtf.plugins.charts.plugin import ChartsPlugin


@pytest.fixture
def temp_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    logs = tmp_path / "logs"
    monkeypatch.setattr(config, "LOGS_DIR", logs)
    return logs


@pytest.fixture
def db_session(tmp_path: Path, temp_logs: Path) -> Iterator[Session]:
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'vtf.sqlite').as_posix()}")
    db.init_db(engine)
    with db.make_session_factory(engine)() as session:
        session.add(
            db.Dataset(
                id="D-test", name="test", version="1", seed=42, config_json={},
                generator_version="1.0",
            )
        )
        session.commit()
        yield session
    engine.dispose()


@pytest.fixture
def charts(tmp_path: Path) -> ChartsPlugin:
    return ChartsPlugin(image_dir=tmp_path / "images")
