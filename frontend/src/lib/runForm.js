import { useEffect, useMemo, useState } from "react";

export const ALL_STAGES = ["generate", "validate", "questions", "evaluate", "staircase", "analyze"];

const INITIAL = {
  scope: "both", preset: "quick", models: null, subtypes: null, knobs: null,
  difficulties: ["easy", "medium", "hard"], questionType: "", factor: "", n: "", seed: "",
  control: true, unanswerable: true, twin: true, trials: "", stages: ALL_STAGES, name: "",
};

function build(o, f, randomSeed) {
  if (!o || !f.models?.length || !f.subtypes) return null;
  const families = f.scope === "both" ? ["charts", "spatial"] : [f.scope];
  const fams = o.families.filter((x) => families.includes(x.id));
  const availSub = fams.flatMap((x) => x.subtypes.map((s) => s.id));
  const subs = f.subtypes.filter((s) => availSub.includes(s));
  const availKnobs = fams.flatMap((x) => x.knobs.map((k) => k.id));
  const knobs = f.knobs.filter((k) => availKnobs.includes(k));
  const defaults = fams.flatMap((x) => x.knobs.filter((k) => k.default !== false).map((k) => k.id));
  const preset = o.presets[f.preset];
  return {
    families, models: f.models,
    n: f.n ? Number(f.n) : preset.n,
    seed: f.seed !== "" ? Number(f.seed) : randomSeed,
    subtypes: subs.length === availSub.length ? [] : subs,
    difficulties: f.difficulties.length === 3 ? [] : f.difficulties,
    question_types: f.questionType ? [f.questionType] : [],
    factors: f.factor ? [f.factor] : preset.factors,
    include_checks: f.control || f.unanswerable,
    text_twin: f.twin,
    staircase: f.preset === "full",
    knobs: knobs.length === defaults.length && defaults.every((k) => knobs.includes(k)) ? [] : knobs,
    trials: f.trials ? Number(f.trials) : 30,
    stages: f.stages.length === ALL_STAGES.length ? [] : f.stages,
    name: f.name,
  };
}

export function useRunForm(options, models) {
  const [f, setF] = useState(INITIAL);
  const [randomSeed] = useState(() => Math.floor(Math.random() * 1_000_000));
  const set = (p) => setF((s) => ({ ...s, ...p }));

  useEffect(() => {
    if (models && f.models === null) set({ models: models.filter((m) => m.state === "ready").map((m) => m.id) });
  }, [models]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (options && f.subtypes === null) {
      set({
        subtypes: options.families.flatMap((x) => x.subtypes.map((s) => s.id)),
        knobs: options.families.flatMap((x) => x.knobs.filter((k) => k.default !== false).map((k) => k.id)),
      });
    }
  }, [options]); // eslint-disable-line react-hooks/exhaustive-deps

  const settings = useMemo(() => build(options, f, randomSeed), [options, f, randomSeed]);
  return { f, set, settings };
}