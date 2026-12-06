# Visual Task Factory — Specification

**Version:** 1.0 · **Date:** 4 Dec 2026 · **Status:** Approved for build
**Event:** Innodata AI Hackathon (Hack2skill) — Track 2, *Visual Task Factory*
**Submission deadline:** 6 Dec 2026, 11:59 PM IST (internal target: 6 PM)
**Finalist timeline:** evaluation 7–14 Dec · mentor connect 15 Dec · Grand Finale (New Delhi) 20 Dec

> This document is the single source of truth for the project. If any other note, chat, or plan disagrees with it, this document wins. Changes are made here first, then logged in §18 (Decisions Log).

---

## 1. What this project is

**Visual Task Factory (VTF)** is a controlled-experiment factory for multimodal AI. It does not just score vision-language models on random images. It:

1. **Generates** synthetic images with fully known ground truth (two image families: business charts and spatial scenes).
2. **Asks** automatically generated questions, with answers computed from the source data, never by an LLM.
3. **Verifies** every image and answer independently before it enters the benchmark.
4. **Evaluates** several freely available vision models.
5. **Explains** failures through controlled experiments: which visual factor causes the failure, whether it is a perception or a reasoning failure, and the exact difficulty at which each model stops being reliable.

**One-line pitch:** *Visual Task Factory doesn't just score models. It runs controlled experiments on them, isolating which visual factors break them, whether the failure is seeing or reasoning, and exactly where they stop being reliable.*

### 1.1 Problem statement (from the hackathon)

> Develop a system that generates visual tasks and verifies how accurately AI understands images. Create a system that generates visual tasks and uses independently verified answers to evaluate AI models. Example: generate a bar chart with known values, ask a model to identify the tallest bar, and automatically verify whether its answer is correct.

### 1.2 Track 2 requirements and how we meet them

| Official requirement | Our implementation |
|---|---|
| Choose your own image family | Two families: **Business charts** (bar, grouped bar, line, pie) and **Spatial scenes** (inside/outside, overlap, relative distance, positioning, counting) |
| Define a visual problem with practical impact | Reliability of AI reading business charts and layouts/diagrams, and *which visual conditions cause it to fail* (see §1.3) |
| Submit pipeline, task outputs, findings | Runnable pipeline, generated dataset, validation logs, and a findings report on model strengths and weaknesses |
| Test logs, execution metrics, failure cases, documented manual fixes | Stage logs, metrics tables, failure explorer, and audit/manual-fix log (§12) |
| Runnable source with setup instructions, sample outputs, technical explanation, walkthrough video | See §16 (Deliverables) |

### 1.3 Practical impact

AI models are increasingly used to read financial charts, business dashboards, UI screenshots, floor plans and warehouse or robot scenes. A wrong reading leads to a wrong decision. Aggregate accuracy hides *why* models fail. VTF gives practitioners (a) a reproducible benchmark generator, (b) causal evidence for which visual conditions to avoid or fix (e.g. truncated axes, clutter, low resolution), and (c) a difficulty threshold per model ("below what gap between bars does this model stop being reliable?").

### 1.4 Judging criteria and how we target them

| Criterion (weight) | What earns it in this project |
|---|---|
| Working Implementation (25%) | Headless pipeline that runs end-to-end from one command; `docker-compose up` for the full stack; pre-saved results |
| Accuracy & Validation (25%) | Ground truth computed from source data; render-fidelity check; balanced answers and chance baselines; controls; audit of every item that all models fail; pytest suite; full logs |
| Meaningful Variation (20%) | Two families, multiple subtypes, question types, three difficulty levels, data characteristic profiles, visual factor variants, difficulty knobs |
| Originality & Engineering (15%) | Minimal-pair causal design; text-twin perception/reasoning decomposition; breakpoint staircase; family plug-in architecture |
| Practical Impact & Clarity (15%) | Clear impact statement, 3–4 headline findings, clean dashboard, clear video |

---

## 2. Scope

### 2.1 In scope

**Family A — Business charts:** bar, grouped bar, line, pie/donut.
**Family B — Spatial scenes:** inside/outside, overlap, relative distance, relative positioning, counting (counting is borrowed from the geometric family).

**Platform:** generator, question engine, ground-truth engine, evaluation engine, analytics API, React dashboard, PDF/CSV/JSON export, evaluation history.

### 2.2 Out of scope (cut, with reason)

| Cut | Reason |
|---|---|
| Tables, complex tables, heatmaps, calendar grids | Extra rendering/GT work for a third and fourth family; depth beats breadth |
| Shape sequences, pattern completion, rotation/symmetry | Pattern rules are ambiguous (several valid answers), which threatens validity; text-twin is less meaningful |
| Scatter, histogram, area charts | Stretch only (§2.3) |
| LLM-written questions or LLM-computed answers | Ground truth must never depend on an LLM; templates are sufficient |
| Precision/recall/F1 | Tasks are single-answer; accuracy with CIs is more appropriate |
| Cost tracking in currency | Free tools only; token counts and latency are still logged |

### 2.3 Stretch goals (only if everything in §17 P0–P2 is green)

- Scatter and histogram chart subtypes.
- Optional LLM paraphrasing of question wording (never of answers; paraphrases re-checked against the template).
- Repeated-run consistency test on a small subset (§8, E6).

### 2.4 Hard constraint

**Only freely available AI tools may be used.** No paid API keys. All models come from free tiers or run locally (§9.3). Open-source libraries only.

---

## 3. Core ideas (the differentiators)

### 3.1 Minimal pairs (causal attribution)

For a base scene, render the **same underlying data** again with exactly one visual factor changed (e.g. y-axis truncated, gridlines removed, value labels hidden, similar colours, low resolution). The question and ground truth are identical, so any accuracy change is caused by that factor. We report the effect size per factor and model with confidence intervals and a paired significance test.

### 3.2 Text-twin (perception vs reasoning)

Every question can also be asked with the exact underlying data given as text (a table for charts, a JSON object list for spatial scenes), with no image. Interpretation:

| Image answer | Text-twin answer | Label |
|---|---|---|
| Correct | Correct | Correct |
| Wrong | Correct | **Perception-attributable failure** |
| Wrong | Wrong | **Reasoning/computation failure** (fails even with exact data) |
| Correct | Wrong | Anomaly (flag for review) |

Limitation (stated openly in the report): "perception-attributable" includes text reading (OCR) and layout parsing, not only low-level vision.

### 3.3 Breakpoint finder (adaptive staircase)

For a chosen difficulty **knob** (e.g. gap between the top two bars as % of the maximum), an adaptive staircase raises or lowers difficulty after each answer and converges on the level where the model is right about 70% of the time. Output: a **threshold per model per knob**, plus a logistic psychometric-curve fit as a cross-check. This is the concrete implementation of "automatically discover weaknesses and generate targeted challenges".

### 3.4 Dual verification and audit loop

- Ground truth computed from source data by code separate from question generation.
- Render-fidelity check: extract values back out of the rendered image with classical computer vision and confirm they match the source data.
- Any item that **every** model fails is a suspect: review by hand, then keep, fix, or remove it, and log the decision.

### 3.5 Controls and abstention

