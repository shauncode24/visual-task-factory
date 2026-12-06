# Visual Task Factory — Atomic Implementation Steps

Companion to `SPECIFICATIONS.md` (v1.0). The spec wins on any disagreement.
Each step is one action with a **Done when** check. Do them in order; tick the box only when the check passes.
**Git is manual:** only the user commits, tags and pushes. Agents never do; at such steps (including “committed” checks) they stop and ask the user.
**Ollama:** if it is needed but not installed, not running or missing the model, agents alert the user with the exact fix (see `CLAUDE.md`).

**Clock:** submit Sun 6 Dec by ~6 PM (hard deadline 11:59 PM IST).
Tonight's goal is P0 only: charts pipeline + first eval run started. Everything else follows the priority order in spec §15.

Legend: `[P0]` must ship · `[P1]` core story · `[P2]` convenience · `[P3]` nice-to-have

---

## PHASE 0 — Environment and model verification (Fri night, ~45 min)

- [x] **0.1** Create repo `visual-task-factory/` and run `git init`. *Done when:* `git status` works.
- [x] **0.2** Copy `SPECIFICATIONS.md` into the repo root. Commit: "add spec". *Done when:* commit exists.
- [x] **0.3** Create the folder layout from spec §11.1 (`backend/vtf/{core,plugins/charts,plugins/spatial,questions,groundtruth,evaluation,analysis,api}`, `backend/tests`, `data`, `results`, `logs`, `docs`, `frontend`). Add empty `__init__.py` to every Python package. *Done when:* `tree` matches the spec.
- [x] **0.4** Create `.gitignore` (venv, `__pycache__`, `node_modules`, `.env`, `data/*` except `data/samples/`, `*.sqlite`). *Done when:* `.env` is ignored.
- [x] **0.5** Create Python 3.11+ venv; create `backend/pyproject.toml` with deps: `matplotlib pillow numpy shapely opencv-python-headless pydantic>=2 fastapi uvicorn httpx sqlalchemy psycopg[binary] scipy statsmodels pandas typer reportlab pytest python-dotenv`. *Done when:* `pip install -e backend` succeeds.
- [x] **0.6** Run `python -c "import matplotlib, shapely, cv2, pydantic, fastapi, sqlalchemy"`. *Done when:* no error.
- [x] **0.7** Create `.env.example` with `DATABASE_URL=sqlite:///./vtf.sqlite`, `GEMINI_API_KEY=`, `GROQ_API_KEY=`, `OPENROUTER_API_KEY=`, `OLLAMA_HOST=http://localhost:11434`, `MODELS=`. Copy to `.env`. *Done when:* both files exist.
- [x] **0.8** Get a free Gemini API key; put it in `.env`. *Done when:* key stored.
- [x] **0.9** Get a free Groq key; put it in `.env`. *Done when:* key stored.
- [x] **0.10** Get a free OpenRouter key; put it in `.env`. *Done when:* key stored.
- [x] **0.11** (If hardware allows) Install Ollama and pull one small VLM (e.g. a Qwen2.5-VL variant). *Done when:* `ollama run <model>` answers a text prompt.
- [x] **0.12** Write `scripts/probe_models.py`: for each provider, send one tiny test image + "What colour is this square?" and print model id, latency, response, and any rate-limit headers. *Done when:* script runs.
- [x] **0.13** Run the probe against every candidate model. *Done when:* you know which models actually accept images for free right now.
- [x] **0.14** Choose ≥ 3 models from ≥ 2 providers (spec §7). Record exact model ids, date, and observed limits in `docs/MODEL_REGISTRY.md`. *Done when:* file committed.
- [x] **0.15** Write the 3 chosen model ids into `.env` as `MODELS=`. *Done when:* the value is set.

---

## PHASE 1 — Core: config, schemas, seeding, DB [P0] (~1.5 h)

### 1A. Config and seeding
- [x] **1.1** `core/config.py`: load `.env` with python-dotenv; expose `DATABASE_URL`, API keys, `MODELS`, `DATA_DIR`, `RESULTS_DIR`, `LOGS_DIR`. *Done when:* importable and prints values.
- [x] **1.2** `core/seeding.py`: `derive_seed(base_seed, *labels) -> int` using SHA-256 of the inputs (deterministic across runs). *Done when:* same inputs give the same int twice.
- [x] **1.3** `core/seeding.py`: `make_rng(seed) -> np.random.Generator`. *Done when:* same seed gives same first 5 draws.
- [x] **1.4** `core/versions.py`: constants `GENERATOR_VERSION="1.0"`, `RENDERER_VERSION="1.0"`, plus `library_versions()` returning matplotlib/numpy/shapely/pillow/opencv versions. *Done when:* returns a dict.

