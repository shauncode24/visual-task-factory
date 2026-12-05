export const emptyAdvanced = (seed = 42) => ({
  seed, subtypes: [], difficulties: [], question_types: [], factors: undefined, stage: "",
});

export function buildSettings(families, models, base, a) {
  if (!families.length || !models.length || !base) return null;
  return {
    families,
    models,
    n: a.n ?? base.n ?? 6,
    seed: a.seed,
    subtypes: a.subtypes,
    difficulties: a.difficulties,
    question_types: a.question_types,
    factors: a.factors === undefined ? base.factors ?? null : a.factors,
    include_checks: base.include_checks ?? true,
    text_twin: a.text_twin ?? base.text_twin ?? true,
    staircase: a.staircase ?? base.staircase ?? false,
    stages: a.stage ? [a.stage] : [],
  };
}