- **Sanity controls:** trivially easy items every competent model should pass. If a model fails them, its other results are flagged.
- **Unanswerable questions** (e.g. asking about a category that does not exist): the correct answer is `NOT_ANSWERABLE`. This measures hallucination.

### 3.6 Family plug-in architecture

One engine; each image family is a plug-in implementing the same interface (§5.1). Adding a family does not touch the engine, evaluator, API or dashboard. This also enables a cross-family finding: do models that read charts well also reason spatially?

### 3.7 Statistical honesty

- Wilson 95% confidence intervals on every accuracy.
- McNemar exact test (with Holm correction across factors) on paired data.
- Chance baseline shown beside every accuracy; chance-corrected score = (acc − chance) / (1 − chance).
- Sample size `n` shown on every metric. Failed API calls never counted as wrong answers.

---

## 4. System architecture

### 4.1 Pipeline

```
                    ┌────────────────────────────────────────────────────┐
                    │                  FAMILY PLUG-INS                   │
                    │      charts (bar, grouped, line, pie)              │
                    │      spatial (inside, overlap, distance, pos, count)│
                    └───────────────────────┬────────────────────────────┘
                                            │ scene spec (JSON, seeded)
   M1 Generator ──► render image + variants ┤
        │                                    │
        ▼                                    ▼
   Validation pipeline ◄── fidelity check (CV re-extraction) ── reject / accept
        │
        ▼
   M2 Question Engine (templates) ──► question + options + answer format
        │
        ▼
   M3 Ground-Truth Engine (independent code) ──► expected answer + tolerance + text-twin
        │
        ▼
   M4 Evaluation Engine (async, cached) ──► responses (image / text-twin) ──► grading
        │
        ▼
   Failure classifier + Stats (CI, McNemar, staircase thresholds)
        │
        ▼
   PostgreSQL ◄──► FastAPI ◄──► React dashboard  ·  CSV/JSON/PDF export
```

### 4.2 Separation of responsibilities (non-negotiable)

| Component | Decides | Must NOT |
|---|---|---|
| M2 Question Engine | *What to ask* | Compute or see the expected answer |
| M3 Ground-Truth Engine | *What the correct answer is*, computed from source data only | Read the image or any model output |
| M4 Evaluation Engine | *Whether the model answered correctly* (deterministic grading) | Generate questions or alter ground truth |
| Audit loop | Whether an item is valid | Change items without logging |

### 4.3 Technology stack

| Layer | Technology |
|---|---|
| Rendering | Matplotlib (charts), Pillow (spatial scenes), NumPy |
| Geometry GT | Shapely |
| Fidelity check | OpenCV (colour segmentation, contours), NumPy |
| Validation / schemas | Pydantic v2 |
| Backend API | FastAPI, Uvicorn |
| Async model calls | asyncio, HTTPX / provider SDKs |
| Database | PostgreSQL via SQLAlchemy (swappable to SQLite through `DATABASE_URL`) |
| Stats | NumPy, SciPy, statsmodels (or custom Wilson/McNemar), pandas |
| CLI | Typer |
| Frontend | React + JavaScript (Vite), Tailwind CSS, Recharts, TanStack Query, React Router |
| Reports | ReportLab (PDF), pandas (CSV/JSON) |
| Testing | Pytest (backend), Vitest optional (frontend) |
| Packaging | Docker + `docker-compose` (one command to run the stack) |

---

## 5. Module specifications

### 5.1 Module 1 — Synthetic Data Generator

#### 5.1.1 Plug-in interface (Python)

Each family implements:

```python
class FamilyPlugin(Protocol):
    name: str                                   # "charts" | "spatial"
    subtypes: list[str]
    factors: dict[str, list[str]]               # factor -> levels, e.g. {"baseline": ["zero","truncated"]}
    knobs: dict[str, KnobSpec]                  # difficulty knobs for the staircase

    def sample_spec(self, subtype, difficulty, profile, seed,
                    knobs: dict[str, float] | None = None) -> SceneSpec: ...  # knob name -> level
    def render(self, spec: SceneSpec, factors: dict[str, str]) -> RenderedImage: ...
    def fidelity_check(self, spec: SceneSpec, image_path) -> FidelityReport: ...
    def question_templates(self, spec: SceneSpec) -> list[QuestionTemplate]: ...   # M2 hook
    def compute_answer(self, spec: SceneSpec, q: QuestionTemplate) -> Answer: ...  # M3 hook
    def serialize_for_text(self, spec: SceneSpec) -> str: ...                      # text-twin
```

#### 5.1.2 Reproducibility

Every scene stores: random seed, generation config, generator version, renderer version, library versions, original structured spec, image SHA-256. Same seed + config + versions ⇒ identical spec (and, with pinned libraries, identical pixels).

#### 5.1.3 Family A — Business charts

**Subtypes and rendering:** bar (`plt.bar`), grouped bar, line (`plt.plot`), pie/donut (`plt.pie`).

**Data generation:** categories from a business-vocabulary pool (products, regions, months, departments); values from configurable distributions (uniform, normal, skewed, clustered). Value ranges bounded; non-negative unless a negative-value profile is selected; pie totals > 0.

**Data characteristic profiles** (controlled, validated after generation):

| Group | Characteristics |
|---|---|
| Value variations | near-identical values, one extreme value, zero value, negative value |
| Trends | increasing, decreasing, fluctuating, cyclic |
| Distribution | uniform, normal, skewed, clustered |
| Anomalies | outlier, duplicate value, tied maximum (only for questions that handle ties) |
| Relationships | percentage difference, ratio, cumulative |

Example profile:

```json
{ "distribution": "normal",
  "characteristics": ["near_identical_values", "one_extreme_value"],
  "relationships": ["percentage_difference"] }
```

Generation loop: select characteristics → sample data → apply controlled variation → **verify every requested characteristic is actually present** → store data and characteristic metadata.

**Visual factors (minimal-pair factors) for charts:**

| Factor | Levels | Applies to |
|---|---|---|
| `value_labels` | shown / hidden | bar, grouped bar, line |
| `gridlines` | on / off | bar, grouped bar, line |
| `baseline` | zero / truncated | bar, grouped bar, line |
| `color_similarity` | distinct / similar hues | grouped bar, line |
| `degrade` | none / downscale + JPEG compression | all |

Factor experiments (E2) use bar, grouped bar and line scenes only, so that all factors apply to every base scene. Pie appears in the baseline (E1), controls, and `degrade`.

#### 5.1.4 Family B — Spatial scenes

Canvas 640 × 640 px, white background. Shapes: circle, rectangle, triangle, drawn with a solid fill from a **nameable colour palette** (red, orange, pink, blue, cyan, purple, green, yellow, brown, grey) and a 2 px dark outline. Referents are named by colour + shape ("the red circle"). The generator guarantees each referent is unique in the scene (no two shapes share the same colour + shape unless the question is a counting question).

**Relation definitions (exact):**

