Design the frontend of **Visual Task Factory (VTF)**.  Deliver screen mockups with the sample data below hard-coded. No backend is needed, but the product has a real Python backend, so every number and control must stand for something listed here. Invent no features and no figures.

It should feel like a precise evaluation tool: clear and orderly, sitting between a friendly sign-up form and a dense monitoring console, and neither of those.

## The product

VTF generates charts and shape scenes with known correct answers, asks free vision AI models questions about them, grades the answers with fixed code, and finds out why and where the models fail.

## Look

- Light theme: off-white background, white panels, flat, with firm visible borders.
- **Slightly rounded corners** (about 4 px), the same on panels, buttons, inputs and tags. No pill shapes or large radii. No shadows, gradients, glows or emoji.
- Near-black text, grey secondary text, one dark teal accent for the main action and progress.
- A compact screen title, with no explanatory line under it.
- Panel headings are short noun labels with a ruled header, numbered where there is an order: "Test scope", "Models", "Run size", not questions to the user.
- Moderately compact: clear breathing room, but no oversized buttons, headings or empty areas.
- Choices are joined segmented controls; the selected segment is filled near-black.
- Lists and results are aligned tables divided by hairlines. Numbers use aligned, equal-width digits.
- Each model has a small square in its own colour-blind-safe colour.
- Body text stays comfortably readable; nothing tiny.

## Restraint

- **If in doubt, leave it out or collapse it.**
- At most **three or four panels** visible on a screen, and one main action. Two columns are allowed where they belong together.
- One question per view. Switch views in place; never stack them into one long page.
- No dark dashboard, wall of tiles, strip of counters or code-like abbreviations.
- No chatty or conversational wording.
- Each fact appears in one place only.
- Detail (intervals aside) opens on demand: "Advanced", "Details" or a click through to the items.

## Behaviour

- The page never keeps growing. Long things (images, answers, runs, logs) are paged or scroll inside a panel of fixed height. New live results replace old ones.
- A result is understood at a glance from a figure or chart, not from sentences narrating it.
- Outcomes are shown as signs, never written as "right" or "wrong": correct, incorrect, unreadable or refused, call failed (never counted as incorrect), waiting. Signs differ in shape as well as colour. Show a short key beside them.
- Anything clickable opens the items behind it.

## Screens

Navigation, four items only: **New Run, Results, Explore, History**.

### 1. New Run

1. **Test scope:** charts, shape scenes or both.
2. **Models:** one row each with its state: ready, rate-limited, not installed, not downloaded, server down or key missing. A model that cannot be used shows the exact fix.
3. **Run size:** Quick check or Full test, with an estimate of images, model calls and minutes, plus a quota warning if needed.

**Advanced** (collapsed): chart and scene types, question types, difficulty, visual changes, number of scenes (3–60), random seed, control and unanswerable questions, text-only comparison, breakpoint finder (knobs, 8–30 trials), which stages to run, run name. Then **Start**, with: "Correct answers and settings are never sent to the models. No AI writes questions, answers or grades."

**While running**, the same screen shows three panels: progress through the stages (create images, check images, write questions, ask models, find breakpoints, analyse); a fixed-size board of answer signs per model, with the newest image; and Pause / Stop (Resume or Retry failed when they apply). Problems appear in plain words. The log is collapsed. When finished: **See results**.

### 2. Results

A run selector, then a row of tabs. One tab is visible at a time and holds one large chart or board.

| Tab | Shows |
|---|---|
| Scores | Accuracy per model on charts and shape scenes, with the guessing line. Switch the breakdown: overall, scene type, difficulty |
| Perception vs reasoning | Accuracy from the image against the same data as text; failures split into seeing (text succeeds) and thinking (text fails too). Charts only; note that the split does not apply to shape scenes |
| Visual factors | Change in accuracy for each visual change, each clearly significant or not |
| Breakpoints | One curve of accuracy against difficulty, with a knob selector, threshold and chance line |
| Hallucination | Control questions passed; invented answers to unanswerable questions |

Scores also carries one small line: images checked and passed, failed calls, items needing review.

### 3. Explore

A paged grid of large images, each with its model signs; a table toggle. Visible filters: model, outcome, type, difficulty, needs review. More filters (failure cause, visual change, rejected images, question search) are collapsed.

### Item view (opens from anywhere)

1. The image with the question and correct answer.
2. One row per model: its answer, sign, and a short failure tag (seeing, thinking, near miss, misread, invented, false "not answerable").
3. Collapsed sections: **Changed versions** of this image; **How was this produced?** (settings and seed, source data, image check, computed answer, exact prompt, raw reply, grading); **Review** (keep, fix or remove, with a reason, and past decisions).

Previous and next move through the current filter.

### 4. History

One row per run: name, status, date, models, answers, failed calls. The main reported results are pinned. Opening a row offers: open results, run again, resume, compare with another run, export CSV / JSON / PDF, full settings.

## Honest charts

Bars start at zero. Each percentage has its count and 95% range in small grey text. Samples under 20 are tagged "small sample". A non-significant result is never presented as a finding. Failed calls are shown apart.

## States

Include one loading, one empty and one error example.

## Sample data (real; show only what a view calls for)

**Models:** Gemini 3.1 Flash-Lite; Gemma 3 4B (local); Groq Qwen (rate-limited; partial, not compared).

**Health:** 535 images, all passed. Failed calls: Gemini 3 of 553, Gemma 0 of 545, Groq 10 of 28.

**Scores:**

| | Gemini | Gemma | Guessing |
|---|---|---|---|
| Charts | 40/50 = 80% (67–89) | 19/50 = 38% (26–52) | 14% |
| Shape scenes | 24/30 = 80% (63–91) | 14/30 = 47% (30–64) | 30% |
| Bar | 10/10 | 4/10 | 6% |
| Grouped bar | 8/10 | 3/10 | 12% |
| Line | 9/10 | 6/10 | 9% |
| Pie | 13/20 | 6/20 | 21% |
| Containment | 18/18 | 13/18 | 50% |
| Counting shapes | 6/12 | 1/12 | |

**Difficulty (easy / medium / hard):** Gemini charts 75/75, 54/58, 36/57; shapes 48/50, 39/50, 34/50. Gemma charts 45/75, 20/58, 8/57; shapes 30/50, 22/50, 17/50.

**Seeing or thinking (charts):** Gemini 48/50 from text, 40/50 from image; 8 failures seeing, 2 thinking; significant (p = 0.031). Gemma 26/50 from text, 19/50 from image; 11 seeing, 20 thinking; not significant (p = 0.36).

**Visual changes:** none significant. Largest drops, all Gemma, 30 pairs each: charts blur and compression −17 points (−33 to 0); charts value labels hidden −13 (−30 to +3); shapes extra shapes −13 (−27 to −3).

**Breakpoints:**

| Knob (easy to hard) | Gemini | Gemma |
|---|---|---|
| Top-two bar gap, 50% to 1% | 30/30, never failed | threshold 8.8% |
| Number of bars, 4 to 20 | 30/30, never failed | threshold 10.3 bars |
| Containment margin, 40 to 3 px | 4 px, weak evidence | near chance, no threshold |

**Making things up:** controls passed: Gemini 20/20, Gemma 19/20. Invented answers on unanswerable chart questions: Gemini 0/10, Gemma 6/10. Shape-scene unanswerable questions are ambiguous and not counted.

Where a mockup needs data not listed here (live run, item detail, run rows), mark it as placeholder.
