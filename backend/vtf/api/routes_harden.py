"""Build a hard set aimed at one model's weak spots (the dashboard side of `vtf harden`).

Generating verified scenes takes a while, so the work runs on a background thread and the page
polls its state. No model is called. State is kept in memory: after a restart, build the set again
(the stored scenes are reused, so it is quick).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import threading

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from vtf import harden_run
from vtf.api import deps
from vtf.api.deps import get_session
from vtf.api.runs import MAIN_ID, resolve
from vtf.core import config

router = APIRouter(prefix="/api")
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
JOB_ID = re.compile(r"^H-[0-9a-f]{12}$")
LOG_LINES = 20


class HardenRequest(BaseModel):
    run: str = MAIN_ID
    model: str = Field(min_length=1, max_length=200)
    per_target: int = Field(4, ge=1, le=10, description="Scenes per breakpoint level and weak skill")
    seed: int = Field(42, ge=0)


def _job_id(request: HardenRequest) -> str:
    key = f"{request.run}|{request.model}|{request.seed}|{request.per_target}"
    return "H-" + hashlib.sha256(key.encode()).hexdigest()[:12]


def _public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k != "folder"}


def _work(job_id: str, request: HardenRequest, eval_runs: list[str], stair_runs: list[str],
          source: str) -> None:
    job = JOBS[job_id]

    def note(line: str) -> None:
        job["log"] = [*job["log"], line][-LOG_LINES:]

    try:
        with deps.session_factory()() as session:
            result = harden_run.harden(
                session, model=request.model, eval_runs=eval_runs, stair_runs=stair_runs,
                out=config.DATA_DIR / "hardened", seed=request.seed,
                per_target=request.per_target, source=source, report=note)
        shutil.make_archive(str(result.folder), "zip", root_dir=result.folder)
        job.update(status="done", items=result.items, rejected=result.rejected,
                   targets=result.targets, folder=str(result.folder),
                   skipped=[{"what": s.what, "reason": s.reason} for s in result.skipped],
                   download=f"/api/harden/{job_id}.zip")
    except Exception as exc:  # shown to the user; the thread must not die silently
        job.update(status="failed", error=str(exc)[:500])


@router.post("/harden", status_code=202)
def start(request: HardenRequest, session: Session = Depends(get_session)) -> dict:
    """Start building a hard set from one model's breakpoints and unreliable skills."""
    ref = resolve(session, request.run)
    knobs, skills, skipped = harden_run.plan(session, request.model, ref.eval_runs, ref.stair_runs)
    if not knobs and not skills:
        raise HTTPException(409, f"{request.model} has no breakpoint to aim below and no "
                                 "unreliable skill in this run, so there is nothing to build from.")
    job_id = _job_id(request)
    with LOCK:
        if (job := JOBS.get(job_id)) and job["status"] == "running":
            return _public(job)
        JOBS[job_id] = {"id": job_id, "status": "running", "model": request.model, "run": ref.id,
                        "per_target": request.per_target, "seed": request.seed, "log": [],
                        "planned": [t.reason for t in knobs] + [t.reason for t in skills],
                        "items": None, "rejected": None, "targets": [], "skipped": [],
                        "error": None, "download": None}
        threading.Thread(target=_work, daemon=True, args=(
            job_id, request, ref.eval_runs, ref.stair_runs, ref.id)).start()
        return _public(JOBS[job_id])


def _known(job_id: str) -> dict:
    if not JOB_ID.match(job_id) or job_id not in JOBS:
        raise HTTPException(404, "No such hard set. Build it again from the card.")
    return JOBS[job_id]


@router.get("/harden/{job_id}.zip", response_class=FileResponse)
def download(job_id: str):
    job = _known(job_id)
    if job["status"] != "done":
        raise HTTPException(409, "This hard set is not finished yet.")
    return FileResponse(f"{job['folder']}.zip", filename=f"vtf-hard-set-{job_id}.zip",
                        media_type="application/zip")


@router.get("/harden/{job_id}")
def status(job_id: str) -> dict:
    return _public(_known(job_id))