| Relation | Question form | Truth rule | Margin rule (normal difficulty) |
|---|---|---|---|
| Inside/outside | "Is the A completely inside the B?" | Shapely `B.contains(A)` | Yes-case: boundary clearance ≥ 8 px. No-case: either disjoint, or protruding by ≥ 8 px |
| Overlap | "Do the A and the B overlap?" | Intersection area > 0 | Yes-case: intersection ≥ 5% of smaller shape's area. No-case: gap ≥ 8 px |
| Relative distance | "Which is closer to the C: the A or the B?" | Euclidean centroid distance | Relative difference \|dA − dB\| / max(dA, dB) ≥ 0.20 |
| Positioning | "Is the A to the left of the B?" (also right/above/below) | Centroid comparison | \|Δx\| or \|Δy\| ≥ 24 px |
| Counting | "How many circles are in the image?" | Count from scene spec | Every counted shape ≥ 70% visible; count range 1–15 |

**Spatial factors:**

| Factor | Levels |
|---|---|
| `distractors` | 0 extra shapes / 8 extra shapes |
| `color_similarity` | widely separated hues / adjacent hues (e.g. red, orange, pink) — all still nameable |
| `background_noise` | clean / speckle noise + faint texture |
| `degrade` | none / downscale + JPEG compression |

#### 5.1.5 Difficulty levels (data and visual defined separately)

| Level | Data complexity | Visual complexity |
|---|---|---|
| Easy | 4–6 categories / 3–4 shapes, obvious relationships, large margins | Clear labels, simple layout |
| Medium | 7–10 categories / 5–7 shapes, close values, some clutter | Denser layout, similar colours |
| Hard | 11–16 categories or multi-series, outliers, small margins | Dense info, rotated labels, controlled degradation |

Difficulty must be intentional. A missing axis label from a rendering bug is an **accidental defect** and is rejected, never counted as difficulty.

#### 5.1.6 Generation validation pipeline

Every artifact must pass all steps before it is stored as accepted:

1. Validate generation config (Pydantic).
2. Validate structured data (ranges, consistency, totals, uniqueness of referents).
3. Check category-specific constraints and margin rules.
4. Render the image.
5. Validate dimensions, format, readability (text within bounds, no clipped labels), no metadata leakage.
6. **Fidelity check** (below).
7. Store with full metadata. Rejections are stored with a `reject_reason` and counted in the validation report.

#### 5.1.7 Render-fidelity check (CV re-extraction)

| Subtype | Check |
|---|---|
| Bar / grouped bar | Detect bar rectangles by colour segmentation; convert pixel heights to values using axis calibration (known axis limits and plot-area pixel bounds); compare to source values within tolerance (≤ 1.5% of axis span) |
| Line | Locate marker/line vertices per series; map pixels to values with axis calibration; compare within tolerance |
| Pie | Measure wedge pixel areas per colour; convert to proportions; compare to source within ±1.5 percentage points |
| Spatial | Segment each shape by fill colour; compute centroids, areas, bounding boxes; compare with spec within 2 px / 3% area; confirm pairwise relations (overlap, containment) hold in pixels |

For staircase levels, additionally confirm the knob difference is rendered with ≥ 2 px of separation; otherwise the level is below render resolution and is rejected.

#### 5.1.8 Anti-leakage rules

- No answer-revealing titles or filenames; files named by hash.
- Strip PNG/EXIF metadata.
- Seeds, configs and expected answers are never sent to a model.

### 5.2 Module 2 — Question Engine

Template + rule based. No LLM is used to create questions or answers in the baseline scope.

#### 5.2.1 Question types

| Type | Family | Example | Answer format |
|---|---|---|---|
| `argmax` / `argmin` | Chart | Which product has the highest sales? | Choice |
| `rank_k` | Chart | Which region has the second-highest value? | Choice |
| `read_value` | Chart | What is the value for March? | Number + tolerance |
| `difference` | Chart | By how much does A exceed B? | Number + tolerance |
| `percent_change` | Chart (line) | Percentage change from Jan to Mar? | Number + tolerance |
| `count_above` | Chart | How many categories are above 100? | Integer |
| `trend_period` | Chart (line) | In which period was the largest decline? | Choice |
| `containment` | Spatial | Is the A completely inside the B? | Yes/No |
| `overlap` | Spatial | Do the A and B overlap? | Yes/No |
| `closer_to` | Spatial | Which is closer to C: A or B? | Choice (2) |
| `direction` | Spatial | Is the A left of the B? | Yes/No |
| `count_shape` | Spatial | How many circles? | Integer |
| `unanswerable` | Both | Value for a category that does not exist | `NOT_ANSWERABLE` |
| `control` | Both | Trivially easy (e.g. 3 bars with huge gaps) | As above |

#### 5.2.2 Rules

- One question per scene variant (keeps paired designs clean). Question types are **stratified** across scenes.
- Each question is answerable from the image alone (no hidden-metadata dependence), except `unanswerable`.
- Categorical questions list their options explicitly in the prompt; every option exists in the image.
- **Yes/No balance:** exactly 50% yes / 50% no per type per difficulty (enforced by generation, checked by a test). Choice questions: correct option position randomised and balanced.
- Deduplicate by a canonical hash of (spec, question type, referents).
- Wording is unambiguous and objective; ties are excluded for questions that cannot handle them.
- Output of M2 never contains the expected answer.

#### 5.2.3 Question record

```json
{
  "question_id": "Q-000123",
  "scene_id": "S-000045",
  "family": "charts",
  "subtype": "bar",
  "question_type": "argmax",
  "difficulty": "medium",
  "question": "Which product has the highest sales?",
  "answer_format": "choice",
  "options": ["Product A", "Product B", "Product C", "Product D"],
  "role": "main"
}
```

`role` ∈ `main | control | unanswerable | staircase`.

### 5.3 Module 3 — Ground-Truth Engine

- Computes the expected answer **only** from the scene spec, using code independent of M2 and the renderer.
- Chart answers: NumPy over the spec values. Spatial answers: Shapely geometry.
- Produces: `expected_answer`, `tolerance`, and a deterministic `answer_hash`.
- **Tolerance rule for numeric answers:** exact match when value labels are shown and the value is an integer; otherwise `max(half a minor tick, 2% of axis span)`. The tolerance is stored with the question.
- Produces the **text-twin** serialisation (via `serialize_for_text`): a table for charts (title, axis labels, categories, values); a JSON object list for spatial (shape, colour, centroid, size).
- Cross-checks: a second, simpler implementation of each answer function runs in tests (pytest) to confirm both agree on 1,000 random specs.

#### 5.3.1 Ground-truth record

```json
{
  "question_id": "Q-000123",
  "expected_answer": "Product D",
  "tolerance": null,
  "answer_hash": "9f2c…",
  "text_twin": "Chart: Quarterly sales by product\nProduct A: 120\nProduct B: 250\nProduct C: 180\nProduct D: 310"
}
```

### 5.4 Module 4 — Model Evaluation Engine

#### 5.4.1 Provider adapters

A common interface; adapters for each provider. All models must be **free to use** (§9.3). Adding a model requires only a new adapter and a row in `models`.

| Component | Responsibility |
|---|---|
| Provider adapters | Provider-specific API format |
| Request builder | Image encoding + prompt assembly |
| Response handler | Store raw response exactly as received |
| Retry manager | Exponential backoff on 429/5xx/timeouts; max 4 attempts |
| Execution manager | Concurrency limits per provider, rate-limit aware queue |
| Cache | Key = (model, prompt version, image hash or text, question id, condition, attempt index); avoids duplicate calls |