### 1B. Pydantic schemas (`core/schemas.py`)
- [x] **1.5** Enums: `Family`, `Difficulty`, `QuestionRole`, `AnswerFormat`, `Condition`, `ResponseStatus`, `AuditStatus`, `FailureLabel`. *Done when:* values match spec §5.2/5.4/5.5.
- [x] **1.6** `KnobSpec` model (name, levels list, unit). *Done when:* validates a sample.
- [x] **1.7** `ProfileSpec` model (distribution, characteristics, relationships) per spec §5.1.3. *Done when:* example JSON parses.
- [x] **1.8** `ChartSpec` model: subtype, title, x_label, y_label, categories, series (name → values), axis limits, factors dict. *Done when:* validates a bar example.
- [x] **1.9** `SpatialShape` model (id, shape, colour, cx, cy, size/vertices) and `SpatialSpec` (canvas size, shapes, factors). *Done when:* validates an example.
- [x] **1.10** `SceneSpec = ChartSpec | SpatialSpec` with a `family` discriminator. *Done when:* parsing picks the right class.
- [x] **1.11** `FidelityReport` (passed, per-item errors, tolerance, notes). *Done when:* validates.
- [x] **1.12** `RenderedImage` (path, sha256, width, height). *Done when:* validates.
- [x] **1.13** `QuestionRecord` exactly per spec §5.2.3 (no answer field). *Done when:* a test asserts no `expected_answer` field exists.
- [x] **1.14** `GroundTruthRecord` per spec §5.3.1. *Done when:* validates.
- [x] **1.15** `ResponseRecord` per spec §5.4.6. *Done when:* validates.
- [x] **1.16** `FamilyPlugin` Protocol exactly as spec §5.1.1 in `core/plugin.py`. *Done when:* importable.
- [x] **1.17** Plugin registry: `register_plugin`, `get_plugin(name)`. *Done when:* registering and fetching a dummy works.

### 1C. Database (`core/db.py`)
- [x] **1.18** SQLAlchemy engine/session factory from `DATABASE_URL` (enable `pool_pre_ping=True` and `pool_recycle=300` for Postgres/Neon). *Done when:* opens a SQLite connection.
- [x] **1.19** ORM models for `datasets`, `scenes`, `questions` (columns per spec §8). *Done when:* `create_all` runs.
- [x] **1.20** ORM models for `models`, `eval_runs`, `responses`. *Done when:* tables created.
- [x] **1.21** ORM models for `failures`, `staircase_trials`, `audit_log`. *Done when:* all 9 tables exist.
- [x] **1.22** Add unique index on `responses (eval_run_id, question_id, model_id, condition, attempt_index)`. *Done when:* duplicate insert is rejected.
- [x] **1.23** Add `JSONL` writer helper `core/logging.py`: `log_event(stage, **fields)` appends timestamped line to `logs/<stage>.jsonl`. *Done when:* a call writes a valid JSON line.
- [x] **1.24** Commit: "core schemas, db, seeding".

---

## PHASE 2 — Charts plugin [P0] (~3 h)

### 2A. Data generation (`plugins/charts/generator.py`)
- [x] **2.1** Category vocabulary pools (products, regions, months, departments) as constants. *Done when:* each pool has ≥ 20 items.
- [x] **2.2** `sample_categories(rng, n, pool)` returning n unique labels. *Done when:* no duplicates.
- [x] **2.3** Value samplers: uniform, normal, skewed, clustered, with bounds and non-negativity. *Done when:* unit test confirms ranges.
- [x] **2.4** Characteristic appliers: `near_identical_values`, `one_extreme_value`, `zero_value`, `negative_value`, `outlier`, `duplicate_value`, `tied_max`. Each takes values, returns modified values. *Done when:* each has a checker function returning bool.
- [x] **2.5** Trend generators for line charts: increasing, decreasing, fluctuating, cyclic. *Done when:* checker verifies slope/sign pattern.
- [x] **2.6** Characteristic verification loop: resample until every requested characteristic is verified present (max 50 tries, else raise). *Done when:* test passes for all combos.
- [x] **2.7** Difficulty config table: easy/medium/hard → category counts, gap sizes, series counts (spec §5.1.5). *Done when:* constant defined.
- [x] **2.8** `sample_spec(subtype, difficulty, profile, seed)` for bar. *Done when:* returns valid `ChartSpec`, same seed gives same spec.
- [x] **2.9** Extend `sample_spec` for grouped bar (2–4 series). *Done when:* valid spec.
- [x] **2.10** Extend `sample_spec` for line (one or more series, trend profile). *Done when:* valid spec.
- [x] **2.11** Extend `sample_spec` for pie (positive values, total > 0, 3–8 slices). *Done when:* valid spec.
- [x] **2.12** Knob support: `top2_gap_pct` and `category_load` accepted as overrides in `sample_spec`, and the generated top-2 gap equals the requested % of max exactly. *Done when:* test confirms gap.
- [x] **2.13** Tied-max guard: for argmax scenes the max is unique by ≥ requested gap. *Done when:* test over 200 seeds.

