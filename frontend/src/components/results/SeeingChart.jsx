import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cv } from "../../lib/color";
import { SMALL_SAMPLE, pct } from "../../lib/format";
import Badge from "../ui/Badge";

const name = (r) => `${r.model_label}, ${r.family === "charts" ? "charts" : "shape scenes"}`;

/** Wrong image answers, split by whether the same data as text was answered correctly. */
export default function SeeingChart({ rows }) {
  const list = rows.filter((r) => r.n_pairs > 0);
  if (!list.length) return null;
  const data = list.map((r) => ({ label: name(r), seeing: r.perception, thinking: r.reasoning }));
  return (
    <div>
      <div style={{ height: 80 + 56 * data.length }}>
        <ResponsiveContainer>
          <BarChart data={data} layout="vertical">
            <CartesianGrid horizontal={false} stroke={cv("border")} />
            <XAxis type="number" domain={[0, "auto"]} allowDecimals={false} />
            <YAxis type="category" dataKey="label" width={240} />
            <Tooltip />
            <Legend />
            <Bar dataKey="seeing" name="Seeing (right from text)" stackId="wrong"
              fill={cv("seeing")} isAnimationActive={false} />
            <Bar dataKey="thinking" name="Thinking (wrong from text too)" stackId="wrong"
              fill={cv("thinking")} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-4 space-y-1 text-sm text-muted">
        {list.map((r) => (
          <li key={r.model + r.family}>
            {name(r)}: {r.image_failures} wrong from the image out of {r.n_pairs} questions asked both ways.
            {r.image_failures > 0 && ` Seeing ${r.perception} (${pct(r.perception / r.image_failures)}), thinking ${r.reasoning}.`}
            {r.anomaly > 0 && ` ${r.anomaly} right from the image but wrong from text.`}{" "}
            {r.n_pairs < SMALL_SAMPLE && <Badge tone="warn">small sample</Badge>}
          </li>
        ))}
      </ul>
    </div>
  );
}
