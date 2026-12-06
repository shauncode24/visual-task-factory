# Findings

Data snapshot: 5 Dec 2026, about 14:45 IST. Every number below comes from a file in `results/`
(named in brackets) and can be rebuilt with `vtf analyze --run all`.

## What was evaluated

- **Models:** `gemini-3.1-flash-lite` (Gemini), local `gemma3:4b` (Gemma) and NVIDIA-hosted
  `nemotron-3.5-super-vl-120b-a12b` (Nemotron), all three on the full set. Groq `qwen/qwen3.8-27b`
  answered only 18 questions before its daily token limit, so it is not compared (`accuracy.csv`).
- **Images:** 380 evaluation scenes (210 charts, 170 spatial) and 258 staircase scenes. All 638
  passed the render-fidelity check; none was rejected (`metrics.json`).
- **API failures:** Gemini 3 of 613 stored calls, Gemma 0 of 602, Nemotron 0 of 488, Groq 10 of 28.
  They are never counted as wrong answers (`metrics.json`).
- **Nemotron is a reasoning model.** It spends output tokens thinking before it answers, so some
  first attempts hit the output cap with an empty reply (unparseable). Those items were asked again
  with a larger cap (2,048 → 8,192 → 16,384; decision D37), and the latest attempt is analysed.
  The earlier unparseable attempts stay stored (`docs/MODEL_REGISTRY.md`).
- **Scoring:** deterministic; unparseable answers count as wrong. Intervals are 95% (Wilson for a
  proportion, paired bootstrap for a paired difference). p-values are exact McNemar, Holm-adjusted.

## Headline findings

### 1. The two hosted models are far ahead of the small local one, and Nemotron is highest

On clean main images (`accuracy.csv`, `model_comparison.csv`):

| Family | Nemotron | Gemini | Gemma | Chance |
|---|---|---|---|---|
| Charts | 45/50 = 90% (79–96) | 40/50 = 80% (67–89) | 19/50 = 38% (26–52) | 14% |
| Spatial | 30/30 = 100% (89–100) | 24/30 = 80% (63–91) | 14/30 = 47% (30–64) | 30% |

Paired differences (`model_comparison.csv`, Holm over all model pairs):

| Comparison | Difference (95% CI) | p (Holm) |
|---|---|---|
| Gemini − Gemma, charts | 42 points (28–56) | 0.00005 |
| Gemini − Gemma, spatial | 33 points (17–50) | 0.012 |
| Nemotron − Gemma, charts | 52 points (36–66) | 0.000002 |
| Nemotron − Gemma, spatial | 53 points (37–70) | 0.0002 |
| Nemotron − Gemini, charts | 10 points (−2 to +22) | 0.91 |
| Nemotron − Gemini, spatial | 20 points (7–37) | 0.16 (unadjusted 0.031) |

Nemotron is ahead of Gemini on both families, but **neither gap survives Holm correction**, so we
do not claim it beats Gemini. Both beat Gemma clearly. Nemotron's remaining chart errors are pie
charts (15/20) and ranking (rank-k 8/10, argmax 10/12, argmin 9/10); every other chart type and
every spatial type except one hard scene was answered correctly (`accuracy.csv`).

### 2. Gemini's chart errors are mainly errors of seeing, not of reasoning

Asked the same chart questions with the exact data as text instead of the image, Gemini scores
48/50 = 96% against 40/50 = 80% from the image: a difference of 16 points (6–26), Holm p = 0.047.
Of its 10 image failures, 8 were answered correctly from text (perception) and 2 were not
(`image_vs_text.csv`). Holm p was 0.031 before Nemotron's tests joined the corrected family.

Nemotron shows the same pattern, less strongly: 50/50 from text against 45/50 from the image
(10 points, 2–18; all 5 failures perception; Holm p = 0.31, not significant). It scores 30/30 on
spatial scenes in both conditions.

Gemma is different: of its 31 chart image failures, 11 were perception and 20 also failed from
text. Its image–text difference (14 points, 0–28) is not significant (Holm p = 0.47).

### 3. Counting shapes is the weak spot in spatial scenes

| Clean spatial images | Containment (yes/no, chance 50%) | Counting (integer) |
|---|---|---|
| Gemini | 18/18 = 100% (82–100) | 6/12 = 50% (25–75) |
| Gemma | 13/18 = 72% (49–88) | 1/12 = 8% (1–35) |
| Nemotron | 18/18 = 100% | 12/12 = 100% |

The samples are small. This is a within-model comparison of different questions, not a paired test
(`accuracy.csv`).

### 4. Accuracy falls with designed difficulty

All main images, including factor variants (`difficulty.csv`):

| Model, family | Easy | Medium | Hard |
|---|---|---|---|
| Gemini, charts | 75/75 = 100% (95–100) | 54/58 = 93% (84–97) | 36/57 = 63% (50–75) |
| Gemini, spatial | 48/50 = 96% (86–99) | 39/50 = 78% (65–87) | 34/50 = 68% (54–79) |
| Gemma, charts | 45/75 = 60% (49–70) | 20/58 = 34% (24–47) | 8/57 = 14% (7–25) |
| Gemma, spatial | 30/50 = 60% (46–72) | 22/50 = 44% (31–58) | 17/50 = 34% (22–48) |
| Nemotron, charts | 73/75 = 97% (91–99) | 55/58 = 95% (86–98) | 55/57 = 96% (88–99) |
| Nemotron, spatial | 50/50 = 100% (93–100) | 50/50 = 100% (93–100) | 49/50 = 98% (90–100) |

Nemotron is nearly flat across difficulty: at this scale its designed levels do not separate it.

