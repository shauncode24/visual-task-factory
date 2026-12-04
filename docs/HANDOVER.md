# Handover: state at Sat 5 Dec, 03:00 IST

Phases 0–5 are built, tested and committed (last commit: `analysis`). Phase 6 is mostly done; it was run early so the evaluation could start before the freeze.
**Freeze is today, Sat 5 Dec, 6 PM.** After that, no generation or evaluation runs.

Read `CLAUDE.md` first. The rules there still apply, especially: no LLM in questions, answers or grading; only humans commit; every spec change goes into `SPECIFICATIONS.md` §18 (the next decision number is **D26**).

## 1. Open steps up to Phase 6

| Step | What is missing | How to finish it |
|---|---|---|
| 4.7 | Ollama has never returned a real answer: it is **not installed** on this machine (no `ollama` command, no server on `localhost:11434`). The adapter and its three error messages are written and tested | Install from https://ollama.com/download, reopen the terminal, run `ollama pull gemma3:4b`, then make one call (`vtf evaluate ... --models ollama/gemma3:4b --limit 1 --run RUN-ollama-check`) |
| 6.5 | Eyeball 10 random chart images with their questions | Skipped to save time. 22 pipeline renders were checked visually, and all 210 scenes pass fidelity again (`vtf validate`) |
| 6.8 | API failure rate is far above 10% (Gemini, see §3) | Needs a model decision first |
| 6.9 | Commit and push | `backend/vtf/cli.py`, `IMPLEMENTATION_STEPS.md` and `logs/` are uncommitted |

Phase 6 steps already done: 6.1–6.4, 6.6, 6.7.

## 2. Where the data lives (important)

- `.env` points `DATABASE_URL` at **Neon Postgres**, but the agent's sandbox could not resolve the Neon host. **Every run so far used local SQLite** (`vtf.sqlite` in the repo root), set per command with `$env:DATABASE_URL = 'sqlite:///./vtf.sqlite'` (spec D23).
- `vtf.sqlite`, `data/images/` and `data/cache/` are git-ignored. **The dataset and every response exist only on this laptop.** A teammate on another machine starts with an empty database.
- **Decide on one database now.** Otherwise results end up split between SQLite and Neon. Options:
  1. Keep working on this laptop with SQLite, and load the frozen results into Postgres later (step 13.4).
  2. Switch to Neon. From your own terminal (not the agent sandbox), run `vtf generate --family charts --n 30 --seed 42`, then `vtf questions --dataset charts-n30-s42`. The same seed gives the same specs, but the responses would have to be re-collected, which costs quota.
- The Neon `DATABASE_URL`, including its password, was printed to the terminal once during the agent session. Consider rotating the password if that transcript is shared.

## 3. Evaluation run in progress and model status

Run `RUN-charts-image-1` covers 210 chart questions in the image condition. It is running as a background process on this laptop (`vtf.exe`, pid 2576), with output in `logs/run_charts_image_1.out` and `logs/evaluate.jsonl`.

| Model | Status at 03:00 |
|---|---|
| `groq/qwen/qwen3.8-27b` | Working: 50 of 210 answered. About 1,900 tokens per call against an 8,000-tokens-per-minute free limit, so about 1 call per minute. Roughly 2.5 h to finish |
| `gemini/gemini-3.6-flash` | **Blocked**: the free tier allows **20 requests per day** (HTTP 429, "retry in ~10h40m", so it resets around 13:40 IST). 19 answered; every other call is stored as `api_error` |
| `openrouter/nvidia/nemotron-3.5-super-vl:free` | Works, but the free key allows 50 requests a day, with about 40 left. Not in the full run |
| `ollama/gemma3:4b` | Not installed (see 4.7) |

**The spec needs at least 3 models (§7). Right now only Groq can finish the run.** This choice is for the team. Never swap in a model silently; record it in `docs/MODEL_REGISTRY.md` (change log) and update `MODELS` in `.env`:
- Gemini backups that worked in the Phase 0 probe: `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`. Their daily limits are unknown, so test a few calls first.
- Ollama is local with no quota; it is the most reliable third model.
- OpenRouter can only cover a subset (for example clean scenes and controls).

