import Card from "../ui/Card";
import Segmented from "../ui/Segmented";
import Notice from "../ui/Notice";

const PRESETS = [{ id: "quick", label: "Quick check" }, { id: "full", label: "Full test" }];

export default function RunSizeCard({ preset, onPreset, estimate, models }) {
  const e = estimate.data;
  const limited = models.filter((m) => m.state === "rate_limited");
  const rows = [["Images", e?.images], ["Model calls", e?.total_calls], ["Minutes", e?.minutes]];
  return (
    <Card num={3} title="Run size">
      <Segmented options={PRESETS} value={preset} onChange={onPreset} label="Run size" />
      <div className="metrics">
        {rows.map(([k, v]) => <div className="metric" key={k}><span>{k}</span><b>{v ?? "–"}</b></div>)}
      </div>
      {estimate.isError && <p style={{ color: "var(--bad)" }}>{estimate.error.message}</p>}
      <div className="notices">
        {limited.map((m) => (
          <Notice key={m.id} title="Quota">{m.label} is rate-limited. Including it may run out its quota.</Notice>
        ))}
        {(e?.warnings ?? []).map((w) => <Notice key={w} title="Quota">{w}</Notice>)}
      </div>
    </Card>
  );
}