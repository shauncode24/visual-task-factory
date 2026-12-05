import { Link, useNavigate } from "react-router-dom";
import { useStartRun } from "../../api/hooks";
import Card from "../ui/Card";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import Details from "../ui/Details";
import { when } from "../../lib/format";

export default function RunRow({ run }) {
  const nav = useNavigate();
  const start = useStartRun();
  const again = run.kind === "pipeline" && run.settings;
  return (
    <Card className="!p-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="font-medium">{run.name}</p>
          <p className="text-sm text-muted">{when(run.created_at)} | {run.models.join(", ") || "no models"} | {run.answers} answers, {run.failed_calls} failed calls</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={run.status === "completed" ? "good" : run.status === "failed" ? "bad" : "neutral"}>{run.status}</Badge>
          {run.answers > 0 && <>
            <Link to={`/results?run=${run.id}`}><Button>Results</Button></Link>
            <a href={`/api/export/${run.id}.csv`}><Button>CSV</Button></a>
            <a href={`/api/export/${run.id}.json`}><Button>JSON</Button></a>
            <a href={`/api/reports/${run.id}.pdf`}><Button>PDF</Button></a>
          </>}
          {run.kind === "pipeline" && !["completed"].includes(run.status) && (
            <Link to={`/?job=${run.id}`}><Button>Open</Button></Link>
          )}
          {again && <Button disabled={start.isPending}
            onClick={() => start.mutate(run.settings, { onSuccess: (r) => nav(`/?job=${r.id}`) })}>
            Run again</Button>}
        </div>
      </div>
      {start.isError && <p className="mt-2 text-sm text-bad">{start.error.message}</p>}
      {run.settings && <div className="mt-3"><Details summary="Settings"><pre>{JSON.stringify(run.settings, null, 2)}</pre></Details></div>}
    </Card>
  );
}