Variants of one scene are not independent, so these intervals are narrower than they should be.

## Visual factors (minimal pairs)

**No visual factor had a statistically significant effect after Holm correction** (adjusted p = 1.0
for every test; 20–30 pairs each) (`factor_effects.csv`). The largest observed drops, all for Gemma:

| Factor | Change in accuracy (95% CI) | Unadjusted p |
|---|---|---|
| Charts, downscale + JPEG | −17 points (−33 to 0) | 0.13 |
| Charts, value labels hidden | −13 points (−30 to +3) | 0.29 |
| Spatial, 8 extra shapes | −13 points (−27 to −3) | 0.13 |

These are leads for a larger study, not established effects.

## Breakpoints (adaptive staircase)

(`breakpoints.csv`, `staircase_trials.csv`)

| Knob | Gemini, labels shown | Gemini, labels hidden | Gemma, labels shown | Gemma, labels hidden |
|---|---|---|---|---|
| Gap between the top two bars (% of max) | 30/30; never failed, even at 1% | 30/30; never failed, even at 1% | Threshold 8.8% (fit 6.4%), 25/30 | Threshold 8.5% (fit 4.4%), 23/27 |
| Number of bars | 30/30; never failed, even at 20 | 30/30; never failed, even at 20 | Threshold 10.3 bars (fit 10.8), 19/25 | Threshold 10.3 bars (fit 10.2), 22/30 |

| Knob (no labelled version) | Gemini | Gemma |
|---|---|---|
| Containment margin (px) | 28/30 correct; 4 px from only 4 reversals (weak) | 18/30 correct: indistinguishable from chance, no usable threshold |

**Hiding the value labels did not change the picture.** Each hidden-label staircase uses the same
levels and the same scene data as its labelled twin, with only the printed numbers removed. Gemini
still never failed, even at a 1% gap between bars and with 20 bars, so its perfect score was not
explained by reading the numbers. Gemma's thresholds are about the same with and without labels
(gap 8.8% against 8.5%, bars 10.3 against 10.3), and their accuracies overlap (25/30 = 83%, 66–93,
against 23/27 = 85%, 68–94). The logistic fits for the gap differ more (6.4% against 4.4%), but a
fit from 27–30 trials is imprecise, so we do not read anything into that difference
(`breakpoints.csv`, `staircase_trials.csv`).

Limits of this result:

- **Gemini's limit was not found.** "Never failed" means the search stayed at its hardest level.
  A 1% gap is already near the render resolution (the generator needs the two tallest bars at
  least 2 pixels apart), so a lower limit would need larger images.
- **Labels hidden removes the printed numbers only.** The axis stays, so a model can still read
  values from it.
- **One staircase per model and knob**, with 27–30 trials each.

## Controls and unanswerable questions

(`controls.csv`)

- **Controls:** Gemini 20/20, Nemotron 20/20, Gemma 19/20. No model is flagged.
- **Hallucination on unanswerable chart questions:** Gemini 0/10 (0–28%), Nemotron 0/10 (0–28%),
  Gemma 6/10 (31–83%).
- **Spatial unanswerable questions are ambiguous.** Gemini and Gemma answered "no" to all 10
  questions about a hexagon that does not exist; Nemotron gave another answer to 3 of the 10
  (`controls.csv`). "No" is a defensible answer, so this is **not** reported as hallucination. The audit kept the items and recorded the problem (`docs/MANUAL_FIXES.md`).

## Across families

Gemini scores 80% on both families (gap 0 points, −17 to +19). Gemma scores 38% on charts and 47%
on spatial scenes (gap −9 points, −30 to +13). Nemotron scores 90% on charts and 100% on spatial
scenes (gap −10 points, −21 to +3) (`cross_family.csv`). No gap is significant, and the two
families are not matched for difficulty.

## Strengths and weaknesses

| Model | Strengths | Weaknesses |
|---|---|---|
| Gemini | Bar charts (10/10), containment (18/18), controls, abstaining on missing chart data | Pie charts (13/20 = 65%), counting (6/12), hard scenes |
| Nemotron | Everything spatial (30/30), bar and line charts, controls, abstaining on missing chart data | Pie charts (15/20 = 75%), ranking questions (rank-k 8/10), slow and token-hungry (reasoning) |
| Gemma | Reading one labelled value (5/6), controls | Pie charts (6/20), differences (0/5), percentage change (0/2), counting (1/12), abstention |

Per-type samples are small (2–18), so treat single types as indicative (`accuracy.csv`).

## Limitations

- **Three models were fully evaluated** (Groq is partial and not compared). Nemotron's ceiling is
  not found: it scores 90–100%, so these images do not separate it from Gemini with this sample
  size.
- **Nemotron has attempts under different output caps.** The latest attempt per question is
  analysed; 18 superseded unparseable attempt rows remain stored.
- **Free-tier models, not frontier ones.** Results describe these three models only; the pipeline can evaluate any model with one adapter.
- **Free-tier models and small samples**, particularly per question type.
- **Synthetic images.** Results may not carry over to real charts or photographs.
- **Text-twin confound.** Clean charts show value labels, so the image condition partly tests
  reading text in images.
- **The spatial text-twin is not an easier version of the task.** It requires geometry on
  coordinates: Gemini scores 22/30 from text and 24/30 from images. The perception/reasoning split
  is therefore only meaningful for charts.
- **Some pie slices are very close** (the closest ranking differs by 0.24 percentage points, below
  the 1.5-point pie fidelity tolerance).
- **Line charts keep their series in separate bands**, which makes them easier than many real ones.
- **The audit was AI-assisted** and mostly checked one image per scene group.
