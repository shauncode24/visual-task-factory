import { useRuns } from "../../api/hooks";
import { useRunParam } from "../../lib/useRunParam";

export default function RunSelector() {
  const runs = useRuns();
  const [run, setRun] = useRunParam();
  const list = runs.data ?? [{ id: "main", name: "Main results" }];
  return (
    <select className="select" style={{ width: "auto", minWidth: 280 }} value={run} onChange={(e) => setRun(e.target.value)} aria-label="Run">
      {list.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
    </select>
  );
}