#### 5.4.2 Fairness rules

- Every model receives the identical image, identical question, identical prompt template.
- Temperature 0 (or lowest allowed); fixed max tokens.
- Model id and version, prompt version, config recorded for every run.
- Raw responses stored unmodified.

#### 5.4.3 Prompt template (version `p1`)

```
You are answering a question about an image. Use only what is visible in the image.
Question: {question}
{options_line}
Rules:
- If the image does not contain the information needed, answer exactly NOT_ANSWERABLE.
- Respond with JSON only, no other text: {"answer": <value>}
- For choices, answer with the exact option text. For yes/no, answer "yes" or "no". For numbers, answer with a number only.
```

The text-twin prompt is identical but replaces the image with: "Here is the underlying data:\n{text_twin}" (no image sent).

#### 5.4.4 Grading (deterministic, no LLM judge)

1. Parse the JSON; on failure, apply a strict fallback extractor (first valid option string, yes/no, or first number).
2. Normalise (case, whitespace, thousands separators, `%`).
3. Compare: choice → exact option; yes/no → exact; integer → exact; numeric → within stored tolerance; `NOT_ANSWERABLE` → exact.

#### 5.4.5 Status taxonomy

| Status | Meaning | In accuracy? |
|---|---|---|
| `completed` | Valid response | Yes |
| `unparseable` | Response received but no answer extractable | Reported separately; counted incorrect in *strict* accuracy, excluded in *parsed* accuracy; both shown |
| `refused` | Model declined | Same as unparseable |
| `api_error` | Network/quota/server failure after retries | **No** (never counted as wrong) |

#### 5.4.6 Result record

```json
{
  "response_id": "R-009812",
  "eval_run_id": "RUN-003",
  "question_id": "Q-000123",
  "model": "provider/model-id",
  "condition": "image",
  "raw_response": "{\"answer\": \"Product C\"}",
  "parsed_answer": "Product C",
  "expected_answer": "Product D",
  "is_correct": false,
  "status": "completed",
  "latency_ms": 1250,
  "tokens": { "input": 500, "output": 20 }
}
```

### 5.5 Module 5 — Analytics (API + Dashboard)

#### 5.5.1 Failure classification (automatic, rule-based)

| Label | Rule |
|---|---|
| `perception` | Image wrong, text-twin correct |
| `reasoning` | Image wrong, text-twin wrong |
| `anomaly` | Image correct, text-twin wrong |
| `adjacent_confusion` | Wrong choice equals the runner-up (e.g. second-highest bar) |
| `value_misread` | Numeric error magnitude and direction (over/under) recorded |
| `hallucination` | Gave a concrete answer to an `unanswerable` question |
| `false_abstain` | Answered `NOT_ANSWERABLE` for an answerable question |
| `unparseable` / `refused` / `api_error` | From status taxonomy |

A response can carry a primary label and secondary labels. The labels are computed by code; no LLM is involved.

#### 5.5.2 Dashboard views

| View | Content |
|---|---|
| **Overview** | Totals (images, questions, evaluations, models), accuracy with CI, validation pass rate, API-failure rate |
| **Datasets** | Browse scenes with image, spec, factor/level, fidelity report |
| **Questions** | Question list with type, difficulty, expected answer, tolerance, audit status |
| **Evaluations** | Configure and run evaluations; run status; logs |
| **Model Comparison** | Accuracy by model × family × question type × difficulty, each with CI and n; chance baseline |
| **Experiments** | (1) Factor effects: Δ accuracy per factor per model with CI and p-value. (2) Perception vs reasoning decomposition per model. (3) Breakpoint curves and thresholds per knob per model |
| **Failure Explorer** | Filterable list; detail shows image, question, expected vs actual, status, failure label, text-twin result, sibling variants |
| **History & Reports** | Past runs; compare runs; export PDF/CSV/JSON |

#### 5.5.3 Filters

Model · family · subtype · question type · difficulty · factor and level · data characteristic · evaluation run/date · status.

#### 5.5.4 Dashboard integrity rules

- Show only completed, valid results by default; API failures shown separately.
- Show `n` beside every percentage; show confidence intervals.
- Every metric clicks through to its underlying records.
- **Our own charts must not mislead:** bar charts start at zero; no truncated axes unless clearly labelled; consistent colours per model.
- Preserve history; never overwrite old runs.

---

## 6. Experiments

| ID | Experiment | Purpose | Output |
|---|---|---|---|
| **E1** | Baseline | Accuracy per model × family × subtype × question type × difficulty | Model comparison table |
| **E2** | Minimal pairs | Effect of each visual factor | Δ accuracy with CI and McNemar p (Holm-corrected) per factor and model |
| **E3** | Text-twin decomposition | Perception vs reasoning | Share of failures per category per model |
| **E4** | Breakpoint staircase | Reliability threshold | Threshold per model per knob + psychometric curve |
| **E5** | Controls and unanswerable | Sanity and hallucination | Control pass rate; hallucination rate |
| **E6** (stretch) | Consistency | Same item, repeated runs | Agreement rate across 3 repeats on a subset |
| **E7** | Cross-family comparison | Do chart skills predict spatial skills? | Per-model family gap |

### 6.1 Staircase specification (E4)

Rule: **2-down / 1-up** transformed staircase (converges near 70.7% correct).

```
levels = ordered list from easiest to hardest for the knob
idx = 0; correct_streak = 0; last_direction = None; reversals = []
for trial in 1..max_trials (30):
    q = generate_question(knob_level=levels[idx], seed=derive(seed, trial))   # validated + fidelity checked
    correct = ask_and_grade(model, q)
    if correct:
        correct_streak += 1
        if correct_streak == 2:
            move harder (idx += 1); correct_streak = 0
            if last_direction == "easier": reversals.append(levels[idx])
            last_direction = "harder"
    else:
        move easier (idx -= 1, floor 0); correct_streak = 0
        if last_direction == "harder": reversals.append(levels[idx])
        last_direction = "easier"
    stop early if len(reversals) >= 8
threshold = mean(reversals[-6:])
```

Cross-check: fit a logistic curve (accuracy vs level) on all trials and report the level at ~70% accuracy. Trials are stored in `staircase_trials`.

### 6.2 Knobs

| Knob | Family | Question | Levels (easy → hard) |
|---|---|---|---|
| `top2_gap_pct` | Charts | Bar `argmax`, 6 bars | 50, 35, 25, 18, 12, 8, 5, 3, 2, 1 (% of max) |
| `category_load` | Charts | Bar `argmax`, fixed 15% gap | 4, 6, 8, 10, 12, 14, 16, 20 bars |
| `containment_margin_px` | Spatial | `containment` (balanced) | 40, 30, 20, 14, 10, 7, 5, 3 px |
| `distance_ratio` | Spatial | `closer_to` | 0.50, 0.35, 0.25, 0.18, 0.12, 0.08, 0.05 |
| `top2_gap_pct_nolabels` | Charts | as `top2_gap_pct` | same levels and scene data, value labels hidden (D34) |
| `category_load_nolabels` | Charts | as `category_load` | same levels and scene data, value labels hidden (D34) |

