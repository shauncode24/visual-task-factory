export const FAMILY = { charts: "Charts", spatial: "Shape scenes" };
export const SUBTYPE = {
  bar: "Bar", grouped_bar: "Grouped bar", line: "Line", pie: "Pie",
  containment: "Containment", count_shape: "Counting shapes",
};
export const SUBTYPE_ORDER = Object.keys(SUBTYPE);
export const DIFFICULTY = ["easy", "medium", "hard"];
export const FACTOR = {
  baseline: "Truncated axis", gridlines: "Gridlines off", value_labels: "Value labels hidden",
  color_similarity: "Similar colours", degrade: "Blur and compression",
  distractors: "Extra shapes", background_noise: "Image noise",
};
export const KNOB = {
  top2_gap_pct: "Top-two bar gap", category_load: "Number of bars", containment_margin_px: "Containment margin",
  top2_gap_pct_nolabels: "Top-two bar gap, no value labels", category_load_nolabels: "Number of bars, no value labels",
};
export const KNOB_CHANCE = {
  top2_gap_pct: 1 / 6, category_load: 0, containment_margin_px: 0.5,
  top2_gap_pct_nolabels: 1 / 6, category_load_nolabels: 0,
};
export const STAGE = {
  generate: "Create images", validate: "Check images", questions: "Write questions",
  evaluate: "Ask models", staircase: "Find breakpoints", analyze: "Analyse",
};
export const FAILURE = {
  perception: "Seeing", reasoning: "Thinking", anomaly: "Anomaly", adjacent_confusion: "Near miss",
  value_misread: "Misread", hallucination: "Invented", false_abstain: "False abstain",
};
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);