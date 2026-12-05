import { useRuns } from "../api/hooks";
import { Async, Empty } from "../components/ui/States";
import PageHeader from "../components/ui/PageHeader";
import RunRow from "../components/history/RunRow";
import ComparePanel from "../components/history/ComparePanel";

export default function HistoryPage() {
  const q = useRuns();
  return (
    <>
      <PageHeader title="History" lead="Every run is saved and never overwrites an earlier one." />
      <Async q={q}>{(runs) => runs.length === 0 ? <Empty text="No runs yet. Start one from New Run." /> : (
        <div className="space-y-8">
          <div className="space-y-3">{runs.map((r) => <RunRow key={r.id} run={r} />)}</div>
          <ComparePanel runs={runs} />
        </div>
      )}</Async>
    </>
  );
}