For yes/no knobs, report against the 50% chance baseline; thresholds near chance are labelled "indistinguishable from chance".

### 6.3 Sample sizes and call budget (per model)

| Block | Scenes | Calls |
|---|---|---|
| Charts E1+E2: 30 base scenes × (1 clean + 5 factor variants) | 180 images | 180 |
| Spatial E1+E2: 30 base scenes × (1 clean + 4 factor variants) | 150 images | 150 |
| Pie baseline (E1) | 20 images | 20 |
| Text-twin (clean scenes: 30 + 30 + 20) | 80 | 80 (text only) |
| Staircase: 4 knobs × 30 trials | 120 | 120 |
| Controls + unanswerable | 40 | 40 |
| **Total per model** | | **≈ 590** |

If free-tier limits bite, cut staircase length (30 → 20 trials) **before** reducing minimal-pair counts. Run on at least 3 models.

### 6.4 Findings report (what the final write-up must contain)

- 3–4 **headline findings**, each backed by a number with CI and n (e.g. "factor X reduces accuracy of model Y by N points (95% CI …, p …)"). No finding may be written before the data exists.
- Per-model strengths and weaknesses; perception vs reasoning split; breakpoint thresholds.
- Hallucination/abstention results.
- Limitations (free-tier models, sample sizes, synthetic-to-real gap, OCR confound in text-twin).

---

## 7. Free model plan

> Availability and limits change. **First task on 4 Dec:** verify what is currently available and free, record the exact model id and date used for every run.

| Provider route | Notes |
|---|---|
| Google Gemini API (free tier) | Vision-capable Flash-class models; daily and per-minute caps |
| Groq (free tier) | Open vision-language models (e.g. Llama vision variants) via OpenAI-compatible API |
| OpenRouter (free-tagged models) | Several free vision models; variable availability |
| Ollama (local) | e.g. Qwen2.5-VL or another small VLM; depends on laptop GPU/RAM |

Requirements: ≥ 3 models, ≥ 2 distinct providers, at least one small/local model if hardware allows (gives a spread of capability). Start evaluation runs as early as possible; rate limits are the main schedule risk. Cache everything. Pre-save final results for demo and submission.

---

## 8. Data model (PostgreSQL)

| Table | Key columns |
|---|---|
| `datasets` | id, name, version, seed, config_json, generator_version, created_at |
| `scenes` | id, dataset_id, family, subtype, seed, difficulty, config_json, generator_version, renderer_version, library_versions_json, spec_json, characteristics_json, group_id (links minimal-pair siblings), factor_name, factor_level, image_path, image_sha256, fidelity_status, fidelity_report_json, accepted, reject_reason |
| `questions` | id, scene_id, question_type, difficulty, question_text, answer_format, options_json, expected_answer_json, tolerance, answer_hash, text_twin, role, audit_status |
| `models` | id, provider, model_id, version_note, is_free, config_json |
| `eval_runs` | id, dataset_id, name, prompt_version, config_json, git_commit, started_at, finished_at, status |
| `responses` | id, eval_run_id, question_id, model_id, condition (`image`/`text_twin`), attempt_index, raw_response, parsed_answer, status, is_correct, latency_ms, input_tokens, output_tokens, error_message, created_at |
| `failures` | response_id, primary_label, secondary_labels, details_json |
| `staircase_trials` | id, eval_run_id, model_id, knob, trial_index, level, question_id, response_id, correct |
| `audit_log` | id, item_type, item_id, reviewer, decision (`keep`/`fix`/`remove`), reason, before_json, after_json, created_at |

`group_id` is the key to paired analysis: all variants of one base scene share it.

`questions.audit_status` is `unreviewed` until audited, then the latest decision (`keep`/`fix`/`remove`). `responses.model_id` references `models.id`.

---

## 9. Backend API (FastAPI)

OpenAPI schema is auto-generated. Pydantic models are shared across pipeline and API.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Health (API and database) |
| `GET /api/overview?run=` | Totals, validation pass rate, API-failure rate |
| `GET /api/models` | Each configured model: ready, rate-limited, not installed, not downloaded, server down or key missing, with the fix. Keys are never returned |
| `GET /api/pipeline/options` | Everything the New Run form offers: families, types, difficulties, visual changes, breakpoint knobs, presets, stages |
| `POST /api/pipeline/estimate` | Images, model calls, rough time and quota warnings for a set of settings; starts nothing |
| `GET/POST /api/eval-runs` | History; start a pipeline run with filters |
| `GET /api/eval-runs/{id}` | Settings, stage-by-stage progress, newest images and answers, plain-language problems |
| `GET /api/eval-runs/{id}/log` | The worker log |
| `POST /api/eval-runs/{id}/pause`, `resume`, `stop`, `retry-failed` | Control a run |
| `GET /api/eval-runs/compare?a=&b=` | Two runs side by side |
| `GET /api/results/summary?run=` | The results page in order, each question with a templated one-sentence answer |
| `GET /api/results/accuracy?run=&group_by=` | Grouped accuracy with CI and n |
| `GET /api/experiments/factor-effects`, `decomposition`, `breakpoints`, `controls` | E2, E3, E4 (with every trial), E5 |
| `GET /api/explore` | Image grid with filters (model, outcome, type, difficulty, visual change, needs review) |
| `GET /api/items/{question_id}` | One item with its full history: settings and seed, source data, image checks, computed answer, exact prompt, raw replies, grading, changed versions |
| `GET /api/images/{sha256}.png` | Scene image |
| `GET /api/datasets`, `GET /api/scenes`, `GET /api/scenes/{id}`, `GET /api/questions` | Browse stored data |
| `GET /api/failures`, `GET /api/failures/{response_id}` | Failure explorer |
| `GET /api/audit`, `POST /api/audit` | Review queue and keep / fix / remove decisions |
| `GET /api/export/{run_id}.csv` / `.json` | Data export |
| `GET /api/reports/{run_id}.pdf` | ReportLab PDF |

### 9.1 Runs started from the API or CLI

- `vtf pipeline` runs the stages headless: create images, check images, write questions and answers, ask the models (graded as answers arrive), find breakpoints (optional), analyse. The API only starts this command as a separate process.
- Each run has its own id (`PIPE-…`) and writes to `data/jobs/<id>/`. It never overwrites an earlier run or `results/`.
- `vtf analyze --run all` leaves `PIPE-` runs and the datasets they created out, so the reported findings do not change when someone starts a new run.
- Pause and stop end the worker; stored images and answers are kept, so resume continues from there. One run at a time.
- Filters: families, scene and chart types, question types, difficulty, visual changes, number of scenes, seed, control and unanswerable questions, text-only comparison, breakpoint finder, and which stages to run.
- The API listens on localhost only. State-changing requests from other web origins are refused.

---

## 10. Frontend (React + JavaScript)

