import { useRuns } from "../../api/hooks";
import { useRunParam } from "../../lib/useRunParam";

export default function RunSelector() {
  const runs = useRuns();
  const [run, setRun] = useRunParam();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      Run
      <select value={run} onChange={(e) => setRun(e.target.value)}
        className="rounded border border-border bg-surface px-3 py-2 text-ink">
        {(runs.data ?? [{ id: "main", name: "Main results" }]).map((r) => (
          <option key={r.id} value={r.id}>{r.name}</option>
        ))}
      </select>
    </label>
  );
}