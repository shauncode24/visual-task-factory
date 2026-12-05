# CLAUDE.md — Visual Task Factory (VTF)

Instructions for any coding agent working in this repo. Read this first, every session.

## Source of truth
- `SPECIFICATIONS.md` is the single source of truth. If anything disagrees with it, the spec wins.
- `IMPLEMENTATION_STEPS.md` is the build order. Work through it top to bottom, one atomic step at a time. Do not skip ahead. Tick a step only when its "Done when" check passes.
- Spec changes are made in `SPECIFICATIONS.md` first, then logged in its §18 Decisions Log.

## What this project is
A controlled-experiment factory for multimodal AI. It generates synthetic images (business charts + spatial scenes) with known ground truth, auto-generates questions, verifies images and answers independently, evaluates free vision models, and explains failures via minimal pairs, text-twin decomposition and an adaptive staircase.

Hackathon: Innodata AI Hackathon, Track 2. Submission deadline 6 Dec 2026, 11:59 PM IST (internal target 6 PM). **Data/eval freeze: no fixed time (spec D30); freeze once all runs are done, before findings, dashboard and video.**

## Non-negotiable rules
1. **Free tools only.** No paid APIs. Models come from free tiers (Gemini, Groq, OpenRouter free models) or local (Ollama). Open-source libraries only.
2. **No LLM in questions, answers or grading.** Questions are templates. Answers are computed from the scene spec. Grading is deterministic code. No LLM judge.
3. **Strict module separation:**
   - M2 Question Engine decides what to ask. It must NOT compute or see the expected answer.
   - M3 Ground-Truth Engine computes the answer from the scene spec only. It must NOT read the image or any model output.
   - M4 Evaluation Engine grades deterministically. It must NOT generate questions or alter ground truth.
   - Do not import across these boundaries.
4. **Every image passes validation before it is accepted:** config → data → margin rules → render → readability → fidelity check (CV re-extraction). Rejections are stored with a `reject_reason`.
5. **Anti-leakage:** files named by SHA-256, metadata stripped, no answer-revealing titles. Seeds, configs and expected answers are never sent to a model.
6. **Fairness:** identical image, question and prompt template (`p1`) for every model. Temperature 0. Store raw responses unmodified.
7. **API failures are never counted as wrong answers.** Status taxonomy: `completed`, `unparseable`, `refused`, `api_error`.
8. **Statistical honesty:** Wilson 95% CI, McNemar exact + Holm correction, chance baseline, and `n` on every reported metric.
9. **Never edit or remove an audited item without writing to `audit_log`.**
10. **Never invent findings.** Headline findings are written only after frozen data exists, and every number must trace to a file in `results/`.
11. **Reproducibility:** every artifact stores seed, config, generator/renderer/library versions, spec, image hash. Same seed + config + versions ⇒ identical spec.
12. **The pipeline must run headless** (CLI, DB/JSONL) with no frontend and no API server.
13. **Our own dashboard charts must not mislead:** bars start at zero, CIs and `n` shown, API failures reported separately.

## Stack
- Backend: Python 3.11+, Pydantic v2, FastAPI + Uvicorn, SQLAlchemy (Postgres; SQLite fallback via `DATABASE_URL`), Typer CLI, Pytest.
- Rendering: Matplotlib (charts), Pillow (spatial), NumPy. Geometry GT: Shapely. Fidelity: OpenCV.
- Stats: NumPy, SciPy, statsmodels, pandas. Reports: ReportLab.
- Frontend: React + TypeScript (Vite), Tailwind, Recharts, TanStack Query, React Router. TS types generated with `openapi-typescript`.
- Packaging: Docker + `docker-compose`.

## Repo layout
```
backend/vtf/
  core/         schemas (Pydantic), db, config, seeding, logging, plugin registry
  plugins/charts/   generator, renderer, fidelity, questions hook, GT hook
  plugins/spatial/
  questions/    M2 engine
  groundtruth/  M3 engine
  evaluation/   M4 adapters, runner, grading, cache
  analysis/     stats, failure classifier, staircase
  api/          FastAPI routers
  cli.py        Typer CLI
backend/tests/
frontend/
data/  results/  logs/  docs/
```

## Architecture reminders
- Each image family is a **plug-in** implementing the `FamilyPlugin` Protocol (spec §5.1.1). Adding a family must not touch the engine, evaluator, API or dashboard.
- Minimal pairs share a `group_id`; variants change exactly one visual factor and keep identical spec data, question and ground truth.
- Text-twin = same question with the exact data as text and no image. Labels: perception-attributable / reasoning / anomaly.
- Staircase = 2-down/1-up, max 30 trials, stop at 8 reversals, threshold = mean of last 6 reversals, plus logistic-fit cross-check.

## Commands
```
pip install -e backend
pytest -q | tee logs/pytest.txt
vtf generate  --family charts|spatial --n 30 --seed 42 --out data/
vtf validate  --dataset <id>
vtf questions --dataset <id>
vtf evaluate  --dataset <id> --models a,b,c --conditions image,text_twin
vtf staircase --models a,b,c --knobs top2_gap_pct,category_load,containment_margin_px,distance_ratio
vtf analyze   --run <id>
vtf audit     --queue all_fail
vtf export    --run <id> --format csv|json|pdf
uvicorn vtf.api.main:app --reload
docker-compose up
```

## Working style
- One step at a time. After each step, run its "Done when" check and show the result before moving on.
- Add or update a pytest for every non-trivial function (generators, constraints, GT cross-check, grading, stats).
- Keep functions small and typed. No hidden global state; pass seeds explicitly via `derive_seed`.
- Log every pipeline stage as JSONL via `core/logging.py` (`logs/<stage>.jsonl`).
- **Never commit on your own. Only the user commits, manually.** This also covers `git tag` and `git push`. At the end of each phase, or at any commit/tag/push step in `IMPLEMENTATION_STEPS.md`, stop, tell the user it is due, list the changed files and suggest a message. Tick that step only after the user confirms or git shows it is done.
- **If Ollama is needed and unavailable, alert the user specifically.** Never skip it silently, swap in another model or bury it in a log. Say which of these is wrong and what to do:
  - Not installed (`ollama` command not found): install it from https://ollama.com/download, reopen the terminal, then run `ollama pull gemma3:4b`.
  - Server not reachable at `OLLAMA_HOST`: start the Ollama app or run `ollama serve`, and check `OLLAMA_HOST` in `.env`.
  - Model not downloaded (missing from `ollama list`): run `ollama pull <model-id>`, using the id in `MODELS` / `docs/MODEL_REGISTRY.md`.
- If a step is blocked (rate limits, library issue), say so, pick the contingency from the bottom of `IMPLEMENTATION_STEPS.md`, and log it. Do not silently change scope.
- Do not add features outside the spec. Stretch goals only after P0–P2 are green.

## Priorities (if time runs short)
P0 headless pipeline + first eval run → P1 spatial plug-in, FastAPI, core React views, E1–E4 → P2 browsers, filters, audit panel → P3 history, PDF polish, stretch.
Spatial fallback: if not working by noon on 5 Dec, ship only `containment` and `count_shape`.
If free-tier limits bite, cut staircase length (30 → 20) before reducing minimal-pair counts.

## Never
- Never demo live; all demo and video material comes from frozen data.
- Never run generation or evaluation after the freeze.
- Never hard-code API keys; use `.env` (git-ignored) and document keys in `.env.example`.