### 2B. Rendering (`plugins/charts/renderer.py`)
- [x] **2.14** Fixed figure size/DPI constants (e.g. 800×600). *Done when:* all renders are identical size.
- [x] **2.15** `render_bar(spec, factors)` with defaults: zero baseline, gridlines on, value labels shown, distinct colours. *Done when:* a PNG saves and looks right.
- [x] **2.16** Factor `value_labels` (shown/hidden). *Done when:* two renders differ only in labels.
- [x] **2.17** Factor `gridlines` (on/off). *Done when:* visible difference only in grid.
- [x] **2.18** Factor `baseline` (zero/truncated, truncated starts at ~min−small margin). *Done when:* y-axis lower bound differs.
- [x] **2.19** Factor `color_similarity` (distinct/similar hues) using two fixed palettes. *Done when:* palettes verified nameable and different.
- [x] **2.20** Factor `degrade` (downscale ×0.5 then JPEG q≈30, then re-save as PNG). *Done when:* output is visibly lower quality, same canvas size.
- [x] **2.21** `render_grouped_bar`. *Done when:* legend present, all factors apply.
- [x] **2.22** `render_line` with markers on vertices. *Done when:* markers visible at data points.
- [x] **2.23** `render_pie` (donut optional) with percentage labels hidden by default. *Done when:* wedges clear.
- [x] **2.24** Save helper: write PNG named by SHA-256, strip metadata (`pil_kwargs`/re-save via Pillow with no info). *Done when:* `exiftool`/PIL shows no text chunks.
- [x] **2.25** Render-readability check: no clipped labels (compare tight bbox vs figure bounds). *Done when:* a deliberately clipped render is flagged.
- [x] **2.26** Rotated x-labels for hard difficulty. *Done when:* applied automatically for ≥ 11 categories.

### 2C. Fidelity check (`plugins/charts/fidelity.py`)
- [x] **2.27** Axis calibration helper: get plot-area pixel bounds and axis limits from matplotlib at render time and store them in the spec's render metadata (not shown to models). *Done when:* returned with the render.
- [x] **2.28** Bar extraction: colour-segment bars with OpenCV, get top pixel per bar. *Done when:* detects N bars on a clean render.
- [x] **2.29** Convert bar heights → values using calibration; compare against spec (tolerance 1.5% of axis span). *Done when:* clean renders pass.
- [x] **2.30** Grouped bar extraction (per-series colour). *Done when:* clean renders pass.
- [x] **2.31** Line extraction: find marker vertices per series colour; map to values. *Done when:* clean renders pass.
- [x] **2.32** Pie extraction: pixel area per colour → proportions; compare ±1.5 pp. *Done when:* clean renders pass.
- [x] **2.33** Fidelity runs on the **clean** variant; for factor variants, verify the spec is identical and (where the factor allows) the extraction still matches. *Done when:* documented behaviour per factor.
- [x] **2.34** Knob resolution check: staircase gap must render ≥ 2 px separation, else reject. *Done when:* a 1% gap on a small axis is flagged or accepted correctly.
- [x] **2.35** Negative test: corrupt a render (shift a bar) and confirm fidelity fails. *Done when:* test passes.

### 2D. Chart validation pipeline
- [x] **2.36** `validate_and_store_scene(...)`: runs spec validation → constraints → render → readability → fidelity → store with `accepted`/`reject_reason` (spec §5.1.6). *Done when:* an accepted and a rejected scene both land in the DB.
- [x] **2.37** Store seed, config, versions, spec, image sha256 on every scene. *Done when:* row has all fields.
- [x] **2.38** Minimal-pair generator: given a base spec, render clean + one variant per applicable factor, sharing `group_id`. *Done when:* a bar scene yields 1 + 5 siblings with identical spec data.
- [x] **2.39** Generate 5 sample scenes per subtype and eyeball them. *Done when:* no visual defects.
- [x] **2.40** (User, manual) Commit: "charts plugin".

---

## PHASE 3 — Questions (M2) and Ground Truth (M3) [P0] (~1.5 h)

