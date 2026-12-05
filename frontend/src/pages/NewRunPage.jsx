import { useSearchParams } from "react-router-dom";
import { useRuns } from "../api/hooks";
import SetupWizard from "../components/newrun/SetupWizard";
import RunningView from "../components/newrun/RunningView";

export default function NewRunPage() {
  const [sp, setSp] = useSearchParams();
  const runs = useRuns();
  const active = runs.data?.find((r) => ["queued", "running", "paused"].includes(r.status));
  const id = sp.get("job") ?? active?.id;
  return id
    ? <RunningView id={id} onNew={() => setSp({})} />
    : <SetupWizard onStarted={(job) => setSp({ job })} />;
}