- Vite, TanStack Query, React Router; charts are hand-drawn SVG with plain CSS (D33). Screens follow `docs/FRONTEND_DESIGN_PROMPT.md` (D33).
- Global filter bar (§5.5.3) in a shared context; URL query params keep filtered views shareable.
- Components: `MetricCard` (value + CI + n), `AccuracyBarChart`, `FactorEffectChart` (Δ with error bars), `DecompositionStackedBar`, `BreakpointCurve`, `FailureTable`, `FailureDetail`, `SceneViewer` (image + spec + fidelity), `AuditPanel`.
- Loading, empty and error states on every view.
- Dashboard integrity rules in §5.5.4 apply.

---

## 11. Repository, setup and CLI

### 11.1 Layout

```
visual-task-factory/
├─ README.md                  # setup, run, results summary
├─ SPECIFICATIONS.md          # this file
├─ docker-compose.yml         # postgres + api + web
├─ .env.example               # DATABASE_URL, API keys (free tiers), model list
├─ backend/
│  ├─ vtf/
│  │  ├─ core/                # schemas (Pydantic), db, config, seeding
│  │  ├─ plugins/charts/      # generator, renderer, fidelity, questions, GT
│  │  ├─ plugins/spatial/
│  │  ├─ questions/           # M2 engine
│  │  ├─ groundtruth/         # M3 engine
│  │  ├─ evaluation/          # M4 adapters, runner, grading, cache
│  │  ├─ analysis/            # stats, failure classifier, staircase
│  │  ├─ api/                 # FastAPI routers
│  │  └─ cli.py               # Typer CLI
│  └─ tests/
├─ frontend/                  # Vite + React + JS
├─ data/                      # generated scenes (git-ignored except samples/)
├─ results/                   # result exports (committed)
├─ logs/                      # per-stage logs (committed for submission)
└─ docs/
   ├─ TECHNICAL_EXPLANATION.md
   ├─ FINDINGS.md
   ├─ MANUAL_FIXES.md
   └─ VIDEO_SCRIPT.md
```

### 11.2 CLI

```
vtf generate  --family charts|spatial --n 30 --seed 42 --out data/
vtf validate  --dataset <id>                 # re-run validation + fidelity
vtf questions --dataset <id>                 # build questions + ground truth + text-twins
vtf evaluate  --dataset <id> --models a,b,c --conditions image,text_twin
vtf staircase --models a,b,c --knobs top2_gap_pct,category_load,containment_margin_px,distance_ratio
vtf harden    --model <id> --run main        # verified hard set below a model's breakpoints (D36)
vtf analyze   --run <id>                     # stats, failures, thresholds
vtf audit     --queue all_fail               # list suspect items
vtf export    --run <id> --format csv|json|pdf
```

The whole pipeline must run headless with no frontend and no running API server (database or JSONL output), then the dashboard reads the same data.

### 11.3 Setup requirements

- `docker-compose up` starts Postgres, API, web. `DATABASE_URL` can point to SQLite as a fallback.
- `.env.example` documents every key. README lists exact setup steps, expected run time, and how to reproduce the results from the seeds.

---

## 12. Validation and evidence plan

### 12.1 Evidence to keep (submission requires it)

| Evidence | Location |
|---|---|
| Stage logs (generate, validate, questions, evaluate, analyze), as JSONL with timestamps and counts | `logs/` |
| Execution metrics: images generated/rejected (with reasons), fidelity pass rate, calls made, API failure rate, latency | `results/metrics.json` + dashboard |
| Failure cases with image, question, expected vs actual | Dashboard + `results/failures.csv` |
| Documented manual fixes (what, why, before/after) | `audit_log` table + `docs/MANUAL_FIXES.md` |
| Pytest report | `logs/pytest.txt` |

### 12.2 Test suite (pytest)

- Seed reproducibility: same seed + config ⇒ identical spec.
- Constraint tests per subtype (ranges, totals, margins, unique referents).
- GT cross-check: two independent implementations agree on 1,000 random specs per answer type.
- Yes/No and option-position balance.
- Fidelity check catches deliberately corrupted renders (negative tests).
- Grading: parsing and tolerance edge cases.
- Statistics: Wilson CI and McNemar against known reference values.
- No answer leakage in prompts, filenames or image metadata.

### 12.3 Audit protocol

1. Pipeline lists **all items that every model failed** (and every control failure).
2. Review each by hand: is the image correct, is the question unambiguous, is the answer right?
3. Decide `keep` (genuinely hard), `fix`, or `remove`; log reason and before/after.
4. Re-run affected analysis from the audited data; document changes.
5. Additionally spot-check a random sample of 50 accepted scenes for visual defects.

### 12.4 Benchmark quality metrics (reported)

Fidelity pass rate · rejection reasons · answer-distribution balance · question type coverage · duplicate rate · monotonic difficulty sanity (accuracy should fall from easy to hard) · control pass rate · number of audited items and fixes.

---

## 13. Reproducibility guarantees

- Every artifact stores seed, config, generator/renderer/library versions, spec and image hash.
- Every evaluation stores model id, prompt version, temperature, config, git commit, date.
- Cached responses mean re-analysis never re-calls the APIs.

---

## 14. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Free-tier rate limits/outages | Incomplete runs | Start runs early; cache; reduce staircase length first; ≥ 3 models for redundancy; pre-saved results |
| Two families + full stack in ~2 days | Missed deadline | P0–P3 priority order (§15); spatial fallback scope |
| Docker/Postgres issues on judges' machines | Cannot run | One-command compose; SQLite fallback via `DATABASE_URL`; clear README |
| Models score ~100% on easy tasks | No findings | Difficulty knobs, factor variants, hard profiles, staircase |
| Models score near chance on spatial yes/no | Uninformative | Balanced answers, report vs chance, include easy tiers |
| Ambiguous or defective items | Invalid benchmark | Margin rules, fidelity check, all-fail audit |
| Text-twin confound (OCR vs vision) | Over-claiming | State limitation in report; use label "perception-attributable" |

---

## 15. Build order and priorities

| Priority | Content | If it slips |
|---|---|---|
| **P0** | Headless pipeline: generator + fidelity (charts), M2, M3, M4, stats, DB/JSONL output, first eval run | Submission fails — never compromise |
| **P1** | Spatial plug-in; FastAPI; React views: Overview, Model Comparison, Experiments, Failure Explorer; E1–E4 results | Core story weakened |
| **P2** | Datasets/Questions browsers, global filters, audit panel | Lose convenience features |
| **P3** | History view, PDF/CSV export polish, E6/E7 extras, stretch chart types | Lose nice-to-haves |

**Spatial fallback:** if the spatial plug-in is not working by noon on 5 Dec, ship it with only `containment` and `count_shape`.

---

## 16. Deliverables

1. **Runnable source** with setup instructions (README, `docker-compose`, `.env.example`).
2. **Sample generated outputs:** images, questions, ground truth, in `data/samples/` and `results/`.
3. **Validation evidence:** logs, metrics, failure cases, manual fixes (§12.1).
4. **Technical explanation** (`docs/TECHNICAL_EXPLANATION.md`): design decisions, assumptions, model choices, limitations.
5. **Findings** (`docs/FINDINGS.md`): model strengths and weaknesses with numbers.
6. **End-to-end walkthrough video** (3–4 min).

### 16.1 Video outline (3–4 min)

