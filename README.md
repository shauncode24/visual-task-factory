# Visual Task Factory (VTF)

A controlled-experiment factory for vision AI. VTF generates synthetic images (business charts and
shape scenes) whose correct answers are known exactly, writes questions about them from
templates, checks every image and answer independently, asks free vision models, grades the
answers with fixed code, and explains *why* models fail:

- **Minimal pairs:** the same data drawn twice, changing exactly one visual factor (gridlines,
  value labels, a truncated axis, compression, distractor shapes…).
- **Text-twins:** the same question with the exact data as text and no image, which separates
  errors of *seeing* from errors of *reasoning*.
- **Breakpoint staircases:** an adaptive 2-down/1-up search for the difficulty at which a model
  stops being reliable.

**Why it matters.** People ask AI assistants about reports, dashboards and diagrams and rarely
recheck the answer, so a misread bar or an invented number becomes a decision. VTF tests exactly
that on charts (ranking, differences, percentage change, unanswerable questions) and on shape
scenes (containment, counting), where it can control the difficulty and know the right answer.
See "Application and why errors matter" in `docs/TECHNICAL_EXPLANATION.md`.

No AI writes questions, computes answers or grades. Correct answers and settings are never sent
to a model. Built for the Innodata AI Hackathon, Track 2.

| Document | What it holds |
|---|---|
| [`docs/FINDINGS.md`](docs/FINDINGS.md) | Results, each number traced to a file in `results/` |
| [`docs/TECHNICAL_EXPLANATION.md`](docs/TECHNICAL_EXPLANATION.md) | Architecture, design decisions, assumptions, model choices, limitations |
| [`SPECIFICATIONS.md`](SPECIFICATIONS.md) | The full specification and decisions log (D1–D37) |
| [`docs/MANUAL_FIXES.md`](docs/MANUAL_FIXES.md) | Every audit decision with its reason |
| [`docs/MODEL_REGISTRY.md`](docs/MODEL_REGISTRY.md) | Exact model ids, dates and observed free-tier limits |
| [`data/samples/`](data/samples/README.md) | Sample images with their questions and ground truth |

## Results in brief

From `docs/FINDINGS.md` (data of 5 Dec 2026; 95% intervals; Holm-corrected exact McNemar tests):

- **Three models were fully compared on the same images.** Charts: NVIDIA Nemotron 45/50 = 90%,
  Gemini 3.1 Flash-Lite 40/50 = 80%, local Gemma 3 4B 19/50 = 38%. Shape scenes: 30/30, 24/30,
  14/30. Both hosted models beat Gemma clearly (Holm p ≤ 0.012); Nemotron's lead over Gemini is
  **not** significant after correction (charts p = 0.91, spatial p = 0.16)
  (`accuracy.csv`, `model_comparison.csv`).
- **Gemini's chart errors are mostly errors of seeing:** from the same data as text it scores
  48/50 = 96% against 40/50 = 80% from the image (Holm p = 0.047); 8 of its 10 image failures
  were answered correctly from text (`image_vs_text.csv`).
- **Counting shapes is the weak spot:** Gemini 6/12, Gemma 1/12 on clean counting scenes, against
  18/18 and 13/18 on containment (`accuracy.csv`).
- **Accuracy falls with designed difficulty** for both models and both families
  (`difficulty.csv`).
- **No single visual factor had a significant effect after Holm correction** with 20–30 pairs
  each (`factor_effects.csv`).
- **Hiding the printed value labels did not change the breakpoints:** Gemini still never failed at
  a 1% gap between bars (30/30), and Gemma's thresholds were about the same (8.8% against 8.5%)
  (`breakpoints.csv`).
- All 638 generated images passed the render-fidelity check; 13 of 1,731 stored model calls failed
  and are reported apart, never counted as wrong (`metrics.json`).

Three models finished the full set; Groq's free daily limit stopped a fourth after 28 calls, so it
is not compared.
See the limitations in `docs/FINDINGS.md`.

## Quick start: the dashboard with the stored results (Docker)

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with
Compose v2). No API keys are needed to browse the results.

```
git clone <this repository>
cd visual-task-factory
docker compose up --build
```

Open **http://localhost:8090** (the API and its docs are at http://localhost:8000/docs).

On first start the API loads `results/db_snapshot/` into its own Postgres container: every
dataset, question, answer, failure label, breakpoint trial and audit decision, and the 656 scene
images (each checked against its SHA-256). Later starts keep the data. `docker compose down -v`
deletes it.

Expected time: about 5 minutes to build the first time, then about 30 seconds to start.

If port 8090 or 8000 is taken, set `WEB_PORT` or `API_PORT` in a `.env` file (see
`.env.example`). To start new runs from the dashboard, put API keys in `.env` (below).

## Local setup (pipeline and tests)

Needs Python 3.11 or later (3.12 tested). Node 22 only for the dashboard's dev server.

```
python -m venv .venv
.venv\Scripts\activate            # Windows;  source .venv/bin/activate  on macOS/Linux
pip install -c backend/constraints.txt -e backend
copy .env.example .env            # Windows;  cp .env.example .env  on macOS/Linux
```

`backend/constraints.txt` pins the library versions the stored images were made with. The same
seed, spec and versions give the same pixels.

### Configuration (`.env`)

