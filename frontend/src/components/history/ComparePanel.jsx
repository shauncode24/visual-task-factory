import { useState } from "react";
import { useCompare } from "../../api/hooks";
import { Async } from "../ui/States";
import Card from "../ui/Card";
import { pct } from "../../lib/format";

export default function ComparePanel({ runs }) {
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const q = useCompare(a, b);
  const pick = (v, set) => (
    <select value={v} onChange={(e) => set(e.target.value)} className="rounded border border-border bg-surface px-3 py-2 text-sm">
      <option value="">Choose a run</option>
      {runs.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
    </select>
  );
  return (
    <Card>
      <h2>Compare two runs</h2>
      <div className="mt-4 flex flex-wrap gap-4">{pick(a, setA)}{pick(b, setB)}</div>
      {a && b && (
        <div className="mt-5">
          <Async q={q}>{(c) => (<>
            <p className="mb-3 text-sm text-muted">{c.note}</p>
            <table className="w-full text-left text-sm">
              <thead className="text-muted"><tr><th className="py-2">Model</th><th>Type</th><th>Run A</th><th>Run B</th></tr></thead>
              <tbody>{c.rows.map((r) => (
                <tr key={r.model + r.family} className="border-t border-border">
                  <td className="py-2">{r.model_label}</td><td>{r.family}</td>
                  <td>{r.a ? `${r.a.k}/${r.a.n} = ${pct(r.a.accuracy)}` : "-"}</td>
                  <td>{r.b ? `${r.b.k}/${r.b.n} = ${pct(r.b.accuracy)}` : "-"}</td>
                </tr>))}</tbody>
            </table>
            {Object.keys(c.settings_that_differ).length > 0 && (
              <pre className="mt-4">{JSON.stringify(c.settings_that_differ, null, 2)}</pre>
            )}
          </>)}</Async>
        </div>
      )}
    </Card>
  );
}