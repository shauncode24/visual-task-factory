import { SMALL_SAMPLE, interval, pct } from "../../lib/format";
import Badge from "../ui/Badge";

const LABEL = {
  control_pass_rate: "Passed very easy control questions",
  hallucination_rate: "Made up an answer to an unanswerable question",
};

export default function InventionTable({ rows }) {
  const list = rows.filter((r) => r.n > 0);
  if (!list.length) return null;
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-muted"><tr><th className="py-2">Model</th><th>Set</th><th>Result</th><th>95% range</th></tr></thead>
      <tbody>
        {list.map((r) => (
          <tr key={r.model + r.family + r.metric} className="border-t border-border align-top">
            <td className="py-2">{r.model_label}</td>
            <td>{LABEL[r.metric]} <span className="text-muted">({r.family})</span>
              {r.note && <span className="block text-xs text-muted">{r.note}</span>}</td>
            <td>{r.k}/{r.n} = {pct(r.rate)} {r.n < SMALL_SAMPLE && <Badge tone="warn">small sample</Badge>}</td>
            <td>{interval(r.ci_low, r.ci_high)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}