How resuming and re-running works:
- Re-running the same `vtf evaluate ... --run RUN-charts-image-1` skips everything already stored (including `api_error` rows).
- To retry only the failed items, use `--attempt 1`. The analysis uses the latest attempt per question, model and condition.
- A different model id is a different model: give it its own `--run` id. The analysis can combine run ids.
- Successful calls are cached in `data/cache/responses/`, so repeating a call never hits the API again.
- Per-provider rate limits default to Gemini 10/min, Groq 4/min, OpenRouter 10/min and Ollama unlimited (one at a time). Override with the `VTF_RPM_GEMINI` environment variable (and the same pattern for the others).

## 4. Commands (PowerShell, repo root)

```powershell
.\.venv\Scripts\Activate.ps1                 # Python 3.12 venv; created with: py -3.12 -m venv .venv; pip install -e backend
python -m pytest backend -q                  # 320 tests, about 4 minutes
$env:DATABASE_URL = 'sqlite:///./vtf.sqlite' # only while you stay on SQLite
vtf generate --family charts --n 30 --seed 42      # dataset id: charts-n30-s42
vtf questions --dataset charts-n30-s42
vtf validate --dataset charts-n30-s42
vtf evaluate --dataset charts-n30-s42 --models "groq/qwen/qwen3.8-27b" --conditions image --run RUN-charts-image-1
```

`staircase`, `analyze`, `audit` and `export` are stubs that exit with "not implemented yet" (Phases 8–10).

## 5. What was built, and the design choices that affect later phases

- **Chart dataset `charts-n30-s42`:** 210 scenes, 0 rejected.
  - 30 minimal-pair groups (10 bar, 10 grouped bar, 10 line): **170 images**, not 180, because bar charts get 4 variants (D16).
  - 20 pies, 10 controls, 10 unanswerable scenes (D21).
  - 210 questions with ground truth.
- **One question per scene.** It is built from the clean scene and copied to every sibling in the group, so the question and the answer are identical across a minimal pair. Tolerance can differ between siblings: it is exact when value labels are shown (§5.3, D18).
- **Small per-type samples.** Question types are spread across 50 main groups, so some types are thin (for example `percent_change` 2 groups, `trend_period` 2). Report `n`, and don't claim per-type findings from them.
- **No fidelity rejection to show in the video.** The video plan (13.12) needs one. The pipeline test `test_fidelity_failure_is_rejected_with_reason` shows how to produce a deliberate one.
- **Text-twin is not run yet** (Phase 8.2: `--conditions text_twin`). It is asked only for clean main questions. The perception-vs-reasoning breakdown and the `perception`/`reasoning` failure labels stay empty until it runs.
- **Analysis code is ready** in `backend/vtf/analysis/` and tested, but there is no CLI command yet (`vtf analyze` is step 10.1). Use `load_responses`, `grouped_accuracy`, `factor_effects`, `decomposition`, `write_failures`, `run_staircase` and `fit_psychometric`.
  - The staircase takes an `ask_and_grade(level, trial)` function. For charts, build each trial with `SceneRequest(..., knobs={"top2_gap_pct": level}, role=QuestionRole.STAIRCASE)`. The pipeline then also runs the 2-px resolution check.
  - The logistic fit uses a log scale on the level by default; pass `transform=` for knobs where that does not fit.

## 6. Spatial plug-in (Phase 7)

- **Scope is fixed to `containment` and `count_shape` only (D24).** Skip 7.12–7.14, the other spatial templates in 7.20, and the `distance_ratio` knob.
- Model it on `backend/vtf/plugins/charts/plugin.py`. Besides the `FamilyPlugin` protocol, the CLI and pipeline use these optional hooks:
  - `dataset_plan`, `question_types`, `build_question`, `applicable_factors`
  - `check_constraints`, `readability_issues`, `sample_control_spec`, `knob_check`
  - All are listed in the docstring of `backend/vtf/core/pipeline.py`.
- Register the plug-in in `backend/vtf/plugins/__init__.py` (`load_plugins`).
- Keep the module boundaries: the question module must not import the ground-truth module, and vice versa. `tests/test_charts_questions.py::test_module_boundaries` checks this for charts; extend it to spatial.
- Yes/No answers must be exactly 50/50 per type per difficulty. `questions/engine.py::yes_no_shares` is ready for the test (7.24).