### 3A. M2 Question Engine (`questions/`)
- [x] **3.1** Template store: question text with placeholders per type (spec §5.2.1). *Done when:* all chart types present.
- [x] **3.2** `argmax`/`argmin` template builder; options = all categories, shuffled with seeded RNG. *Done when:* option order is not always the same.
- [x] **3.3** `rank_k` builder (k=2 or 3), skipping scenes with ties at that rank. *Done when:* test over seeds.
- [x] **3.4** `read_value` builder. *Done when:* works for bar/line.
- [x] **3.5** `difference` builder. *Done when:* works for bar.
- [x] **3.6** `percent_change` builder (line). *Done when:* works for line.
- [x] **3.7** `count_above` builder with a threshold that avoids values within 3% of threshold. *Done when:* threshold margin test passes.
- [x] **3.8** `trend_period` builder (line), skipping ties. *Done when:* works.
- [x] **3.9** `unanswerable` builder: references a category not in the chart. *Done when:* referenced category truly absent.
- [x] **3.10** `control` builder: 3 bars, gap ≥ 50%, huge labels, labels shown. *Done when:* generated and fidelity-passes.
- [x] **3.11** Stratified assignment: choose one question type per scene to hit target proportions. *Done when:* counts match plan.
- [x] **3.12** Answer position balance for choice questions (correct option index roughly uniform). *Done when:* test shows uniform within tolerance.
- [x] **3.13** Dedupe by canonical hash of (spec, type, referents). *Done when:* duplicate dropped.
- [x] **3.14** Test: M2 output never contains expected answer or answer hash. *Done when:* passes.

### 3B. M3 Ground-Truth Engine (`groundtruth/`)
- [x] **3.15** `compute_answer` for each chart type, using only spec values (NumPy). *Done when:* returns expected answer for each.
- [x] **3.16** Tolerance rule (spec §5.3): exact if labels shown + integer, else `max(half minor tick, 2% axis span)`. *Done when:* unit tests for both branches.
- [x] **3.17** `answer_hash` = SHA-256 of canonical answer JSON. *Done when:* deterministic.
- [x] **3.18** `serialize_for_text` for charts (title, axis labels, categories, values). *Done when:* output matches spec §5.3.1 shape.
- [x] **3.19** Second independent, simpler implementation of each answer function in `tests/reference_answers.py`. *Done when:* written without importing M3 code.
- [x] **3.20** Cross-check test: both implementations agree on 1,000 random specs per answer type. *Done when:* pytest green.
- [x] **3.21** Store question + ground truth rows in DB; keep M2 and M3 in separate functions/modules. *Done when:* rows saved.
- [x] **3.22** Yes/No and balance test (applies later to spatial). *Done when:* scaffolding in place.
- [x] **3.23** (User, manual) Commit: "M2 + M3 charts".

---

## PHASE 4 — Evaluation engine (M4) [P0] (~2 h)

- [x] **4.1** `evaluation/prompts.py`: prompt template `p1` exactly as spec §5.4.3; builder for image and text-twin conditions. *Done when:* text-twin prompt has no image.
- [x] **4.2** `evaluation/encode.py`: image → base64 data URL. *Done when:* round-trips.
- [x] **4.3** Adapter base class `ProviderAdapter.ask(prompt, image_bytes|None) -> RawResult` (raw text, latency, tokens, error). *Done when:* interface defined.
- [x] **4.4** Gemini adapter (temperature 0, fixed max tokens). *Done when:* returns an answer for the test image.
- [x] **4.5** Groq adapter (OpenAI-compatible). *Done when:* returns an answer.
- [x] **4.6** OpenRouter adapter. *Done when:* returns an answer.
- [x] **4.7** Ollama adapter (if installed). If Ollama is not installed, not running or missing the model, report which one and how to fix it. *Done when:* returns an answer, and each of those three cases gives its own clear message.
- [x] **4.8** Retry manager: exponential backoff on 429/5xx/timeout, max 4 attempts; final failure → `api_error`. *Done when:* simulated 429 retries then succeeds/fails correctly.
- [x] **4.9** Per-provider concurrency limit + simple rate limiter (requests/min config). *Done when:* never exceeds config in a test.
- [x] **4.10** Response cache keyed by (model, prompt version, image hash or text, question id, condition, attempt index), stored in DB or on disk. *Done when:* second identical call makes no HTTP request.
- [x] **4.11** Grading step 1: JSON parser + strict fallback extractor (option string, yes/no, first number). *Done when:* edge-case tests pass.
- [x] **4.12** Grading step 2: normalisation (case, whitespace, thousands separators, `%`). *Done when:* tests pass.
- [x] **4.13** Grading step 3: compare by answer format (choice, yes/no, integer, numeric within tolerance, `NOT_ANSWERABLE`). *Done when:* tests pass for each.
- [x] **4.14** Status assignment: `completed`, `unparseable`, `refused` (detect refusal phrases), `api_error`. *Done when:* each reachable in tests.
- [x] **4.15** Runner: async loop over (question × model × condition), writes `ResponseRecord` rows, logs to `logs/evaluate.jsonl`, supports resume (skips cached). *Done when:* killing and restarting does not repeat calls.
- [x] **4.16** Record model id, prompt version, temperature, git commit in `eval_runs`. *Done when:* row populated.
- [x] **4.17** Smoke test: 5 questions × 3 models, image condition. *Done when:* 15 rows stored, no crashes.
- [x] **4.18** (User, manual) Commit: "M4 evaluation engine".

---

## PHASE 5 — Stats and analysis [P0] (~1.5 h)