| Key | Purpose |
|---|---|
| `DATABASE_URL` | Default `sqlite:///./vtf.sqlite` (local file). A `postgresql://…` URL also works |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY` | Free-tier keys, only for the models you call |
| `OLLAMA_HOST` | Local Ollama server, default `http://localhost:11434` |
| `MODELS` | Comma-separated `provider/model-id` list, e.g. `gemini/gemini-3.1-flash-lite,ollama/gemma3:4b` |

For the local model: install Ollama from https://ollama.com/download, then run
`ollama pull gemma3:4b`. VTF says which of "not installed", "server not running" or "model not
downloaded" applies if it is missing.

### Load the stored results locally

```
vtf seed                 # loads results/db_snapshot into an empty database, restores images
uvicorn vtf.api.main:app # API on http://localhost:8000
cd frontend && npm ci && npm run dev    # dashboard on http://localhost:5173
```

## Running the pipeline

Everything runs headless from the command line; the dashboard only reads what the pipeline
stores.

```
vtf generate  --family charts  --n 30 --seed 42     # dataset charts-n30-s42: 210 images
vtf generate  --family spatial --n 30 --seed 42     # dataset spatial-n30-s42: 170 images
vtf validate  --dataset charts-n30-s42              # re-run the fidelity check (report only)
vtf questions --dataset charts-n30-s42              # questions, ground truth, text-twins
vtf evaluate  --dataset charts-n30-s42 --models gemini/gemini-3.1-flash-lite --conditions image,text_twin --run RUN-charts-gemini-1
vtf staircase --models gemini/gemini-3.1-flash-lite,ollama/gemma3:4b --knobs top2_gap_pct,category_load,containment_margin_px
vtf harden    --model ollama/gemma3:4b --run main   # verified hard set aimed at a model's weak spots -> data/hardened/ (no model calls)
vtf analyze   --run all                             # statistics, failure labels -> results/
vtf audit     --queue all_fail                      # items every model failed -> results/audit_queue.csv
vtf export    --run all --format csv                # responses -> results/responses.csv (csv | json)
```

Or run every stage with filters in one command from a settings file. This example makes five
chart images (`n` = 3 base scenes) and asks one model, without visual changes, checks or
text-twins:

```
vtf pipeline --settings run.json
```

```json
{ "families": ["charts"], "models": ["gemini/gemini-3.1-flash-lite"], "n": 3, "seed": 7,
  "factors": [], "include_checks": false, "text_twin": false }
```

The dashboard's **New Run** screen builds the same settings, estimates images, calls and minutes,
and starts, pauses, resumes or stops a run. Runs started this way (`PIPE-…`) are kept apart from
the reported results. The PDF report is a download in **History** (or
`GET /api/reports/<run>.pdf`).

Every evaluation is resumable: re-running the same `--run` skips stored answers, and successful
calls are cached in `data/cache/`, so re-analysis never calls a model again.

### Expected run time

| Step | Time |
|---|---|
| `pip install` | about 3 min |
| Generate and check 210 chart images (`vtf generate --n 30`) | 2–4 min; each image is rendered and re-measured by computer vision |
| Generate and check 170 spatial images | about 2 min |
| `vtf seed` (load the snapshot and images) | about 20 s |
| `vtf analyze --run all` | under 10 s |
| Test suite (`pytest`, 381 tests) | 5–13 min |
| Evaluation, per model and dataset | 15–90 min, set by free-tier rate limits (Gemini about 10 calls/min, Groq 4/min) |
| Staircase, 3 knobs × 30 trials × 2 models | about 2 h 15 min |
| The `run.json` example above (5 chart images, 1 hosted model) | about 15 s |

## Reproducing the results from the seeds

The reported datasets are `charts-n30-s42`, `spatial-n30-s42` and `staircase-s42`, all with seed
42. Each scene's seed is derived from the dataset seed, so the same seed, configuration and
library versions give identical specs, questions, answers and image pixels.

1. Install with the pinned versions (`pip install -c backend/constraints.txt -e backend`).
2. Run the `generate`, `questions`, `evaluate`, `staircase` and `analyze` commands above with
   seed 42 and the models in `docs/MODEL_REGISTRY.md`.
3. Compare `results/` with the committed copy. Model answers can differ, because hosted models
   change behind the same id; the stored raw replies are in `results/responses.csv`.

Without calling any model, `vtf seed` followed by `vtf analyze --run all` rebuilds every file in
`results/` from the stored answers.

## Tests

```
python -m pytest backend -q
```

Covers seed reproducibility, constraint and margin rules, ground truth checked against a second
independent implementation, answer balance, fidelity checks on deliberately corrupted renders,
grading edge cases, the statistics against reference values, no answer leakage in prompts, file
names or image metadata, the API, and the snapshot round trip. The last full run is in
`logs/pytest.txt`.

## Repository layout

```
backend/vtf/   core (schemas, db, config, seeding, snapshot), plugins/charts, plugins/spatial,
               questions (M2), groundtruth (M3), evaluation (M4), analysis, jobs, api, cli.py
backend/tests/ pytest suite
frontend/      React dashboard (Vite)
results/       analysis outputs and the database snapshot (committed)
logs/          JSONL stage logs (committed)
data/          generated images and caches (git-ignored, except data/samples/)
docs/          findings, technical explanation, audit log, model registry
```

## Rules the project keeps

Free tools only · no LLM in questions, answers or grading · strict separation of the question,
ground-truth and grading modules · every image checked before use · identical image, question
and prompt for every model at temperature 0 · API failures never counted as wrong · Wilson
intervals, exact McNemar tests with Holm correction, chance baselines and `n` on every metric.
