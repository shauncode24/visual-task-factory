import Accordion from "../ui/Accordion";
import Check from "../ui/Check";
import Select from "../ui/Select";
import { ALL_STAGES } from "../../lib/runForm";
import { DIFFICULTY, FACTOR, KNOB, STAGE, SUBTYPE, cap } from "../../lib/labels";

const flip = (list, v, on) => (on ? [...list, v] : list.filter((x) => x !== v));

export default function AdvancedCard({ options, f, set }) {
  const fams = options.families.filter((x) => f.scope === "both" || x.id === f.scope);
  const has = (id) => fams.some((x) => x.id === id);
  const subs = (id) => options.families.find((x) => x.id === id)?.subtypes ?? [];
  const types = [...new Set(fams.flatMap((x) => x.subtypes.flatMap((s) => s.question_types)))];
  const factors = fams.flatMap((x) => x.factors).filter((x, i, a) => a.findIndex((y) => y.id === x.id) === i);
  const knobs = fams.flatMap((x) => x.knobs);
  const subList = (fam, title) => has(fam) && (
    <>
      <h3>{title}</h3>
      {subs(fam).map((s) => (
        <Check key={s.id} label={SUBTYPE[s.id] ?? s.label} checked={f.subtypes.includes(s.id)}
          onChange={(on) => set({ subtypes: flip(f.subtypes, s.id, on) })} />
      ))}
    </>
  );

  return (
    <div className="card">
      <Accordion title="Advanced">
        <div className="adv-grid">
          <div className="adv-col">
            {subList("charts", "Chart types")}
            {subList("spatial", "Scene types")}
            <h3>Difficulty</h3>
            {DIFFICULTY.map((d) => (
              <Check key={d} label={cap(d)} checked={f.difficulties.includes(d)}
                onChange={(on) => set({ difficulties: flip(f.difficulties, d, on) })} />
            ))}
          </div>
          <div className="adv-col">
            <span className="field-label">Question types</span>
            <Select value={f.questionType} onChange={(v) => set({ questionType: v })} options={types} placeholder="All" />
            <span className="field-label">Visual changes</span>
            <Select value={f.factor} onChange={(v) => set({ factor: v })} placeholder="All"
              options={factors.map((x) => ({ value: x.id, label: FACTOR[x.id] ?? x.label }))} />
            <span className="field-label">Number of scenes</span>
            <input className="input" type="number" min={3} max={60} placeholder="3–60" value={f.n} onChange={(e) => set({ n: e.target.value })} />
            <span className="field-label">Random seed</span>
            <input className="input" type="number" min={0} placeholder="Random" value={f.seed} onChange={(e) => set({ seed: e.target.value })} />
          </div>
          <div className="adv-col">
            <h3>Extra questions</h3>
            <Check label="Control questions" checked={f.control} onChange={(v) => set({ control: v })} />
            <Check label="Unanswerable questions" checked={f.unanswerable} onChange={(v) => set({ unanswerable: v })} />
            <Check label="Text-only comparison" checked={f.twin} onChange={(v) => set({ twin: v })} />
            <h3>Breakpoint finder</h3>
            {knobs.map((k) => (
              <Check key={k.id} label={KNOB[k.id] ?? k.label} checked={f.knobs.includes(k.id)}
                onChange={(on) => set({ knobs: flip(f.knobs, k.id, on) })} />
            ))}
            <span className="field-label" style={{ fontWeight: 400, color: "var(--muted)" }}>Trials per knob</span>
            <input className="input" type="number" min={8} max={30} placeholder="8–30" value={f.trials} onChange={(e) => set({ trials: e.target.value })} />
          </div>
          <div className="adv-col">
            <h3>Stages to run</h3>
            {ALL_STAGES.map((s) => (
              <Check key={s} label={STAGE[s]} checked={f.stages.includes(s)}
                onChange={(on) => set({ stages: ALL_STAGES.filter((x) => (x === s ? on : f.stages.includes(x))) })} />
            ))}
            <span className="field-label">Run name</span>
            <input className="input" placeholder="Optional" value={f.name} onChange={(e) => set({ name: e.target.value })} />
          </div>
        </div>
      </Accordion>
    </div>
  );
}