- [x] **5.1** `analysis/stats.py`: `wilson_ci(k, n)`. *Done when:* matches a known reference (e.g. 8/10 → ≈ [0.49, 0.94]).
- [x] **5.2** `mcnemar_exact(b, c)` with exact binomial p-value. *Done when:* matches a reference value.
- [x] **5.3** Holm correction helper. *Done when:* matches a reference example.
- [x] **5.4** Chance baseline per question: choice = 1/k, yes/no = 0.5, numeric/integer = 0 (documented). *Done when:* function returns per-question chance.
- [x] **5.5** `chance_corrected(acc, chance)`. *Done when:* formula test.
- [x] **5.6** Grouped accuracy function (group by model/family/subtype/type/difficulty/factor/level) returning k, n, accuracy, CI, chance; excludes `api_error`, shows strict vs parsed accuracy. *Done when:* output matches a hand calculation on a toy set.
- [x] **5.7** Failure classifier: `perception`, `reasoning`, `anomaly` using paired image/text-twin results. *Done when:* truth-table test (spec §3.2).
- [x] **5.8** Failure classifier: `adjacent_confusion` (wrong choice == runner-up). *Done when:* test.
- [x] **5.9** Failure classifier: `value_misread` (magnitude and direction). *Done when:* test.
- [x] **5.10** Failure classifier: `hallucination` and `false_abstain`. *Done when:* tests.
- [x] **5.11** Write `failures` rows (primary + secondary labels). *Done when:* rows persisted.
- [x] **5.12** Factor-effect analysis: for each factor × model, pair clean vs variant by `group_id`, compute Δ accuracy, CI (paired bootstrap or Newcombe), McNemar p, Holm-adjusted. *Done when:* runs on smoke data.
- [x] **5.13** Decomposition analysis: share of failures per label per model. *Done when:* runs on smoke data.
- [x] **5.14** Staircase algorithm (spec §6.1) as a pure function with an injected `ask_and_grade` callable. *Done when:* test with a simulated observer that has a known threshold converges within one level.
- [x] **5.15** Logistic psychometric fit (accuracy vs level) and 70% crossing. *Done when:* recovers the threshold of the simulated observer.
- [x] **5.16** "Indistinguishable from chance" label rule for yes/no knobs. *Done when:* unit test.
- [x] **5.17** Unit tests for stats saved in `tests/test_stats.py`. *Done when:* green.
- [x] **5.18** (User, manual) Commit: "analysis".

---

## PHASE 6 — CLI and first eval run [P0] (~1 h) — **finish tonight**

- [x] **6.1** Typer app in `cli.py` with `generate`, `validate`, `questions`, `evaluate`, `staircase`, `analyze`, `audit`, `export` stubs. *Done when:* `vtf --help` lists all.
- [x] **6.2** Implement `vtf generate --family charts --n 30 --seed 42`: creates base scenes + minimal-pair variants (bar/grouped/line) and 20 pies; logs counts and rejections. *Done when:* ≈ 180 + 20 accepted scenes in DB.
- [x] **6.3** Implement `vtf questions --dataset <id>`: builds questions, ground truth, text-twins; includes controls and unanswerable items. *Done when:* question count matches plan.
- [x] **6.4** Run `vtf generate` and `vtf questions` for charts. *Done when:* `logs/generate.jsonl` and `logs/questions.jsonl` populated.
- [ ] **6.5** Eyeball 10 random chart images + their questions. *Done when:* no obvious defects.
- [x] **6.6** Implement `vtf evaluate --dataset --models --conditions`. *Done when:* runs the smoke set.
- [x] **6.7** **Start the full chart image-condition eval in the background** (`nohup` / separate terminal). *Done when:* responses are accumulating. Tonight's deadline.
- [ ] **6.8** Check `logs/evaluate.jsonl` for API failure rate after 10 minutes; adjust concurrency if > 10%. *Done when:* stable.
- [ ] **6.9** (User, manual) Commit and push.

---

## PHASE 7 — Spatial plugin [P1] (Sat morning, ~3 h)

*Fallback (spec §15): if not working by noon, ship only `containment` and `count_shape`.*
**Decided 5 Dec (spec D24): build only `containment` and `count_shape`.** Skip 7.12–7.14 and the `overlap`, `closer_to` and `direction` templates in 7.20; the `distance_ratio` staircase knob goes with them.

