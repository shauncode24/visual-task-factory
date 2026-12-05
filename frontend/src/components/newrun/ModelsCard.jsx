import Card from "../ui/Card";
import Tag from "../ui/Tag";
import Button from "../ui/Button";
import Swatch from "../ui/Swatch";
import { modelColor } from "../../lib/color";

const TEXT = {
  ready: "Ready", rate_limited: "Rate-limited", not_installed: "Not installed", server_down: "Server down",
  not_downloaded: "Not downloaded", key_missing: "Key missing", unavailable: "Unavailable",
};

export default function ModelsCard({ models, value, onChange, onRecheck }) {
  const toggle = (id, on) => onChange(on ? [...value, id] : value.filter((x) => x !== id));
  return (
    <Card num={2} title="Models" flush>
      {models.map((m) => (
        <div className="model-row" key={m.id}>
          <label className="check">
            <input type="checkbox" disabled={!m.selectable} checked={value.includes(m.id)} onChange={(e) => toggle(m.id, e.target.checked)} />
            <Swatch color={modelColor(m.id)} /><span>{m.label}</span>
          </label>
          <span><Tag tone={m.state === "ready" ? "good" : "bad"}>{TEXT[m.state] ?? m.state}</Tag></span>
          <span className="note">
            {m.state === "rate_limited" ? "Wait for the limit to reset, or leave it unticked." : m.state !== "ready" ? m.message : ""}
            {!m.selectable && <Button onClick={onRecheck}>Check again</Button>}
          </span>
        </div>
      ))}
    </Card>
  );
}