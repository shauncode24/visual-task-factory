# Technical explanation

This document explains how Visual Task Factory (VTF) is built and why. The full specification is
`SPECIFICATIONS.md`; numbered decisions (D1–D37) refer to its §18 decisions log. Results are in
`docs/FINDINGS.md`.

## 1. The problem and the approach

Benchmarks of vision models usually report one accuracy number on real images. That number
cannot say *why* a model failed: the picture may have been hard to see, the question hard to
reason about, or the item itself wrong. VTF replaces real images with synthetic ones whose
source data is known exactly, so every answer can be checked by code, and every failure can be
attributed by controlled experiments:

| Experiment | Question it answers | How |
|---|---|---|
| E1 Baseline | How accurate is each model, by family, type and difficulty? | Grouped accuracy with Wilson intervals and a chance baseline |
| E2 Minimal pairs | Does one visual factor cause errors? | The same data drawn twice, one factor changed; paired McNemar test, Holm-corrected |
| E3 Text-twin | Is the error in seeing or in reasoning? | The same question with the exact data as text and no image |
| E4 Breakpoints | At what difficulty does a model stop being reliable? | Adaptive 2-down/1-up staircase plus a logistic fit |
| E5 Controls and unanswerable | Is the model sane, and does it invent answers? | Trivially easy items; questions about things not in the image |
| E7 Cross-family | Do chart skills predict spatial skills? | Per-model gap between families |

### Application and why errors matter

**Chosen problem.** Reading quantitative information from business charts (bar, line, pie, grouped
and stacked), plus basic spatial reasoning about shape scenes (is one shape inside another, how
many shapes of a kind). The application is an assistant that answers questions about a report,
dashboard or diagram: "which region sold most?", "by how much did revenue change?", "is the part
inside the boundary?".

**Why errors matter.** A person who asks such an assistant usually does not recheck the chart.
A misread bar, a wrong ranking or a miscounted category flows straight into a decision, and the
answer sounds equally confident when it is wrong. Two error types are worse than the rest:
inventing a number when the chart does not contain the answer, and a failure that only appears
when a chart is drawn a little differently (no printed labels, a truncated axis, compression).
VTF measures both: unanswerable control questions, and minimal pairs that change one visual factor.

**How the synthetic images represent the challenge.** Each chart carries the challenges of real
reports in controlled amounts: bars that differ by a few percent, many categories, pies with close
slices, missing value labels, truncated axes, gridlines, compression, distractor shapes. Because
we generate the data, we know the exact answer and can turn each challenge up or down, which real
screenshots cannot offer. The limit is realism: our charts are clean and synthetic, and line series
are kept in separate bands (see Limitations).

**Why the tasks need the image and are answerable.** Every question is about a value or relation
that exists only in the picture. The fidelity check re-measures the rendered image with computer
vision and rejects any image whose measured data differs from the spec, so the evidence is
verifiably there. Answers are computed from the spec and never from the image or a model.

## 2. Architecture

```
 family plug-in (charts | spatial)
   sample_spec(seed) ─► scene spec (JSON) ─► render ─► validation ─► fidelity check (CV)
                                                                      │ accept / reject + reason
 M2 Question Engine   templates ─► question, options, answer format   │
 M3 Ground-Truth      spec only ─► expected answer, tolerance, text-twin
 M4 Evaluation        identical prompt p1, temperature 0 ─► raw reply ─► deterministic grading
 Analysis             Wilson CI · McNemar + Holm · failure labels · staircase thresholds
                      ─► results/*.csv, metrics.json
 Storage              Postgres or SQLite (SQLAlchemy)  ◄── FastAPI ◄── React dashboard
```

### 2.1 Modules and their boundaries

| Module | Code | Decides | Must not |
|---|---|---|---|
| M1 Generator (plug-ins) | `vtf/plugins/charts`, `vtf/plugins/spatial` | The scene data and its image | Know which question will be asked |
| M2 Question Engine | `vtf/questions` | What to ask | Compute or see the expected answer |
| M3 Ground-Truth Engine | `vtf/groundtruth` | The correct answer, from the spec only | Read the image or any model output |
| M4 Evaluation Engine | `vtf/evaluation` | Whether an answer is correct | Write questions or change ground truth |
| Analysis | `vtf/analysis` | Statistics, failure labels, thresholds | Change any stored item |

