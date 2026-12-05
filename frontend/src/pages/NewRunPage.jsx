import { useSearchParams } from "react-router-dom";
import { useRuns } from "../api/hooks";
import PageHeader from "../components/layout/PageHeader";
import SetupView from "../components/newrun/SetupView";
import RunningView from "../components/newrun/RunningView";

export default function NewRunPage() {
  const [sp, setSp] = useSearchParams();
  const runs = useRuns();
  const active = runs.data?.find((r) => ["queued", "running", "paused"].includes(r.status));
  const id = sp.get("job") ?? active?.id;
  return (
    <>
      <PageHeader title="New Run" />
      {id ? <RunningView id={id} onNew={() => setSp({})} /> : <SetupView onStarted={(job) => setSp({ job })} />}
    </>
  );
}