import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { modelColor, cv } from "../../lib/color";
import { SMALL_SAMPLE, interval, pct } from "../../lib/format";
import Badge from "../ui/Badge";

export default function AccuracyChart({ rows }) {
  const shown = rows.filter((r) => !r.partial && r.n > 0);
  const models = [...new Set(shown.map((r) => r.model))];
  const families = [...new Set(shown.map((r) => r.family))];
  const key = (m) => `m${models.indexOf(m)}`;
  const data = families.map((f) => {
    const d = { family: f === "charts" ? "Charts" : "Shape scenes" };
    for (const r of shown.filter((x) => x.family === f)) {
      d[key(r.model)] = 100 * r.accuracy;
      d[key(r.model) + "_err"] = [100 * (r.accuracy - r.ci_low), 100 * (r.ci_high - r.accuracy)];
    }
    return d;
  });
  if (!shown.length) return null;
  return (
    <div>
      <div style={{ height: 320 }}>
        <ResponsiveContainer>
          <BarChart data={data}>
            <CartesianGrid vertical={false} stroke={cv("border")} />
            <XAxis dataKey="family" />
            <YAxis domain={[0, 100]} unit="%" />
            <Tooltip formatter={(v) => `${Math.round(v)}%`} />
            <Legend />
            {models.map((m) => (
              <Bar key={m} dataKey={key(m)} name={shown.find((r) => r.model === m).model_label}
                fill={modelColor(m)} isAnimationActive={false}>
                <ErrorBar dataKey={key(m) + "_err"} width={4} stroke={cv("ink")} />
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-4 space-y-1 text-sm text-muted">
        {shown.map((r) => (
          <li key={r.family + r.model}>
            {r.model_label}, {r.family}: {r.k}/{r.n} = {pct(r.accuracy)} (95% range {interval(r.ci_low, r.ci_high)});
            guessing would score {pct(r.chance)}. {r.api_errors > 0 && `${r.api_errors} failed calls not counted. `}
            {r.n < SMALL_SAMPLE && <Badge tone="warn">small sample</Badge>}
          </li>
        ))}
      </ul>
    </div>
  );
}