1. Problem and impact (20 s) — why chart/layout misreading matters.
2. Pipeline in one diagram (30 s) — generate → verify → ask → grade → explain.
3. Validation (40 s) — fidelity check catching a bad render; all-fail audit.
4. Experiments (80 s) — one minimal pair, one decomposition, one breakpoint curve, with numbers.
5. Dashboard failure drill-down (30 s) — click a number to the failing image.
6. Takeaways and extensibility (20 s) — add a new family via the plug-in interface.

---

## 17. Schedule

| When | Tasks |
|---|---|
| **Fri 4 Dec** | Verify free model availability and limits; repo + Pydantic schemas + DB schema; plug-in interface; charts family (bar, grouped, line, pie) + fidelity check; M2, M3; model adapters; pytest basics; FastAPI skeleton; **start first chart eval run tonight** |
| **Sat 5 Dec, morning** | Spatial plug-in (rendering, fidelity, questions, GT); chart evals continue in background |
| **Sat 5 Dec, afternoon** | Spatial evals; text-twin runs; staircase runs; all-fail audit and fixes; React P1 views against the API |
| **Sat 5 Dec, evening** | Analysis (CIs, McNemar, thresholds), pick headline findings, P2 views |
| **Sun 6 Dec** | P3 if green; README, technical explanation, findings, ReportLab report; record video; test fresh-clone setup; **submit by ~6 PM** (buffer to 11:59 PM) |

---

## 18. Decisions log

