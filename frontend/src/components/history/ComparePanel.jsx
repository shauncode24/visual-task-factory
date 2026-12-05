import { useCompare } from "../../api/hooks";
import Card from "../ui/Card";
import { Async } from "../ui/States";
import { pct } from "../../lib/format";

export default function ComparePanel({ a, b }) {
  const q = useCompare(a, b);
  return (
    <Card title="Comparison" flush>
      <Async q={q}>{(c) => (
        <>
          <p className="muted small" style={{ padding: "14px 18px 0" }}>{c.note}</p>
          <table className="cmp">
            <thead><tr><th>Model</th><th>Type</th><th>This run</th><th>Other run</th></tr></thead>
            <tbody>
              {c.rows.map((r) => (
                <tr key={r.model + r.family}>
                  <td>{r.model_label}</td><td>{r.family}</td>
                  <td>{r.a ? `${r.a.k}/${r.a.n} = ${pct(r.a.accuracy)}` : "–"}</td>
                  <td>{r.b ? `${r.b.k}/${r.b.n} = ${pct(r.b.accuracy)}` : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {Object.keys(c.settings_that_differ).length > 0 && <pre className="mono" style={{ margin: 18 }}>{JSON.stringify(c.settings_that_differ, null, 2)}</pre>}
        </>
      )}</Async>
    </Card>
  );
}