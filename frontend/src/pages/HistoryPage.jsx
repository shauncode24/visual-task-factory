import { useState } from "react";
import { Link } from "react-router-dom";
import { useRuns } from "../api/hooks";
import { Async, Empty } from "../components/ui/States";
import Card from "../components/ui/Card";
import PageHeader from "../components/layout/PageHeader";
import RunsTable from "../components/history/RunsTable";
import RunDetail from "../components/history/RunDetail";

export default function HistoryPage() {
  const q = useRuns();
  const [sel, setSel] = useState(null);
  return (
    <>
      <PageHeader title="History" />
      <Async q={q}>{(runs) => {
        if (!runs.length) {
          return (
            <Card>
              <Empty title="No runs" text="Runs appear here after the first Start."
                action={<Link className="btn btn-primary" to="/">New Run</Link>} />
            </Card>
          );
        }
        const current = runs.find((r) => r.id === sel) ?? runs[0];
        return (
          <div className="hist-grid">
            <Card title="Runs" flush><RunsTable runs={runs} selected={current.id} onSelect={setSel} /></Card>
            <RunDetail run={current} runs={runs} />
          </div>
        );
      }}</Async>
    </>
  );
}