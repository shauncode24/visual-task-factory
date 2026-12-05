import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useRunAction, useStartRun } from "../../api/hooks";
import Card from "../ui/Card";
import Tag from "../ui/Tag";
import Button from "../ui/Button";
import Select from "../ui/Select";
import ComparePanel from "./ComparePanel";

export default function RunDetail({ run, runs }) {
  const nav = useNavigate();
  const act = useRunAction(run.id);
  const again = useStartRun();
  const [other, setOther] = useState("");
  const [showSettings, setShowSettings] = useState(false);
  const canAgain = run.kind === "pipeline" && run.settings;
  const hasAnswers = run.answers > 0;
  const file = (ext, base = "export") => `/api/${base}/${run.id}.${ext}`;
  return (
    <div className="stack">
      <Card title={run.name} right={run.kind === "main" ? <Tag>Pinned</Tag> : null} flush>
        <div className="detail">
          <Link className={`btn btn-primary block`} to={`/results?run=${run.id}`}>Open results</Link>
          <Button className="block" disabled={!canAgain || again.isPending}
            onClick={() => again.mutate(run.settings, { onSuccess: (r) => nav(`/?job=${r.id}`) })}>Run again</Button>
          <Button className="block" tone="quiet" disabled={!run.actions.includes("resume") || act.isPending}
            onClick={() => act.mutate("resume", { onSuccess: () => nav(`/?job=${run.id}`) })}>Resume</Button>
          {(again.isError || act.isError) && <p style={{ color: "var(--bad)" }}>{(again.error || act.error).message}</p>}
          <div>
            <label>Compare with</label>
            <Select value={other} onChange={setOther} placeholder="Choose a run"
              options={runs.filter((r) => r.id !== run.id).map((r) => ({ value: r.id, label: r.name }))} />
          </div>
          <div>
            <label>Export</label>
            <div className="btn-group">
              {hasAnswers
                ? <><a href={file("csv")}>CSV</a><a href={file("json")}>JSON</a><a href={file("pdf", "reports")}>PDF</a></>
                : <><button disabled>CSV</button><button disabled>JSON</button><button disabled>PDF</button></>}
            </div>
          </div>
          <Button className="block" onClick={() => setShowSettings(!showSettings)}>Full settings</Button>
          {showSettings && <pre className="mono">{JSON.stringify(run.settings, null, 2)}</pre>}
        </div>
      </Card>
      {other && <ComparePanel a={run.id} b={other} />}
    </div>
  );
}