### 7A. Generation and rendering
- [x] **7.1** Colour palette constants (10 nameable colours) + adjacent-hue set (red/orange/pink). *Done when:* defined with RGB values.
- [x] **7.2** Shape primitives with Shapely polygons for circle, rectangle, triangle. *Done when:* each yields a valid polygon.
- [x] **7.3** Placement sampler: random non-overlapping placement on 640×640 with min gaps (unless the relation demands overlap). *Done when:* test shows no unintended overlap.
- [x] **7.4** Unique-referent guarantee (colour+shape unique except for counting). *Done when:* test over 500 seeds.
- [x] **7.5** Pillow renderer: white background, solid fill, 2 px dark outline. *Done when:* image saves cleanly.
- [x] **7.6** Factor `distractors` (0 / 8 extra shapes, still unique referents). *Done when:* variant differs only by extras.
- [x] **7.7** Factor `color_similarity` (wide / adjacent hues). *Done when:* palettes apply.
- [x] **7.8** Factor `background_noise` (speckle + faint texture). *Done when:* noise visible but shapes still segmentable.
- [x] **7.9** Factor `degrade`. *Done when:* same as charts.

### 7B. Relation scene builders with margin rules (spec §5.1.4)
- [x] **7.10** Containment yes-case: inner clearance ≥ 8 px. *Done when:* Shapely check passes.
- [x] **7.11** Containment no-case: disjoint or protruding ≥ 8 px (alternate 50/50). *Done when:* Shapely check passes.
- [ ] **7.12** (Skipped, D24) Overlap yes-case: intersection ≥ 5% of smaller area; no-case: gap ≥ 8 px. *Done when:* checks pass.
- [ ] **7.13** (Skipped, D24) Closer-to: relative distance difference ≥ 0.20; accept `distance_ratio` knob override. *Done when:* check passes.
- [ ] **7.14** (Skipped, D24) Direction (left/right/above/below): |Δ| ≥ 24 px, balanced yes/no. *Done when:* check passes.
- [x] **7.15** Counting: 1–15 shapes, each ≥ 70% visible, no occlusion beyond that. *Done when:* check passes.
- [x] **7.16** Knob override `containment_margin_px`. *Done when:* generated clearance equals the level.

### 7C. Spatial fidelity, questions, GT
- [x] **7.17** Segment shapes by fill colour (OpenCV), compute centroids/areas/bboxes. *Done when:* detected count equals spec.
- [x] **7.18** Compare with spec (2 px centroid, 3% area). *Done when:* clean renders pass.
- [x] **7.19** Verify pairwise relations in pixels (overlap, containment). *Done when:* matches Shapely truth.
- [x] **7.20** M2 templates for `containment`, `overlap`, `closer_to`, `direction`, `count_shape`, plus unanswerable ("the purple hexagon") and control. *Done when:* produced for each.
- [x] **7.21** M3 answers via Shapely/counting. *Done when:* returns expected answers.
- [x] **7.22** Second independent reference implementation + 1,000-spec cross-check test. *Done when:* green.
- [x] **7.23** Spatial `serialize_for_text` as JSON object list (shape, colour, centroid, size). *Done when:* output valid JSON.
- [x] **7.24** Yes/No 50/50 balance test per type per difficulty. *Done when:* green.
- [x] **7.25** Run `vtf generate --family spatial --n 30` then `vtf questions`. *Done when:* ≈ 150 scenes + extras accepted.
- [x] **7.26** Eyeball 10 spatial images. *Done when:* no defects.
- [x] **7.27** (User, manual) Commit: "spatial plugin".

---

## PHASE 8 — Remaining eval runs [P0/P1] (Sat midday–afternoon)

- [x] **8.1** Launch spatial image-condition eval in the background. *Done when:* running.
- [x] **8.2** Run text-twin condition on the 80 clean scenes for all models. *Done when:* responses stored.
- [x] **8.3** Run controls + unanswerable set for all models. *Done when:* stored.
- [x] **8.4** Implement `vtf staircase`: generate each trial on the fly via the plugin (validated + fidelity-checked), ask, grade, store `staircase_trials`. *Done when:* a dry run with a fake model converges.
- [x] **8.5** (Gemini and Gemma; Groq not run, daily limit) Run staircase for `top2_gap_pct`, `category_load`, `containment_margin_px`, `distance_ratio`, 30 trials each, all models. *Done when:* all trials stored. If rate limits bite, cut to 20 trials first.
- [x] **8.6** Check API failure rates; re-run only `api_error` items. *Done when:* failure rate < 5% or documented.
- [x] **8.7** Sanity check: control pass rate per model. *Done when:* models failing controls are flagged.

---

## PHASE 9 — Audit [P0]

- [x] **9.1** Implement `vtf audit --queue all_fail`: lists items every model failed plus control failures. *Done when:* list produced.
- [x] **9.2** Review each item: image correct? question unambiguous? answer right? *Done when:* every item has a decision.
- [x] **9.3** Log each decision in `audit_log` (keep/fix/remove, reason, before/after JSON). *Done when:* rows saved.
- [x] **9.4** Apply fixes/removals; re-run only affected questions. *Done when:* DB consistent.
- [x] **9.5** Spot-check 50 random accepted scenes for visual defects; log findings. *Done when:* done.
- [x] **9.6** Write `docs/MANUAL_FIXES.md` from the audit log. *Done when:* every entry has what/why/before/after.
- [x] **9.7** Run `pytest -q | tee logs/pytest.txt`. *Done when:* all green.
- [x] **9.8** Write `results/metrics.json` (images generated/rejected + reasons, fidelity pass rate, calls, API failure rate, latency). *Done when:* file exists.
- [x] **9.10** Export data: `vtf export --run <id> --format csv` and `json` into `results/`. *Done when:* files committed.

