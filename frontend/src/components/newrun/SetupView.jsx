import { useEstimate, useModels, useOptions, useStartRun } from "../../api/hooks";
import { useRunForm } from "../../lib/runForm";
import { ErrorBox, Loading } from "../ui/States";
import ScopeCard from "./ScopeCard";
import ModelsCard from "./ModelsCard";
import RunSizeCard from "./RunSizeCard";
import AdvancedCard from "./AdvancedCard";
import StartBar from "./StartBar";

export default function SetupView({ onStarted }) {
  const options = useOptions();
  const models = useModels();
  const { f, set, settings } = useRunForm(options.data, models.data);
  const estimate = useEstimate(settings);
  const start = useStartRun();

  if (options.isError) return <ErrorBox message={options.error.message} onRetry={() => options.refetch()} />;
  if (models.isError) return <ErrorBox message={models.error.message} onRetry={() => models.refetch()} />;
  if (!options.data || !models.data || f.models === null || f.subtypes === null) return <Loading text="Loading setup" />;

  return (
    <>
      <div className="newrun-grid">
        <div className="left-stack">
          <ScopeCard value={f.scope} onChange={(scope) => set({ scope })} />
          <ModelsCard models={models.data} value={f.models} onChange={(m) => set({ models: m })} onRecheck={() => models.refetch()} />
        </div>
        <RunSizeCard preset={f.preset} onPreset={(preset) => set({ preset })} estimate={estimate} models={models.data} />
      </div>
      <div style={{ marginTop: 18 }}><AdvancedCard options={options.data} f={f} set={set} /></div>
      {start.isError && <div style={{ marginTop: 18 }}><ErrorBox message={start.error.message} /></div>}
      <StartBar promise={options.data.promise} disabled={!settings || start.isPending}
        onStart={() => settings && start.mutate(settings, { onSuccess: (r) => onStarted(r.id) })} />
    </>
  );
}