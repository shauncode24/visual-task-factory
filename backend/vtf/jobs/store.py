"""Run state on disk: `data/jobs/<id>/` holds state, log, control file and results.

The worker owns `state.json` while it is alive; others ask it to pause or stop
through the control file, and write the state only when no worker is running.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from vtf.core import config
from vtf.core.pipeline import PIPELINE_PREFIX
from vtf.jobs.settings import STAGE_LABELS, RunSettings, planned_counts

ACTIVE = ("queued", "running")
RESUMABLE = ("paused", "stopped", "interrupted", "failed", "completed")
STALE_AFTER_S = 60.0  # no heartbeat for this long means the worker is gone
_JOB_ID = re.compile(r"PIPE-[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")


class JobError(RuntimeError):
    """A request that the current state of the run does not allow."""


def now() -> str:
    return datetime.now(UTC).isoformat()


def jobs_dir() -> Path:
    return config.DATA_DIR / "jobs"


def job_dir(job_id: str) -> Path:
    if not _JOB_ID.fullmatch(job_id):
        raise KeyError(job_id)
    return jobs_dir() / job_id


def stairs_run_id(job_id: str) -> str:
    return f"{job_id}-stairs"


def write_state(state: dict) -> None:
    directory = job_dir(state["id"])
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f"state.{os.getpid()}.tmp"
    temporary.write_text(json.dumps(state, indent=1), encoding="utf-8")
    for attempt in range(50):  # Windows refuses the rename while a reader has the file open
        try:
            os.replace(temporary, directory / "state.json")
            return
        except PermissionError:
            time.sleep(0.02 * (attempt + 1))
    os.replace(temporary, directory / "state.json")


def read_state(job_id: str) -> dict:
    path = job_dir(job_id) / "state.json"
    if not path.exists():
        raise KeyError(job_id)
    for _ in range(10):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)
    return json.loads(path.read_text(encoding="utf-8"))


def effective_status(state: dict) -> str:
    """The stored status, or "interrupted" if the worker stopped reporting."""
    if state["status"] in ACTIVE:
        if time.time() - state.get("heartbeat", 0) > STALE_AFTER_S:
            return "interrupted"
    return state["status"]


def load(job_id: str) -> dict:
    state = read_state(job_id)
    state["status"] = effective_status(state)
    request = read_control(job_id)
    state["requested"] = request if state["status"] in ACTIVE else None
    return state


def list_jobs() -> list[dict]:
    """Every run, newest first."""
    if not jobs_dir().exists():
        return []
    found = []
    for path in jobs_dir().iterdir():
        if _JOB_ID.fullmatch(path.name) and (path / "state.json").exists():
            found.append(load(path.name))
    return sorted(found, key=lambda s: s["created_at"], reverse=True)


def active_job() -> dict | None:
    return next((s for s in list_jobs() if s["status"] in ACTIVE), None)


def create(settings: RunSettings) -> dict:
    job_id = f"{PIPELINE_PREFIX}{datetime.now(UTC):%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    counts = planned_counts(settings)
    state = {
        "id": job_id,
        "name": settings.name.strip() or f"Run {datetime.now():%d %b %H:%M}",
        "settings": settings.model_dump(mode="json"),
        "datasets": {f["family"]: f["dataset_id"] for f in counts["families"]},
        "planned": counts,
        "status": "queued",
        "created_at": now(),
        "started_at": None,
        "finished_at": None,
        "heartbeat": time.time(),
        "retry_failed": False,
        "stages": [{"id": s, "label": STAGE_LABELS[s], "status": "waiting", "detail": ""}
                   for s in settings.active_stages()],
        "problems": [],
        "notes": [],
    }
    write_state(state)
    return state


def read_control(job_id: str) -> str | None:
    path = job_dir(job_id) / "control.txt"
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def clear_control(job_id: str) -> None:
    (job_dir(job_id) / "control.txt").unlink(missing_ok=True)


def log_path(job_id: str) -> Path:
    return job_dir(job_id) / "worker.log"


def spawn(job_id: str) -> int:
    """Start `vtf pipeline --job <id>` as its own process, logging to the run folder."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    with log_path(job_id).open("ab") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "vtf.cli", "pipeline", "--job", job_id],
            cwd=config.ROOT_DIR, stdout=log, stderr=subprocess.STDOUT, env=environment,
            creationflags=flags,
        )
    return process.pid


def start(settings: RunSettings, launch=spawn) -> dict:
    if running := active_job():
        raise JobError(f"“{running['name']}” is still running. Pause or stop it first.")
    state = create(settings)
    launch(state["id"])
    return load(state["id"])


def request_halt(job_id: str, action: str) -> dict:
    """Pause or stop: ask a live worker, or just set the state of a finished one."""
    if action not in ("pause", "stop"):
        raise ValueError(action)
    state = load(job_id)
    if state["status"] in ACTIVE:
        (job_dir(job_id) / "control.txt").write_text(action, encoding="utf-8")
    elif action == "stop" and state["status"] in ("paused", "interrupted"):
        stored = read_state(job_id)
        stored["status"] = "stopped"
        write_state(stored)
    else:
        raise JobError(f"this run is {state['status']}; there is nothing to {action}")
    return load(job_id)


def resume(job_id: str, *, retry_failed: bool = False, launch=spawn) -> dict:
    state = load(job_id)
    if state["status"] not in RESUMABLE:
        raise JobError("this run is already running")
    if state["status"] == "completed" and not retry_failed:
        raise JobError("this run has finished; use “Retry failed calls” or start a new run")
    if running := active_job():
        raise JobError(f"“{running['name']}” is still running. Pause or stop it first.")
    clear_control(job_id)
    stored = read_state(job_id)
    stored.update(status="queued", heartbeat=time.time(), finished_at=None,
                  retry_failed=retry_failed, problems=[])
    for stage in stored["stages"]:
        stage.update(status="waiting", detail="")
    write_state(stored)
    launch(job_id)
    return load(job_id)


def tail_log(job_id: str, lines: int = 200) -> list[str]:
    path = log_path(job_id)
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
