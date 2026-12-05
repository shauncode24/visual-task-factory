Create a **UI design** for **Visual Task Factory (VTF)**. If you have already designed it, **simplify that design**: it is too complicated and repetitive. Deliver screen mockups with the sample content below hard-coded; you do not need to write a backend or working logic. The product will have a real Python backend, so every control and number must stand for something it does.

## What the product does

VTF creates charts and shape scenes with known correct answers, asks AI vision models questions about them, checks the answers, and explains why the models fail.

## Design goals, in order

1. **One clear flow:** Set up → Run → Results → Inspect. A first-time user always knows where they are, what this screen is for and what to do next.
2. **Easy to understand:** plain English, no jargon in headings. Technical terms appear only in tooltips or "Details".
3. **Fully transparent:** any number or image can be opened to see exactly how it was produced.
4. **No repetition:** each piece of information has exactly one home. Link to it instead of showing it again.

## Simplicity rules

- Only four navigation items: **New Run, Results, Explore, History**.
- One main action per screen.
- At most three or four things competing for attention on a screen; the rest is collapsed under "Details" or "Advanced".
- One detail view for any item, reused everywhere.
- Each chart answers one question, written as its title, with a one-sentence answer under it.
- No separate pages for datasets, questions, failures or audit. They are filters and actions inside Explore.
- No pipeline diagrams, metric-card walls or summaries repeated across screens.

## Screens

### 1. New Run
A short three-step form with a progress indicator:
1. **What to test:** charts, shape scenes or both
2. **Which models:** each marked ready, rate-limited or not installed
3. **How much:** "Quick check" or "Full test", then Start

**Advanced** (collapsed): chart and scene types, question types, difficulty, visual changes (truncated axis, gridlines off, hidden value labels, similar colours, blur/JPEG, extra shapes, noise), number of scenes, random seed, text-only comparison, breakpoint finder, run a single stage.

A single line shows images, model calls and estimated time.

**While running**, the same screen shows a simple five-step progress bar (Create images → Check images → Ask models → Grade → Analyze), images and answers appearing live, and Pause / Stop. Logs are collapsed. Errors say in plain words what happened and what to do. Failed connections are never counted as wrong answers. When finished, one button: **See results**.

### 2. Results
One scrolling page that reads like a short story, with a run selector at the top:
1. **Which model reads images best?** Bar chart.
2. **When it fails, is it seeing or thinking?** Stacked bar. (Wrong from the image but right from the same data as text = seeing.)
3. **What makes it fail?** Effect of each visual change. If nothing is significant, say so plainly.
4. **Where does it stop being reliable?** One breakpoint curve with a selector.
5. **Does it make things up?** Control questions and unanswerable questions.

Each section ends with "See the examples", which opens Explore already filtered.

### 3. Explore
A grid of every image in the run, with a table toggle. A few filters on top: model, right / wrong / rejected, type, difficulty, "needs review" (items every model got wrong). Advanced filters are collapsed.

### Item view (opens from anywhere)
Top: large image, question, correct answer, each model's answer with a right / wrong mark, and one sentence on why it failed.
Below, an expandable **"How was this produced?"** timeline: settings and seed → source data → image checks → computed answer → exact prompt → raw model reply → grading. Also the changed versions of the same image, and keep / fix / remove review with a reason.

State clearly that correct answers and settings are never sent to models, and that no AI writes questions, answers or grades.

### 4. History
A list of runs with settings and status. Open results, run again, compare two, export CSV / JSON / PDF. Every run is saved and never overwrites earlier ones.

## Look and feel

Calm and clean, lots of space, large readable type, one accent colour, one consistent colour per model (colour-blind safe). Light theme, designed at 1920×1080. No gradients or emoji. Include one example each of a loading, empty and error state.

## Honest charts

Bars start at zero. Show the sample size and likely range (95% confidence interval) quietly beside each number. Mark samples under 20 as "small sample". Never present a non-significant result as a finding.

## Sample content (real numbers; do not invent others where these apply)

Models: Gemini 3.1 Flash-Lite and Gemma 3 4B. Groq Qwen is "partial, not compared".

- 535 images, all passed the image check. Failed connections: Gemini 3/553, Gemma 0/545, Groq 10/28.
- Charts: Gemini 40/50 = 80% (67–89), Gemma 19/50 = 38% (26–52), guessing 14%.
- Shape scenes: Gemini 24/30 = 80% (63–91), Gemma 14/30 = 47% (30–64), guessing 30%.
- Seeing vs thinking (charts): Gemini 96% from text vs 80% from image; 8 of its 10 failures were seeing. Gemma: 11 of 31 were seeing.
- Visual changes: none had a significant effect. Largest drops (Gemma): blur/JPEG −17 points, hidden value labels −13, extra shapes −13.
- Breakpoints: top-two bar gap: Gemini never failed, Gemma 8.8%. Number of bars: Gemini never failed, Gemma 10.3.
- Control questions passed: Gemini 20/20, Gemma 19/20. Made-up answers to unanswerable chart questions: Gemini 0/10, Gemma 6/10.
- Counting shapes is weakest: Gemini 6/12, Gemma 1/12.

Use the attached images; if none are attached, draw simple placeholder charts and shape scenes.