M2 and M3 never import each other; a test (`test_module_boundaries`) checks the imports. The
audit (§4) is the only way an item's status changes, and every decision is written to
`audit_log`.

### 2.2 Family plug-ins

Each image family implements one `FamilyPlugin` protocol (`vtf/core/plugin.py`): `sample_spec`,
`render`, `fidelity_check`, `question_templates` (M2 hook), `compute_answer` (M3 hook) and
`serialize_for_text` (text-twin). Optional hooks add constraint checks, control scenes and
staircase knobs. The engine, evaluator, API and dashboard only talk to this protocol, so a new
family is one new folder plus one line in `vtf/plugins/__init__.py`.

- **Charts** (Matplotlib): bar, grouped bar, line and pie charts with business-style data.
  Question types include argmax/argmin, k-th rank, reading a value, differences, percentage
  change, counting values above a threshold and trends.
- **Spatial** (Pillow, with Shapely for exact geometry): containment ("is A completely inside
  B?") and shape counting. The other planned spatial relations were cut to protect the schedule
  (D24).

### 2.3 Generation and validation

Every image passes seven steps before it is accepted (spec §5.1.6): config validation, data
validation (ranges, totals, unique referents), category constraints and margin rules (for
example, the top two bars differ by a minimum gap so "the highest" is never ambiguous), render,
file checks (size, format, readable text, no metadata), the **fidelity check**, then storage.
A rejection is stored with its `reject_reason`.

The **fidelity check** measures the rendered picture with classical computer vision (OpenCV) and
compares it with the source data. It segments bars, line markers, pie wedges or shapes by colour,
converts pixels back to values with the known axis calibration, and requires agreement within
1.5% of the axis span, 1.5 percentage points for pie shares, or 2 px and 3% of area for shapes.
For staircase levels it also requires the knob difference to be at least 2 px on screen;
otherwise the level is below render resolution. A test feeds deliberately corrupted renders to
prove the check rejects them.

### 2.4 Questions, ground truth and grading

- **Questions** are templates filled from the spec. One question per scene is built from the
  clean scene and copied to every minimal-pair sibling, so question and answer are identical
  across a pair (D10). Yes/no answers are balanced 50/50 per type and difficulty, and option
  order is shuffled by seed.
- **Ground truth** is computed from the spec by separate code. A second, independent reference
  implementation in the tests agrees with it on 1,000 random specs per answer type. Numeric
  answers carry a tolerance derived from the axis span, or exact when value labels are shown (D18).
- **Grading** parses the JSON reply (with a strict fallback extractor), normalises case,
  whitespace, separators and `%`, and compares exactly or within tolerance. No LLM judges.
- **Statuses:** `completed`, `unparseable`, `refused`, `api_error`. An `api_error` is never
  counted as a wrong answer; a database constraint enforces that `api_error` rows have no
  correctness value.

### 2.5 Evaluation

All models receive the identical image, question and prompt template (`p1`) at temperature 0.
The prompt asks for JSON and tells the model to answer `NOT_ANSWERABLE` when the image lacks the
information. Seeds, configs and expected answers are never sent; images are named by their
SHA-256 with metadata stripped. Adapters exist for the Gemini API, Groq, OpenRouter, NVIDIA's hosted catalog and Ollama,
with per-provider rate limits, retries with backoff, and a response cache so that repeating a
call never reaches the API again. Raw replies are stored unmodified. Runs are resumable.

### 2.6 Analysis

- **Accuracy:** Wilson 95% intervals, with `n`, the chance rate and a chance-corrected score.
  Strict accuracy counts unparseable and refused answers as wrong; parsed accuracy excludes them.
  Both are stored.
- **Paired comparisons** (minimal pairs, image vs text, model vs model): exact McNemar test, Holm
  correction across the family of tests, and a paired bootstrap interval for the difference.
- **Failure labels** (rule-based, spec §5.5.1): `perception`, `reasoning`, `anomaly`,
  `adjacent_confusion`, `value_misread`, `hallucination`, `false_abstain`, plus the statuses.
  Anything no rule explains is `unattributed` (D25).
- **Staircase** (E4): 2-down/1-up, at most 30 trials, stop at 8 reversals; the threshold is the
  mean of the last 6 reversals, cross-checked by a logistic fit of accuracy against level.
  Thresholds near chance are reported as "indistinguishable from chance". Each bar staircase
  also runs with the value labels hidden (D34), on the same levels and scene data, to test
  whether a model is reading the printed numbers instead of comparing heights.
- **Reliability cards** (D35): per model, each scene type and chart question type is rated from
  the 95% interval of its accuracy: reliable (at least 10 questions and the interval starts at
  70% or higher), unreliable (the interval ends below 60%), mixed, or not rated (fewer than 10
  questions). The card sets these beside the breakpoints, the seeing-or-thinking split and the
  control and unanswerable rates. Fixed rules, no model involved.
- **Hard sets** (D36): `vtf harden` aims a verified set at one model's breakpoints and unreliable
  skills, using only stored results. The set goes through the same validation as every other image.
  The export keeps the model-facing items (`items.jsonl`) apart from the answer key.

All outputs are files in `results/`, rebuilt by `vtf analyze --run all`.

### 2.7 Storage, API and dashboard

- **Database:** SQLAlchemy models for datasets, scenes, questions, models, runs, responses,
  failures, staircase trials and the audit log (spec §8). Postgres in Docker or hosted; SQLite as
  a fallback through `DATABASE_URL`. The pipeline needs no API server.
- **API:** FastAPI (`vtf/api`). It reads stored data, starts pipeline runs as separate processes
  (`vtf pipeline --job …`), and lets them be paused, resumed and stopped. It answers only on local
  host names and refuses state-changing requests from other web origins.
- **Dashboard:** React with hand-drawn SVG charts, four screens (New Run, Results, Explore,
  History) plus an Item view (D33). Every chart opens Explore filtered to exactly the items behind
  its number. The Breakpoints tab can replay a staircase trial by trial, and the Reliability
  cards tab builds a hard set from a model's weak spots. Bars start at zero, every percentage shows its count and 95% range, samples under 20
  are tagged, and failed calls are shown apart.
- **Packaging:** `docker compose up` starts Postgres, the API and the dashboard. On first start
  the API loads `results/db_snapshot/`, a complete copy of the database plus the scene images,
  each checked against its hash (D32).

## 3. Key design decisions

| # | Decision | Why |
|---|---|---|
| D1–D3 | Two families (charts, spatial) with exact ground truth; tables, heatmaps and pattern tasks cut | Depth over breadth; every answer computable by code |
| D4, D11 | Template questions, computed answers, deterministic grading; no LLM anywhere in the loop | Ground truth must be independent of the systems being tested |
| D5 | Minimal pairs, text-twins and staircases as the core | Explanations of failure, not just scores |
| D6 | Dual verification: computed ground truth, CV fidelity check, and a hand audit of every item all models fail | An item can be wrong in its data, its picture or its question; each check catches one |
| D7 | Free tools and free-tier models only | Hackathon constraint |
| D10, D16 | One question per scene, copied to its minimal-pair siblings | A clean paired design: only the picture changes |
| D12 | No precision/recall or cost tracking | Single-answer tasks with free models |
| D18 | Tolerance from the axis span; exact when value labels are shown | Fair to reading a value off an axis, strict when the number is printed |
| D20 | Degraded variants are measured on an undegraded re-render and then compared pixel by pixel | A JPEG-compressed image cannot be measured to 1.5% of the axis |
| D21 | Controls and unanswerable scenes at one third of the base scenes each | Sanity and hallucination checks within the call budget |
| D24, D28 | Spatial scope cut to containment and counting | Schedule; both have exact, unambiguous geometry |
| D26 | Models: Gemini 3.1 Flash-Lite, Groq Qwen 3.8 27B, local Gemma 3 4B | Daily free limits of the first choices could not cover the dataset |
| D29 | Every model sees the same staircase scene at the same knob, level and trial; failed calls are retried and never counted | Comparable thresholds; API failures are not answers |
| D30 | The pipeline can be started, watched and controlled from the dashboard; those runs stay apart from the reported results | The reported numbers cannot change by accident |
| D32 | Seed the Docker database from a full snapshot and ship the images | Re-renders match pixel for pixel but not byte for byte across operating systems |
| D33 | Dashboard follows the design brief: four screens, hand-drawn charts, click-through everywhere | One question per view, and every number leads to its items |
| D34 | Label-free staircases on the same levels and scene data as the labelled ones | Tests whether a model reads the printed numbers; hiding them changed nothing (see the findings) |
| D35 | Reliability cards rated from the 95% interval, with thresholds shown on the page | A small sample cannot earn a strong rating; the thresholds are fixed rules, not judgement |
| D36 | Hard sets from stored results; answers kept in a separate file from what a model may see | Turns a diagnosis into a reproducible set without leaking answers (rule 5) |

## 4. Validation and audit

- **Image checks:** 638 of 638 generated images passed the fidelity check; none was rejected in
  the reported datasets (`results/metrics.json`). Rejection is tested with corrupted renders.
- **Audit:** every item that all models failed, and every control failure, was reviewed (68
  decisions, all "keep", with reasons in `docs/MANUAL_FIXES.md`). Reviews are made with
  `vtf audit` or the Item view, and each is written to `audit_log` with before/after state.
- **Tests:** 381 pytest tests: reproducibility, constraints, independent ground truth, balance,
  fidelity negatives, grading, statistics against reference values, leakage, the API and the
  snapshot round trip (`logs/pytest.txt`).
- **Reproducibility:** every scene stores its seed, config, spec, generator, renderer and library
  versions, and image hash; every run stores model ids, prompt version, temperature, config and
  git commit. With the pinned versions (`backend/constraints.txt`), all 559 stored scenes
  re-render byte-identical from their specs on Windows, where they were made; in the Linux
  container a checked sample re-rendered pixel-identical, with different PNG compression bytes.

## 5. Assumptions

- A model that answers correctly from the exact data as text, but wrongly from the image, failed
  to *perceive*. That includes reading printed numbers (OCR) and layout parsing, not only
  low-level vision.
- Synthetic charts and shapes with controlled difficulty are a fair probe of the same skills on
  real images, while being easier in some respects (clean fonts, no clutter).
- Free-tier model ids stand for fixed models on the date of the run. Providers can change a model
  behind the same id, so the date and raw replies are stored.
- "No" is a defensible answer to a yes/no question about a shape that does not exist, so spatial
  unanswerable questions are not counted as hallucination (see `docs/FINDINGS.md`).

## 6. Model choices

| Model | Provider | Why | What happened |
|---|---|---|---|
| `gemini-3.1-flash-lite` | Google Gemini API, free tier | A capable hosted vision model whose free limits allowed the full set | Full set; 3 of 613 calls failed |
| `gemma3:4b` | Ollama, local | A small local model with no quota, giving a spread of capability | Full set; 0 of 602 calls failed |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA hosted catalog, free key | A large reasoning vision model from a fourth provider | Full set; 0 of 488 stored calls failed; needs a 16,384-token output cap (D37) |
| `qwen/qwen3.8-27b` | Groq, free tier | Another provider | Stopped by its daily token limit after 28 calls (18 answered); shown as partial and not compared |

The first choices, `gemini-3.6-flash` and OpenRouter's free Nemotron model, allowed only 20 and
50 requests a day; details and dates are in `docs/MODEL_REGISTRY.md`.

## 7. Limitations

- **Free-tier models, not frontier ones.** The pipeline is model-agnostic: another model needs one adapter and one key, and every stored result stays comparable (same images, prompt and settings).
- **Three fully evaluated models** (Groq is partial). Nemotron's lead over Gemini is not significant after Holm correction, and its ceiling is not found.
- **Small samples,** particularly per question type (2–18 items), so per-type results are
  indicative. Minimal-pair tests have 20–30 pairs each, too few to detect small effects; none was
  significant after Holm correction.
- **Variants of one scene are not independent;** intervals that pool them are too narrow.
- **Synthetic images.** Line series are kept in separate bands (D17), which makes them easier than
  many real charts.
- **The text-twin confound:** value labels make the image condition partly a reading test. For
  spatial scenes the text-twin needs geometry on coordinates, so the perception/reasoning split is
  only meaningful for charts.
- **Some pie slices are very close,** below the 1.5-point fidelity tolerance.
- **The audit was AI-assisted** and mostly checked one image per scene group.
- **Engineering gaps:** `vtf export --format pdf` is not implemented on the command line (the PDF
  is downloaded from the dashboard or `/api/reports/<run>.pdf`); the dataset list has no screen of
  its own and is available through `/api/datasets`; re-rendered images match pixel for pixel but
  not byte for byte on another operating system, so the Docker image ships the original files.
