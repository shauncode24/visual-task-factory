"""Copy the whole database to `results/db_snapshot/` and load it into an empty one (step 13.4).

`write_snapshot` writes one gzipped JSONL file per table. `load_snapshot` inserts
those rows into a database that holds no datasets yet, so a fresh
`docker-compose up` shows the stored results. The scene images are copied too
(`images/<sha256>.png`), because a re-render gives the same pixels but not
always the same PNG bytes on another operating system (zlib builds differ).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, Table, func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from vtf.core import config, db
from vtf.core.registry import get_plugin
from vtf.core.schemas import parse_scene_spec
from vtf.plugins import load_plugins

DEFAULT_DIR = config.RESULTS_DIR / "db_snapshot"
MANIFEST = "manifest.json"
IMAGES = "images"
CHUNK = 500


def _tables() -> list[Table]:
    """Every table, parents before children."""
    return list(db.Base.metadata.sorted_tables)


def _to_json(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_snapshot(
    engine: Engine, out: Path = DEFAULT_DIR, image_dir: Path | None = None
) -> dict[str, int]:
    """Write every table to `out/<table>.jsonl.gz` and the scene images to `out/images/`."""
    out.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with engine.connect() as connection:
        for table in _tables():
            order = list(table.primary_key.columns)
            rows = connection.execute(select(table).order_by(*order)).mappings()
            path = out / f"{table.name}.jsonl.gz"
            # mtime=0 keeps the file bytes stable when the data has not changed.
            with path.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
                n = 0
                for row in rows:
                    line = json.dumps({k: _to_json(v) for k, v in row.items()}, sort_keys=True)
                    gz.write(line.encode() + b"\n")
                    n += 1
            counts[table.name] = n
    images = _copy_images(engine, image_dir or config.DATA_DIR / "images", out / IMAGES)
    manifest = {"tables": counts, "images": images}
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return counts


def _copy_images(engine: Engine, image_dir: Path, out: Path) -> dict[str, int]:
    """Copy each scene image whose bytes match its hash; count what the snapshot holds."""
    out.mkdir(parents=True, exist_ok=True)
    with engine.connect() as connection:
        hashes = set(connection.scalars(
            select(db.Scene.image_sha256).where(db.Scene.image_sha256.is_not(None))
        ))
    for sha in hashes:
        source, target = image_dir / f"{sha}.png", out / f"{sha}.png"
        if not target.exists() and source.exists() and _sha256(source) == sha:
            shutil.copyfile(source, target)
    held = sum((out / f"{sha}.png").exists() for sha in hashes)
    return {"stored": held, "missing": len(hashes) - held}


def _read_rows(path: Path, table: Table) -> Iterator[dict[str, Any]]:
    dates = [c.name for c in table.columns if isinstance(c.type, DateTime)]
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            for name in dates:
                if row.get(name) is not None:
                    row[name] = datetime.fromisoformat(row[name])
            yield row


def is_empty(session: Session) -> bool:
    return session.scalar(select(func.count()).select_from(db.Dataset)) == 0


def _reset_sequences(engine: Engine) -> None:
    """After explicit ids, Postgres sequences must continue from the largest id."""
    if engine.url.get_backend_name() != "postgresql":
        return
    with engine.begin() as connection:
        for table in _tables():
            for column in table.primary_key.columns:
                if column.autoincrement is True:
                    connection.execute(text(
                        f"SELECT setval(pg_get_serial_sequence('{table.name}', '{column.name}'), "
                        f"COALESCE((SELECT MAX({column.name}) FROM {table.name}), 0) + 1, false)"
                    ))


def load_snapshot(engine: Engine, source: Path = DEFAULT_DIR) -> dict[str, int]:
    """Insert the snapshot rows. Refuses a database that already holds datasets."""
    manifest = json.loads((source / MANIFEST).read_text())
    db.init_db(engine)
    with db.make_session_factory(engine)() as session:
        if not is_empty(session):
            raise ValueError("the database already holds datasets; seed only an empty one")
    counts: dict[str, int] = {}
    with engine.begin() as connection:
        for table in _tables():
            path = source / f"{table.name}.jsonl.gz"
            if not path.exists():
                continue
            n = 0
            batch: list[dict[str, Any]] = []
            for row in _read_rows(path, table):
                batch.append(row)
                if len(batch) >= CHUNK:
                    connection.execute(table.insert(), batch)
                    n += len(batch)
                    batch = []
            if batch:
                connection.execute(table.insert(), batch)
                n += len(batch)
            counts[table.name] = n
    _reset_sequences(engine)
    expected = manifest["tables"]
    missing = {t: (counts.get(t, 0), n) for t, n in expected.items() if counts.get(t, 0) != n}
    if missing:
        raise ValueError(f"row counts differ from the manifest (loaded, expected): {missing}")
    return counts


@dataclass
class ImageReport:
    present: int = 0
    copied: int = 0
    rendered: int = 0
    mismatched: list[str] = field(default_factory=list)  # scene ids


def restore_images(
    session: Session, image_dir: Path | None = None, source: Path | None = DEFAULT_DIR
) -> ImageReport:
    """Put back the image of every scene, checked against its stored SHA-256.

    A file is copied from `source/images/` when its bytes match the hash, otherwise
    rendered again from the spec. A render whose hash differs (same pixels, other
    PNG bytes on another OS) is discarded and reported, never stored under the hash.
    """
    load_plugins()
    image_dir = image_dir or config.DATA_DIR / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    stored = source / IMAGES if source is not None else None
    report = ImageReport()
    rows = session.execute(
        select(db.Scene.id, db.Scene.family, db.Scene.spec_json, db.Scene.image_sha256)
        .where(db.Scene.image_sha256.is_not(None), db.Scene.spec_json.is_not(None))
    ).all()
    for scene_id, family, spec, sha in rows:
        target = image_dir / f"{sha}.png"
        if target.exists():
            report.present += 1
            continue
        copy = stored / f"{sha}.png" if stored is not None else None
        if copy is not None and copy.exists() and _sha256(copy) == sha:
            shutil.copyfile(copy, target)
            report.copied += 1
            continue
        plugin = get_plugin(family)
        previous = getattr(plugin, "image_dir", None)
        plugin.image_dir = image_dir  # type: ignore[attr-defined]
        try:
            image = plugin.render(parse_scene_spec(spec), {})
        finally:
            plugin.image_dir = previous  # type: ignore[attr-defined]
        if image.sha256 == sha:
            report.rendered += 1
        else:
            Path(image.path).unlink(missing_ok=True)
            report.mismatched.append(scene_id)
    return report