| # | Decision | Reason |
|---|---|---|
| D1 | Own scope: two image families (charts + spatial) | Depth over breadth; track allows choosing the image family |
| D2 | Spatial chosen over geometric/pattern; counting borrowed from geometric | Exact computational ground truth; fits all three differentiators; models are weak here |
| D3 | Cut tables, heatmaps, calendars, sequences, pattern completion, rotation/symmetry | Time; ambiguity risk; focus on findings quality |
| D4 | Template-based questions; no LLM-generated questions or answers | Ground truth must be trustworthy and independent |
| D5 | Minimal pairs, text-twin, breakpoint staircase are the headline ideas | Causal, explanatory findings rather than raw scores |
| D6 | Dual verification: ground truth from data + render-fidelity check + all-fail audit | Satisfies Accuracy & Validation criterion and the "manual fixes" requirement |
| D7 | Only free AI tools | Hard constraint from the participant |
| D8 | Frontend: React + TypeScript (not Streamlit) | Participant decision |
| D9 | Keep FastAPI, PostgreSQL, Tailwind, Recharts, ReportLab; ordered as P0–P3 | Participant decision; priority ordering protects scoring-critical work |
| D10 | One question per scene variant | Clean paired design |
| D11 | Deterministic grading, no LLM judge | Reproducibility and trust |
| D12 | Precision/recall/F1 and currency cost tracking dropped | Not meaningful for single-answer tasks with free tools |
| D13 | `sample_spec` takes an optional `knobs` argument (knob name → level) | The staircase and knob overrides need a way to request an exact difficulty level |
| D14 | `scenes` gains `config_json`, `generator_version`, `renderer_version`, `library_versions_json` | §5.1.2 requires every scene to store them; §8 omitted the columns |
| D15 | Schema gaps filled: `audit_status` values `unreviewed`/`keep`/`fix`/`remove`; circles described by `size` (diameter), rectangles by 4 and triangles by 3 vertices; spatial specs carry a `subtype` | Not defined elsewhere in this spec |
| D16 | Bar scenes get 4 minimal-pair variants (`color_similarity` does not apply to a single-series bar chart, per the §5.1.3 factor table); grouped bar and line get 5. With 10 base scenes per subtype, E1+E2 charts = 170 images, not 180 | §5.1.3 table and the §6.3 count disagreed; the factor table wins |
| D17 | Line series are drawn in separate value bands so markers and labels never collide; the top-two gap guarantee for lines applies only to a unique maximum | Fidelity extraction and readability; makes multi-line charts easier than real ones (stated as a limitation) |
| D18 | Numeric tolerance uses the spec's zero-baseline axis span, so siblings share it. `difference` uses the §5.3 rule; `percent_change` propagates the value tolerance through 100·(b−a)/a, with at least 0.5 pp for rounding | §5.3 defines tolerance only for read values |
| D19 | `questions` gains `params_json` (referents and parameters such as series, k, threshold) | M3 must compute the answer from the spec and the question alone |
| D20 | Fidelity for `degrade` variants: values are measured on an undegraded re-render of the spec, and the stored image must match that render after degrading (mean difference ≤ 1 grey level) | A degraded image cannot be measured to 1.5% of the axis span |
| D21 | Per `n` base scenes: n/3 control scenes (3 bars, top two ≥ 55% apart, large text, `control` question) and n/3 unanswerable scenes (a value question about an absent category of the same kind). Pies: 2n/3 clean scenes, no degrade variant | Keeps the §6.3 call budget |
| D22 | `count_above` thresholds are multiples of 10 with no value within 3% of max(threshold, axis span) | §5.2 leaves the margin's base undefined |
| D23 | Pipeline runs from the agent environment use SQLite (`DATABASE_URL=sqlite:///./vtf.sqlite`, set per command) because the Neon host cannot be resolved from its sandbox | §11.3 fallback; `.env` still points at Neon |
| D25 | A failure no §5.5.1 rule explains (for example a wrong choice that is not the runner-up, with no text-twin result) gets the primary label `unattributed`; anomaly labels are stored on the image response | Every failure row needs a primary label |
| D24 | Spatial scope fixed to `containment` and `count_shape` (the §15 fallback), decided 5 Dec 02:00 IST rather than at noon | Participant decision, to protect the schedule |
| D26 | Evaluation models are `gemini-3.1-flash-lite`, Groq `qwen/qwen3.8-27b` and local `gemma3:4b`; OpenRouter is left out of the full runs | Daily free limits of the earlier choices cannot cover the dataset; §7 (≥ 3 models, ≥ 2 providers, one local) still holds |
| D27 | The database is Neon Postgres again (supersedes D23); the chart dataset was regenerated there with seed 42 on 5 Dec and the earlier SQLite responses are not used. `questions.params_json` was added by hand to the older Neon table | Neon resolves from the current machine; the SQLite file is not on it |
| D28 | Spatial plug-in design: shapes the question names have ids starting `t`; `color_similarity` recolours only unnamed shapes (all shapes in counting scenes) and `distractors` never change the answer, so a minimal pair keeps its question; shapes are drawn without anti-aliasing; counting scenes have no occlusion; the containment case follows the scene seed so yes/no balances; the plan is 18 containment and 12 counting groups (150 images) plus 10 controls and 10 unanswerable scenes (170); the text-twin is a JSON list with vertices for polygons | §5.1.4 and §6.3 do not define these; the D24 scope |
| D29 | Staircase: three knobs (`distance_ratio` is out of scope, D24); `containment_margin_px` trials use only inside and protruding cases, balanced in blocks of four; every model sees the same scene at the same knob, level and trial; an `api_error` is retried up to three times and otherwise stops that model, never counted as wrong | A disjoint pair's gap does not shrink with the knob, so it would stay easy at every level |
| D30 | The API is extended for the dashboard (§9, §9.1): runs can be started with filters, watched, paused, resumed and stopped, and every item exposes its full history. Runs started this way are kept apart from the reported results | Participant requirement: the whole pipeline can be triggered by hand and is fully visible |
| D31 | The frontend is React + JavaScript (`.jsx`/`.js`), superseding the TypeScript part of D8 (React, not Streamlit, still stands). `openapi-typescript` and the generated API types are dropped; FastAPI still publishes the OpenAPI schema | Participant decision, 5 Dec |
| D32 | Step 13.4 seeds from a full database snapshot, `results/db_snapshot/` (one gzipped JSONL per table plus the scene images as `images/<sha256>.png`), written by `vtf snapshot` and loaded by `vtf seed --if-empty` when the compose API first starts on an empty database. The CSV exports in `results/` lose columns (configs, fidelity reports, text-twins), so they are not used. Images are shipped, not re-rendered: a render from the same spec and pinned versions (`backend/constraints.txt`) gives identical pixels on Linux, but other PNG bytes (zlib builds differ), so the SHA-256 file names would not match. Every copied image is checked against its stored hash | Fresh `docker-compose up` must show the stored results; anti-leakage file naming (§5.1.6) must hold |
| D33 | The dashboard follows `docs/FRONTEND_DESIGN_PROMPT.md`: four screens (New Run, Results, Explore, History) plus an Item view, instead of the §10 component list and the P1/P2 view names. Mapping: `MetricCard` and Overview → the Scores tab (value, count and 95% range under every bar) and its one-line summary; Model Comparison → Scores with the Overall / Scene type / Difficulty breakdown; Experiments → the Results tabs (Visual factors, Perception vs reasoning, Breakpoints, Hallucination); Failure Explorer, `FailureTable`, `FailureDetail`, `SceneViewer` → Explore and the Item view; Datasets/Questions browsers → Explore (paged, with rejected images; the dataset list stays API-only); `AuditPanel` → the Item view's Review section and the Needs review filter; Evaluations → History. Charts are hand-drawn SVG with plain CSS, not Recharts and Tailwind (amends D9). The global filter bar is Explore's filters in the URL; the run, tab, breakdown and knob of Results are URL parameters too, so every view is shareable. Every chart opens Explore filtered to exactly the items behind it (Explore gains a `knob` filter; with `role=staircase` and a model it lists only that model's trials) | The design brief limits the dashboard to four screens and one question per view; the §5.5.4 integrity rules still apply in full |
| D34 | Label-free staircases: `top2_gap_pct_nolabels` and `category_load_nolabels` reuse the levels and the seeds of their base knobs and apply the `value_labels=hidden` factor, so each scene is a minimal pair of its labelled twin. They are opt-in (not in the default knob list) because they double the staircase calls. Every level passes the fidelity check (`test_label_free_levels_render_and_pass_the_fidelity_check`) | With value labels shown, a model can read the numbers, so a labelled staircase might measure text reading and not bar heights (Gemini never failed, even at a 1% gap). Hiding the labels isolates the comparison of bar heights. Outcome (6 Dec 2026): hiding them changed nothing, so the labels did not cause that ceiling (`docs/FINDINGS.md`) |
| D35 | Model reliability card (Results tab and PDF section, `GET /api/results/reliability`): per model, scene types and chart question types are rated from the 95% Wilson interval on clean main image answers. Reliable: at least 10 questions and the interval starts at 70% or higher. Unreliable: at least 10 questions and the interval ends below 60%. Mixed: anything else. Fewer than 10: not rated. A partial model (D-partial rule of the results page) is not rated. Breakpoints, the image-versus-text split, control and unanswerable rates and clear (Holm) visual effects are shown beside the ratings, each with its n | A practitioner needs a decision (use, avoid) and not only tables. Rating from the interval means a small sample cannot earn a strong rating. Fixed rules, no LLM; thresholds are shown on the page |
| D36 | Hard set (`vtf harden`, the Reliability cards' button, `POST /api/harden`): for one model, from stored results only, scenes are generated just below each of its breakpoints (the level just easier than the threshold and the next three harder ones; the hardest levels if it never failed; nothing if it is near chance) and for each unreliable skill of D35 (hard difficulty). Scenes go through the normal validation, with a seed domain of their own so they are not the staircase's scenes, and questions and ground truth through M2 and M3 with role `main`. The export keeps the model-facing `items.jsonl` (image, question, options) apart from `answer_key.jsonl` (ground truth, seed, config, spec, versions, image hash), with images named by SHA-256 and a manifest of targets, rejections and versions. It makes no model call | The spec promises to generate targeted challenges from discovered weaknesses; this closes that loop and turns a diagnosis into a verified, reproducible evaluation or training set. Keeping answers out of the items file follows rule 5 |
| D37 | The NVIDIA adapter (`nvidia/nemotron-3.5-super-vl-120b-a12b`, hosted catalog, free key) asks for up to 16,384 output tokens, where every other adapter asks for 2,048 (it began at 2,048, then 8,192, then 16,384, each step because answers were still cut off; the attempt that used each cap is in `docs/MODEL_REGISTRY.md`). Temperature, prompt `p1`, image and question are unchanged. Chart answers that stopped at the old cap with an empty reply (14 of 260) are asked again under a new attempt number, again at a higher cap if still cut off; the earlier attempts stay stored, the newest attempt is the one analysed, and no completed answer is changed | A reasoning model can spend the whole cap before it writes an answer, and an empty reply counts as wrong, which would score our token limit and not the model. The cap is not part of the fairness rules (identical image, question, prompt and temperature) but is recorded here and in `docs/MODEL_REGISTRY.md` |

---

## 19. Definition of done

- [ ] `vtf` CLI runs the full pipeline headless from a fresh clone.
- [ ] ≥ 3 free models evaluated on the benchmark dataset with E1–E5 complete.
- [ ] Every accepted image passed the fidelity check; rejection reasons logged.
- [ ] All-fail items audited; manual fixes documented.
- [ ] Pytest suite passes; log saved.
- [ ] Every reported accuracy has n, CI, and chance baseline; API failures reported separately.
- [ ] ≥ 3 headline findings with numbers in `docs/FINDINGS.md`.
- [ ] Dashboard shows P1 views at minimum; every metric click-through works.
- [ ] README, technical explanation, sample outputs present.
- [ ] Walkthrough video recorded.
- [ ] Submitted before 6 Dec 11:59 PM IST.

---

## 20. Glossary

| Term | Meaning |
|---|---|
| Scene / spec | Structured source data from which an image is rendered |
| Minimal pair | Two renders of the same data differing in exactly one visual factor |
| Factor | A visual property varied in minimal pairs (e.g. gridlines) |
| Knob | A continuous or ordered difficulty parameter used by the staircase |
| Text-twin | The same question answered from the exact data given as text instead of an image |
| Fidelity check | CV re-extraction confirming the rendered image matches its source data |
| Staircase | Adaptive procedure that converges on the difficulty where accuracy is ~70% |
| Accidental defect | A rendering or data error mistaken for difficulty; always rejected |
| Chance-corrected score | (accuracy − chance) / (1 − chance) |
