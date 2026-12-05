import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useBreakpoints } from "../../api/hooks";
import { Async } from "../ui/States";
import { cv, modelColor } from "../../lib/color";

const STATUS = {
  ok: "stops being reliable near the threshold",
};

export default function BreakpointChart({ rows, run }) {
  const q = useBreakpoints(run);
  const [knob, setKnob] = useState("");
  if (!rows.length) return null;
  return (
    <Async q={q}>{(bp) => {
      const current = bp.knobs.find((k) => k.id === knob) ?? bp.knobs[0];
      if (!current) return null;
      const trials = bp.trials.filter((t) => t.knob === current.id);
      const models = [...new Set(trials.map((t) => t.model))];
      const key = (m) => `m${models.indexOf(m)}`;
      const data = current.levels_easy_to_hard.map((level) => {
        const d = { level };
        for (const m of models) {
          const at = trials.filter((t) => t.model === m && t.level === level);
          if (at.length) d[key(m)] = (100 * at.filter((t) => t.correct).length) / at.length;
        }
        return d;
      });
      return (
        <div>
          <select value={current.id} onChange={(e) => setKnob(e.target.value)}
            className="mb-4 rounded border border-border bg-surface px-3 py-2 text-sm">
            {bp.knobs.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
          </select>
          <p className="mb-2 text-xs text-muted">Left is easy, right is hard ({current.unit}). Each point is the share right at that level; few trials per level, so read the shape, not single points.</p>
          <div style={{ height: 300 }}>
            <ResponsiveContainer>
              <LineChart data={data}>
                <CartesianGrid vertical={false} stroke={cv("border")} />
                <XAxis dataKey="level" reversed={false} />
                <YAxis domain={[0, 100]} unit="%" />
                <Tooltip formatter={(v) => `${Math.round(v)}%`} />
                <Legend />
                {models.map((m) => (
                  <Line key={m} dataKey={key(m)} name={trials.find((t) => t.model === m).model_label}
                    stroke={modelColor(m)} strokeWidth={2} connectNulls isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <ul className="mt-4 space-y-1 text-sm text-muted">
            {rows.filter((r) => r.knob === current.id).map((r) => (
              <li key={r.model}>
                {r.model_label}: {r.correct}/{r.trials} right.{" "}
                {r.threshold != null ? `Threshold about ${Math.round(r.threshold * 10) / 10} ${current.unit}. ` : ""}
                {STATUS[r.status] && r.threshold == null ? "" : r.status}
              </li>
            ))}
          </ul>
        </div>
      );
    }}</Async>
  );
}