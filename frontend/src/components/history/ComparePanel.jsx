import { useCompare } from "../../api/hooks";
import Card from "../ui/Card";
import { Async } from "../ui/States";
import { pct, range } from "../../lib/format";
import { wilson } from "../../lib/stats";

const cell = (x) => (x ? <>{`${x.k}/${x.n} = ${pct(x.accuracy)}`} <span className="muted small">({range(...wilson(x.k, x.n))})</span></> : "–");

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
                  <td>{cell(r.a)}</td>
                  <td>{cell(r.b)}</td>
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