---

## PHASE 10 — Analysis and findings [P0] (Sat evening)

- [x] **10.1** `vtf analyze --run <id>`: accuracy tables (E1) with CI, n, chance. *Done when:* table written to `results/`.
- [x] **10.2** E2 factor effects with Holm-corrected p. *Done when:* `results/factor_effects.csv`.
- [x] **10.3** E3 decomposition per model. *Done when:* `results/decomposition.csv`.
- [x] **10.4** E4 thresholds + psychometric fits per knob per model. *Done when:* `results/breakpoints.csv`.
- [x] **10.5** E5 control pass rate and hallucination rate. *Done when:* `results/controls.csv`.
- [x] **10.6** E7 cross-family gap per model. *Done when:* `results/cross_family.csv`.
- [x] **10.7** Monotonic-difficulty sanity check (accuracy falls easy → hard). *Done when:* reported, anomalies noted.
- [x] **10.8** Pick 3–4 headline findings **from the data** (each with number, CI, n). *Done when:* listed.
- [x] **10.9** Write `docs/FINDINGS.md` (headline findings, per-model strengths/weaknesses, perception vs reasoning, thresholds, hallucination, limitations incl. OCR confound). *Done when:* every number traces to a results file.
- [x] **10.10** Export `results/failures.csv`. *Done when:* committed.

---

## PHASE 11 — FastAPI [P1] (Sat evening, ~1.5 h)

- [x] **11.1** App skeleton with CORS and `GET /api/health`. *Done when:* returns 200.
- [x] **11.2** `GET /api/overview`. *Done when:* returns totals + validation pass rate + API-failure rate.
- [x] **11.3** `GET /api/models`. *Done when:* lists models.
- [x] **11.4** `GET /api/results/accuracy?group_by=…` with CI and n. *Done when:* matches CLI numbers.
- [x] **11.5** `GET /api/experiments/factor-effects`. *Done when:* matches `results/`.
- [x] **11.6** `GET /api/experiments/decomposition`. *Done when:* matches.
- [x] **11.7** `GET /api/experiments/breakpoints` (incl. trials for the curve). *Done when:* matches.
- [x] **11.8** `GET /api/failures` (filters) and `GET /api/failures/{response_id}` (image, question, expected vs actual, text-twin result, siblings). *Done when:* detail returns everything.
- [x] **11.9** Static route serving scene images. *Done when:* an image URL loads.
- [x] **11.10** [P2] `GET /api/datasets`, `/api/scenes`, `/api/scenes/{id}`, `/api/questions`. *Done when:* filters work.
- [x] **11.11** [P2] `GET/POST /api/audit`. *Done when:* a decision can be posted.
- [x] **11.12** [P3] `GET/POST /api/eval-runs`, `/api/export/{run}.csv|json`, `/api/reports/{run}.pdf`. *Done when:* downloads work.
- [x] **11.13** Dropped by D31: the frontend is JavaScript, so no API types are generated.
- [x] **11.14** API smoke tests (pytest + TestClient). *Done when:* green.

---

## PHASE 12 — React dashboard [P1 → P2] (Sat night + Sun morning)

