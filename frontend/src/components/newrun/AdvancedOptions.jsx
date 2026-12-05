import Chip from "../ui/Chip";

const flip = (list, v) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

function Group({ label, hint, children }) {
  return (
    <div>
      <p className="text-sm font-medium">{label}</p>
      {hint && <p className="text-xs text-muted">{hint}</p>}
      <div className="mt-2 flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

export default function AdvancedOptions({ options, families, adv, onChange }) {
  const fams = options.families.filter((f) => families.includes(f.id));
  const subtypes = fams.flatMap((f) => f.subtypes);
  const types = [...new Set(subtypes.flatMap((s) => s.question_types))];
  const factors = fams.flatMap((f) => f.factors).filter((f, i, a) => a.findIndex((x) => x.id === f.id) === i);
  const set = (p) => onChange({ ...adv, ...p });
  const activeFactors = adv.factors ?? [];

  return (
    <div className="space-y-5 rounded-lg bg-bg p-5">
      <Group label="Scene types" hint="None selected means all.">
        {subtypes.map((s) => <Chip key={s.id} on={adv.subtypes.includes(s.id)}
          onClick={() => set({ subtypes: flip(adv.subtypes, s.id) })}>{s.label}</Chip>)}
      </Group>
      <Group label="Question types">
        {types.map((t) => <Chip key={t} on={adv.question_types.includes(t)}
          onClick={() => set({ question_types: flip(adv.question_types, t) })}>{t}</Chip>)}
      </Group>
      <Group label="Difficulty">
        {options.difficulties.map((d) => <Chip key={d} on={adv.difficulties.includes(d)}
          onClick={() => set({ difficulties: flip(adv.difficulties, d) })}>{d}</Chip>)}
      </Group>
      <Group label="Visual changes" hint="Each makes a second copy of the image with one thing changed. Untouched keeps the preset.">
        {factors.map((f) => <Chip key={f.id} on={adv.factors != null && activeFactors.includes(f.id)}
          onClick={() => set({ factors: flip(activeFactors, f.id) })}>{f.label}</Chip>)}
      </Group>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm">Number of scenes
          <input type="number" min={3} max={60} value={adv.n ?? ""} placeholder="preset"
            onChange={(e) => set({ n: e.target.value ? Number(e.target.value) : undefined })}
            className="mt-1 block w-full rounded border border-border bg-surface px-3 py-2" />
        </label>
        <label className="text-sm">Random seed
          <input type="number" min={0} value={adv.seed}
            onChange={(e) => set({ seed: Number(e.target.value) })}
            className="mt-1 block w-full rounded border border-border bg-surface px-3 py-2" />
        </label>
      </div>
      <div className="flex flex-wrap gap-6 text-sm">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={adv.text_twin ?? true} onChange={(e) => set({ text_twin: e.target.checked })} />
          Text-only comparison
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={adv.staircase ?? false} onChange={(e) => set({ staircase: e.target.checked })} />
          Breakpoint finder
        </label>
      </div>
      <label className="block text-sm">Run a single stage
        <select value={adv.stage} onChange={(e) => set({ stage: e.target.value })}
          className="mt-1 block w-full rounded border border-border bg-surface px-3 py-2">
          <option value="">All stages</option>
          {options.stages.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </select>
      </label>
    </div>
  );
}