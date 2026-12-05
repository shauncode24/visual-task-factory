import Details from "../ui/Details";
import AdvancedOptions from "./AdvancedOptions";
import EstimateLine from "./EstimateLine";

const PRESETS = [
  { id: "quick", title: "Quick check", text: "A small sample. Good for seeing that everything works." },
  { id: "full", title: "Full test", text: "The full set with every visual change and the breakpoint finder. Takes much longer." },
];

export default function StepHow({ options, preset, onPreset, adv, onAdv, families, settings }) {
  return (
    <div>
      <h2>How much?</h2>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        {PRESETS.map((p) => (
          <button key={p.id} type="button" onClick={() => onPreset(p.id)}
            className={`rounded-lg border p-5 text-left ${preset === p.id ? "border-accent bg-accent/5" : "border-border"}`}>
            <p className="font-medium">{p.title}</p>
            <p className="mt-1 text-sm text-muted">{p.text}</p>
          </button>
        ))}
      </div>
      <div className="mt-6"><EstimateLine settings={settings} /></div>
      <div className="mt-6">
        <Details summary="Advanced">
          <AdvancedOptions options={options} families={families} adv={adv} onChange={onAdv} />
        </Details>
      </div>
      <p className="mt-6 text-xs text-muted">{options.promise}</p>
    </div>
  );
}