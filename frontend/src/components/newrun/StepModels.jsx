import { Async } from "../ui/States";
import Badge from "../ui/Badge";
import ModelDot from "../ui/ModelDot";

const TONE = { ready: "good", rate_limited: "warn" };
const TEXT = {
  ready: "Ready", rate_limited: "Rate limited", not_installed: "Not installed",
  server_down: "Server not running", not_downloaded: "Not downloaded",
  key_missing: "Key missing", unavailable: "Unavailable",
};

export default function StepModels({ q, value, onChange }) {
  const toggle = (id) =>
    onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  return (
    <div>
      <h2>Which models?</h2>
      <p className="mt-1 text-muted">Free models only. A failed connection is never counted as a wrong answer.</p>
      <div className="mt-5 space-y-3">
        <Async q={q}>{(models) => models.map((m) => (
          <label key={m.id}
            className={`flex items-start gap-4 rounded-lg border p-4 ${m.selectable ? "cursor-pointer" : "opacity-60"} ${value.includes(m.id) ? "border-accent" : "border-border"}`}>
            <input type="checkbox" disabled={!m.selectable} checked={value.includes(m.id)}
              onChange={() => toggle(m.id)} className="mt-1" />
            <div className="flex-1">
              <div className="flex items-center gap-3">
                <ModelDot model={m.id} label={m.label} />
                <Badge tone={TONE[m.state] ?? "bad"}>{TEXT[m.state] ?? m.state}</Badge>
              </div>
              <p className="mt-1 text-sm text-muted">{m.message}</p>
              {m.daily_limit && (
                <p className="mt-1 text-xs text-muted">{m.calls_last_24h} calls in the last 24 h; free limit about {m.daily_limit} a day.</p>
              )}
            </div>
          </label>
        ))}</Async>
      </div>
    </div>
  );
}