- [x] **12.1** Scaffold Vite + React + JS; install Tailwind, Recharts, TanStack Query, React Router. *Done when:* dev server runs.
- [x] **12.2** API client + query hooks. *Done when:* `/api/health` fetched.
- [x] **12.3** App shell: nav, routes, loading/empty/error components. *Done when:* all routes render placeholders.
- [x] **12.4** `MetricCard` (value + CI + n). *Done when:* renders with props. — Covered by the Scores bars and summary line (D33).
- [x] **12.5** Overview view. *Done when:* real data shown. — Results › Scores (D33).
- [x] **12.6** `AccuracyBarChart` (zero baseline, CI whiskers, chance line, consistent model colours). *Done when:* renders. — `BarChart`: zero baseline, CI whiskers, guessing line, model colours.
- [x] **12.7** Model Comparison view with grouping selector. *Done when:* group_by switches data. — Scores breakdown: Overall / Scene type / Difficulty.
- [x] **12.8** `FactorEffectChart` (Δ with error bars, p-values). *Done when:* renders. — `ForestPlot` (Visual factors): Δ with 95% range, Holm p.
- [x] **12.9** `DecompositionStackedBar`. *Done when:* renders. — Perception vs reasoning tab.
- [x] **12.10** `BreakpointCurve` (accuracy vs level + threshold marker). *Done when:* renders. — `LineChart` (Breakpoints): threshold marker, chance line, trials per model.
- [x] **12.11** Experiments view combining 12.8–12.10. *Done when:* three tabs work. — Results tabs (D33).
- [x] **12.12** `FailureTable` + `FailureDetail` + `SceneViewer`. *Done when:* clicking a row shows the image and expected vs actual. — Explore table/grid + Item view (image, expected vs actual, source data, fidelity).
- [x] **12.13** Failure Explorer view with filters. *Done when:* filters apply. — Explore filters.
- [x] **12.14** Click-through: every metric links to underlying records. *Done when:* tested for each view. — Every Results chart opens Explore with exactly its items; counts checked against the API for each tab.
- [x] **12.15** [P2] Global filter bar via context + URL params. *Done when:* shareable URL reproduces view. — Explore filters, run, tab, breakdown and knob are URL params.
- [x] **12.16** [P2] Datasets and Questions browsers. *Done when:* paginated. — Explore, paged (D33).
- [x] **12.17** [P2] `AuditPanel`. *Done when:* can record a decision. — Item view › Review.
- [x] **12.18** [P3] Evaluations and History & Reports views. *Done when:* list + export links. — History: list, export CSV/JSON/PDF, compare.
- [x] **12.19** Integrity pass: no truncated axes, `n` beside every %, API failures separate. *Done when:* checked on every chart. — Checked on every chart, incl. compare table.

---

## PHASE 13 — Packaging, docs, video, submit (Sun)

### 13A. Packaging
- [x] **13.1** Backend `Dockerfile`. *Done when:* image builds.
- [x] **13.2** Frontend `Dockerfile` (build + serve). *Done when:* image builds.
- [x] **13.3** `docker-compose.yml` (postgres + api + web), env from `.env`. *Done when:* `docker-compose up` starts all three.
- [x] **13.4** Seed command to load `results/` into the DB on first start. *Done when:* dashboard shows data after fresh compose.
- [x] **13.5** Verify SQLite fallback via `DATABASE_URL`. *Done when:* runs without Postgres.
- [x] **13.6** [P3] ReportLab PDF report. *Done when:* PDF opens with tables and key charts.

### 13B. Docs
- [x] **13.7** `README.md`: what it is, setup steps, run commands, expected run time, how to reproduce from seeds, results summary. *Done when:* a teammate can follow it. — Docker quick start, local setup, every command, measured run times, seed reproduction, results summary.
- [x] **13.8** `docs/TECHNICAL_EXPLANATION.md`: architecture, design decisions (D1–D12), assumptions, model choices, limitations. *Done when:* written. — Architecture, decisions D1–D33, assumptions, model choices, limitations.
- [ ] **13.9** Copy sample outputs into `data/samples/` (images, questions, ground truth). *Done when:* committed. — 13 samples (`scripts/make_samples.py`): one clean image per scene type, a full minimal pair, control, unanswerable, staircase.
- [x] **13.10** Fresh-clone test on a clean directory/machine: clone → setup → `vtf` pipeline on tiny seed → dashboard. *Done when:* works, README fixed where it didn't. — Clean clone: install, `vtf seed`, `vtf analyze`, `vtf pipeline` with one model, API and dashboard build all work. Found and fixed a row-order dependence in the factor-effect bootstrap; README timings corrected.

### 13C. Video (3–4 min, spec §16.1)
- [ ] **13.11** Write `docs/VIDEO_SCRIPT.md` with the six sections and timings. *Done when:* approx. 3:30 total.
- [ ] **13.12** Prepare demo path: pipeline diagram, a fidelity rejection, an all-fail audit item, one minimal pair, one decomposition, one breakpoint curve, a failure drill-down. *Done when:* every item exists in the data.
- [ ] **13.13** Record screen + voice. *Done when:* one full take.
- [ ] **13.14** Trim, check audio, export. *Done when:* 3–4 min file.

### 13D. Submission
- [ ] **13.15** Walk through spec §19 Definition of Done; tick each item. *Done when:* all ticked or gaps consciously documented.
- [ ] **13.16** (User, manual) Final commit, tag `v1.0-submission`, push. *Done when:* tag on remote.
- [ ] **13.17** Submit on the Hack2skill portal (repo link, video link, docs). *Done when:* confirmation received. **Target 6 PM Sun; hard limit 11:59 PM IST.**

---

## Contingency order (if time runs short, cut in this order)

1. Stretch items and E6 consistency run.
2. P3: History view, PDF polish, Evaluations view.
3. P2: Datasets/Questions browsers, audit panel (keep the CLI audit and `MANUAL_FIXES.md`).
4. Staircase length 30 → 20 trials.
5. Spatial scope → `containment` + `count_shape` only.
6. Never cut: P0 pipeline, fidelity check, ≥ 3 models, E1–E5, audit evidence, findings with CIs, video.
