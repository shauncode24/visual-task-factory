import { Link } from "react-router-dom";
import Card from "../ui/Card";
import Button from "../ui/Button";
import Notice from "../ui/Notice";
import LogPanel from "./LogPanel";

export default function ControlsCard({ id, run, problems, act, onNew }) {
  const can = (a) => run.actions.includes(a);
  const go = (a) => () => act.mutate(a);
  const finished = !["queued", "running", "paused"].includes(run.status);
  return (
    <Card num={3} title="Controls" flush>
      <div className="ctl-stack">
        <div className="ctl-row">
          <Button disabled={!can("pause") || act.isPending} onClick={go("pause")}>Pause</Button>
          <Button disabled={!can("stop") || act.isPending} onClick={go("stop")}>Stop</Button>
          <Button disabled={!can("retry-failed") || act.isPending} onClick={go("retry-failed")}>Retry failed ({run.failed_calls})</Button>
          <Button tone="quiet" disabled={!can("resume") || act.isPending} onClick={go("resume")}>Resume</Button>
        </div>
        {act.isError && <p style={{ color: "var(--bad)" }}>{act.error.message}</p>}
        {problems.length > 0 && <Notice title="Problem">{problems.join(" ")}</Notice>}
        <LogPanel id={id} />
        <div className="ctl-row">
          {run.answers > 0 && <Link className="btn" to={`/results?run=${id}`}>See results</Link>}
          {finished && <Button onClick={onNew}>Start another run</Button>}
        </div>
      </div>
    </Card>
  );
}