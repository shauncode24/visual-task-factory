import { Link } from "react-router-dom";
import { useRunAction, useRunDetail } from "../../api/hooks";
import { Async } from "../ui/States";
import Card from "../ui/Card";
import Badge from "../ui/Badge";
import Button from "../ui/Button";

import StageBar from "./StageBar";
import LiveFeed from "./LiveFeed";
import LogPanel from "./LogPanel";

export default function RunningView({ id, onNew }) {
  const q = useRunDetail(id);
  const act = useRunAction(id);
  return (
    <Async q={q}>{(d) => {
      const { run } = d;
      const done = run.status === "completed";
      return (
        <div className="space-y-6">
          <div className="flex items-start justify-between gap-6">
            <div>
              <h1>{run.name}</h1>
              <p className="mt-2 text-muted">{run.answers} answers graded, {run.failed_calls} failed calls (not counted as wrong).</p>
            </div>
            <Badge tone={done ? "good" : run.status === "failed" ? "bad" : "neutral"}>{run.status}</Badge>
          </div>
          <Card>
            <StageBar stages={d.stages} />
            <div className="mt-5 flex flex-wrap gap-3">
              {run.actions.filter((a) => a !== "results").map((a) => (
                <Button key={a} tone={a === "stop" ? "danger" : "ghost"} disabled={act.isPending}
                  onClick={() => act.mutate(a)}>
                  {a === "retry-failed" ? "Retry failed calls" : a[0].toUpperCase() + a.slice(1)}
                </Button>
              ))}
              {run.answers > 0 && (
                <Link to={`/results?run=${id}`}><Button tone="primary">See results</Button></Link>
              )}
              {!["queued", "running", "paused"].includes(run.status) && <Button onClick={onNew}>Start another run</Button>}
            </div>
            {act.isError && <p className="mt-3 text-sm text-bad">{act.error.message}</p>}
          </Card>
          {[...d.problems, ...d.notes].length > 0 && (
            <Card className="space-y-2 text-sm">
              {d.problems.map((p) => <p key={p} className="text-warn">{p}</p>)}
              {d.notes.map((n) => <p key={n} className="text-muted">{n}</p>)}
            </Card>
          )}
          <LiveFeed images={d.newest_images} answers={d.newest_answers} />
          <LogPanel id={id} />
        </div>
      );
    }}</Async>
  );
}