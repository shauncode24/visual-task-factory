import Swatch from "../ui/Swatch";
import { modelColor } from "../../lib/color";
import { short } from "../../lib/format";

export default function ModelLegend({ models, guess = true, chance = false, shortNames = false }) {
  return (
    <div className="legend-row">
      {models.filter((m) => !m.partial).map((m) => (
        <span className="lg" key={m.model}><Swatch color={modelColor(m.model)} />{shortNames ? short(m.label) : m.label}</span>
      ))}
      {(guess || chance) && <span className="lg"><i className="dash" />{chance ? "Chance" : "Guessing"}</span>}
      {models.filter((m) => m.partial).map((m) => (
        <span className="lg" key={m.model}><Swatch color={modelColor(m.model)} />{m.label}: partial, not compared</span>
      ))}
    </div>
  );
}