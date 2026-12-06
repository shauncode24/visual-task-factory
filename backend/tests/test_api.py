"""Pipeline runs and the API, end to end on SQLite with a fake model (no quota used)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vtf.api import deps, routes_pipeline
from vtf.api.main import app
from vtf.core import config, db
from vtf.core.registry import get_plugin
from vtf.evaluation.adapters import ProviderAdapter, RawResult
from vtf.jobs import store
from vtf.jobs.settings import RunSettings, dataset_id_for, estimate, plan_family
from vtf.jobs.worker import execute
from vtf.plugins import load_plugins

GOOD, FLAKY = "gemini/fake", "groq/fake"
SETTINGS = {
    "families": ["charts", "spatial"], "models": [GOOD, FLAKY], "n": 3, "seed": 7,
    "factors": ["gridlines", "background_noise"], "text_twin": True, "include_checks": True,
    "staircase": True, "knobs": ["category_load"], "trials": 8,
}


class Fake(ProviderAdapter):
    failing: set[str] = set()

    def __init__(self, model_id: str) -> None:
        self.provider, self.model = model_id.split("/")

    async def _ask(self, prompt: str, image_png: bytes | None) -> RawResult:
        if f"{self.provider}/{self.model}" in self.failing:
            return RawResult(text=None, latency_ms=0, status_code=400,
                             error="429 rate limit reached for org_abc123")
        return RawResult(text='{"answer": "NOT_ANSWERABLE"}', latency_ms=0)


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory):
    """A temporary database and data folder holding one finished pipeline run."""
    root: Path = tmp_path_factory.mktemp("api")
    patch = pytest.MonkeyPatch()
    url = f"sqlite:///{(root / 'vtf.sqlite').as_posix()}"
    patch.setattr(config, "DATABASE_URL", url)
    patch.setattr(config, "DATA_DIR", root / "data")
    patch.setattr(config, "LOGS_DIR", root / "logs")
    patch.setattr(config, "DOCS_DIR", root / "docs")
    patch.setattr(config, "MODELS", [GOOD, FLAKY])
    patch.setenv("VTF_RPM_GEMINI", "100000")
    patch.setenv("VTF_RPM_GROQ", "100000")
    load_plugins()
    for family in ("charts", "spatial"):
        patch.setattr(get_plugin(family), "image_dir", root / "data" / "images")
    Fake.failing = {FLAKY}
    deps.forget_cached_frames()
    job = store.create(RunSettings(**SETTINGS))["id"]
    status = execute(job, session_factory=deps.session_factory(), adapter_factory=Fake,
                     check_models=lambda m: None, controllable=False)
    yield {"job": job, "status": status, "root": root, "client": TestClient(app)}
    patch.undo()
    deps.forget_cached_frames()


def get(world, path: str, **params):
    response = world["client"].get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_filters_keep_the_seeds_and_name_their_own_dataset():
    plain = RunSettings(models=[GOOD], n=6)
    pies = RunSettings(models=[GOOD], n=6, subtypes=["pie"], factors=[])
    assert dataset_id_for(plain, "charts") == "charts-n6-s42"
    assert dataset_id_for(pies, "charts").startswith("charts-n6-s42-f")
    _, everything = plan_family(plain, "charts")
    _, filtered = plan_family(pies, "charts")
    assert {g.request.subtype for g in filtered if g.request.role == "main"} == {"pie"}
    seeds = {g.request.seed for g in everything}
    assert {g.request.seed for g in filtered} <= seeds
    assert all(not g.factors for g in filtered)


def test_bad_settings_are_refused():
    with pytest.raises(ValueError, match="unknown scene types"):
        RunSettings(models=[GOOD], subtypes=["donut"])
    with pytest.raises(ValueError, match="at least one model"):
        RunSettings()


def test_estimate_counts_images_and_calls():
    result = estimate(RunSettings(**SETTINGS))
    assert result["images"] > 0
    per_model = result["evaluate_calls_per_model"] + result["breakpoint_calls_per_model"]
    assert result["total_calls"] == 2 * per_model


def test_run_completes_and_failed_calls_are_not_wrong(world):
    assert world["status"] == "completed"
    detail = get(world, f"/api/eval-runs/{world['job']}")
    assert [s["status"] for s in detail["stages"]] == ["done"] * 6
    assert detail["newest_images"] and detail["newest_answers"]
    assert detail["run"]["failed_calls"] > 0
    assert "retry-failed" in detail["run"]["actions"]
    assert any("not counted as wrong" in p for p in detail["problems"])
    assert "org_abc123" not in str(detail)
    rows = get(world, "/api/results/accuracy", run=world["job"], group_by="model")["rows"]
    flaky = next(r for r in rows if r["model"] == FLAKY)
    assert flaky["n"] == 0 and flaky["api_errors"] > 0 and flaky["accuracy"] is None


def test_retry_failed_asks_only_the_failed_calls_again(world):
    Fake.failing = set()
    before = get(world, f"/api/eval-runs/{world['job']}")["run"]
    resumed = store.resume(world["job"], retry_failed=True, launch=lambda job: 0)
    assert resumed["status"] == "queued"
    status = execute(world["job"], session_factory=deps.session_factory(), adapter_factory=Fake,
                     check_models=lambda m: None, controllable=False)
    deps.forget_cached_frames()
    after = get(world, f"/api/eval-runs/{world['job']}")["run"]
    assert status == "completed"
    assert after["failed_calls"] < before["failed_calls"]
    assert after["answers"] > before["answers"]


def test_history_overview_and_results(world):
    job = world["job"]
    assert get(world, "/api/health")["status"] == "ok"
    assert [r["id"] for r in get(world, "/api/eval-runs")] == [job]
    overview = get(world, "/api/overview", run=job)
    assert overview["validation_pass_rate"] == 1.0
    assert overview["totals"]["calls"] > 0
    summary = get(world, "/api/results/summary", run=job)
    assert [s["id"] for s in summary["sections"]] == [
        "accuracy", "seeing", "factors", "breakpoints", "invention"]
    assert all(s["answers"] for s in summary["sections"])
    for name in ("factor-effects", "decomposition", "controls"):
        get(world, f"/api/experiments/{name}", run=job)
    breakpoints = get(world, "/api/experiments/breakpoints", run=job)
    assert breakpoints["trials"][0]["image_url"]
    stairs = get(world, "/api/explore", run=job, role="staircase", knob="category_load",
                 model=GOOD, page_size=200)
    trials = [t for t in breakpoints["trials"] if t["knob"] == "category_load"
              and t["model"] == GOOD]
    assert {c["question_id"] for c in stairs["items"]} == {t["question_id"] for t in trials}
    assert stairs["total"] == len({t["question_id"] for t in trials})
    assert get(world, "/api/explore", run=job, role="staircase", knob="other")["total"] == 0
    compared = get(world, "/api/eval-runs/compare", a=job, b=job)
    assert compared["rows"] and compared["settings_that_differ"] == {}


def test_explore_filters_and_item_history(world):
    job = world["job"]
    page = get(world, "/api/explore", run=job, family="charts", page_size=200)
    assert page["total"] > 0 and {c["family"] for c in page["items"]} == {"charts"}
    assert {c["factor"] for c in page["items"]} <= {"clean", "gridlines"}
    wrong = get(world, "/api/explore", run=job, outcome="wrong", model=GOOD)
    card = wrong["items"][0]
    assert world["client"].get(card["image_url"]).headers["content-type"] == "image/png"
    item = get(world, f"/api/items/{card['question_id']}", run=job)
    assert [s["title"][0] for s in item["steps"]] == list("123456")
    answers = next(m for m in item["models"] if m["model"] == GOOD)
    assert answers["verdict"] == "wrong" and answers["why"]
    attempt = answers["attempts"][0]
    assert attempt["raw_reply"] and attempt["prompt"]
    seed = item["steps"][0]["data"]["seed"]
    assert seed not in attempt["prompt"]
    assert item["siblings"]
    failures = get(world, "/api/failures", run=job, model=GOOD)
    detail = get(world, f"/api/failures/{failures['items'][0]['response_id']}", run=job)
    assert detail["item"]["image_url"]


def test_stored_data_browsing(world):
    datasets = get(world, "/api/datasets")
    assert all(d["source"] == "pipeline" for d in datasets)
    scenes = get(world, "/api/scenes", family="spatial", accepted=True, factor="clean")
    assert scenes["total"] > 0
    scene = get(world, f"/api/scenes/{scenes['items'][0]['id']}")
    assert scene["spec"] and scene["fidelity_report"]
    assert get(world, "/api/questions", family="spatial", role="control")["total"] > 0


def test_review_decision_is_logged(world):
    queue = get(world, "/api/audit", run=world["job"])["queue"]
    question = queue[0]["question_id"]
    body = {"question_ids": [question], "decision": "keep", "reason": "checked", "reviewer": "t"}
    assert world["client"].post("/api/audit", json=body).status_code == 200
    log = get(world, "/api/audit", run=world["job"])["log"]
    assert log[0]["question_id"] == question
    assert (world["root"] / "docs" / "MANUAL_FIXES.md").exists()


def test_reliability_cards(world):
    data = get(world, "/api/results/reliability", run=world["job"])
    assert {c["model"] for c in data["cards"]} == {GOOD, FLAKY}
    assert data["rules"]["min_n"] > 0 and data["sources"]
    for card in data["cards"]:
        rated = [*card["use_for"], *card["avoid"], *card["mixed"], *card["not_rated"]]
        assert all(s["n"] > 0 and s["ci_low"] <= s["accuracy"] <= s["ci_high"] for s in rated)
        assert card["failed_calls"] >= 0


def test_hard_set_endpoints(world, monkeypatch: pytest.MonkeyPatch):
    from vtf.analysis.harden import KnobTarget
    from vtf.api import routes_harden
    from vtf.harden_run import HardenResult

    client = world["client"]
    body = {"run": world["job"], "model": "ollama/nobody"}
    refused = client.post("/api/harden", json=body)
    assert refused.status_code == 409 and "nothing to build from" in refused.json()["detail"]
    assert client.get("/api/harden/H-000000000000").status_code == 404
    assert client.get("/api/harden/..%2Fsecret").status_code == 404

    folder = world["root"] / "hard"

    def build(session, **kw):  # stands in for the rendering, which the pipeline tests cover
        folder.mkdir(exist_ok=True)
        (folder / "items.jsonl").write_text("")
        kw["report"]("aiming")
        return HardenResult("hardened-x", folder, items=3, targets=["a"])

    monkeypatch.setattr(routes_harden.harden_run, "plan", lambda *a: (
        [KnobTarget("top2_gap_pct", (8,), "a")], [], []))
    monkeypatch.setattr(routes_harden.harden_run, "harden", build)
    started = client.post("/api/harden", json=body)
    assert started.status_code == 202
    job = started.json()["id"]
    for thread in __import__("threading").enumerate():
        if thread is not __import__("threading").main_thread() and thread.daemon:
            thread.join(timeout=20)
    state = get(world, f"/api/harden/{job}")
    assert state["status"] == "done" and state["items"] == 3 and state["log"] == ["aiming"]
    assert "folder" not in state  # a server path is not shown
    zipped = client.get(state["download"])
    assert zipped.status_code == 200 and zipped.content.startswith(b"PK")


def test_exports_and_pdf_download(world):
    for path in (f"/api/export/{world['job']}.csv", f"/api/export/{world['job']}.json"):
        assert world["client"].get(path).status_code == 200
    report = world["client"].get(f"/api/reports/{world['job']}.pdf")
    assert report.content.startswith(b"%PDF")


def test_pipeline_runs_stay_out_of_the_reported_results(world):
    from vtf.analysis.audit import audit_queue
    from vtf.analysis.report import breakpoint_tables, metrics
    from vtf.cli import _runs

    with deps.session_factory()() as session:
        assert _runs(session, "all") == []
        assert breakpoint_tables(session)[1].empty
        assert metrics(session) == {"datasets": {}, "models": {},
                                    "audit": metrics(session)["audit"]}
        assert audit_queue(session) == []
        assert session.get(db.EvalRun, world["job"]) is not None


def test_starting_and_controlling_a_run(world, monkeypatch: pytest.MonkeyPatch):
    client = world["client"]
    monkeypatch.setattr(store, "spawn", lambda job: 0)
    monkeypatch.setattr(routes_pipeline, "preflight", lambda model: None)
    started = client.post("/api/eval-runs", json={**SETTINGS, "name": "second"})
    assert started.status_code == 201, started.text
    job = started.json()["id"]
    assert client.post("/api/eval-runs", json=SETTINGS).status_code == 409  # one at a time
    assert client.post(f"/api/eval-runs/{job}/pause").json()["requested"] == "pause"
    assert store.read_control(job) == "pause"
    state = store.read_state(job)
    state["status"] = "paused"
    store.write_state(state)
    assert client.post(f"/api/eval-runs/{job}/resume").json()["status"] == "queued"
    assert store.read_control(job) is None
    assert get(world, f"/api/eval-runs/{job}/log")["lines"] == []


def test_unusable_models_are_explained(world, monkeypatch: pytest.MonkeyPatch):
    from vtf.evaluation.adapters import ModelUnavailable

    def missing(model: str) -> None:
        raise ModelUnavailable("The Ollama model 'x' is not downloaded. Run `ollama pull x`.")

    monkeypatch.setattr(routes_pipeline, "preflight", missing)
    status = get(world, "/api/models")[0]
    assert status["state"] == "not_downloaded" and "ollama pull" in status["message"]
    refused = world["client"].post("/api/eval-runs", json=SETTINGS)
    assert refused.status_code == 409 and "ollama pull" in refused.json()["detail"]


def test_requests_from_elsewhere_are_refused(world):
    client = world["client"]
    foreign = client.post("/api/eval-runs", json=SETTINGS, headers={"Origin": "http://evil.test"})
    assert foreign.status_code == 403
    assert client.get("/api/health", headers={"Host": "evil.test"}).status_code == 400
    assert client.get("/api/eval-runs/PIPE-../x").status_code == 404
    invalid = client.post("/api/pipeline/estimate", json={"models": ["gemini/other"]})
    assert invalid.status_code == 422
