import { useEffect, useMemo, useState } from "react";
import { useModels, useOptions, useStartRun } from "../../api/hooks";
import { Async } from "../ui/States";
import PageHeader from "../ui/PageHeader";
import Card from "../ui/Card";
import Button from "../ui/Button";
import StepIndicator from "./StepIndicator";
import StepWhat from "./StepWhat";
import StepModels from "./StepModels";
import StepHow from "./StepHow";
import { buildSettings, emptyAdvanced } from "../../lib/buildSettings";

const STEPS = ["What to test", "Which models", "How much"];

export default function SetupWizard({ onStarted }) {
  const options = useOptions();
  const models = useModels();
  const start = useStartRun();
  const [step, setStep] = useState(0);
  const [families, setFamilies] = useState(["charts"]);
  const [chosen, setChosen] = useState([]);
  const [preset, setPreset] = useState("quick");
  const [adv, setAdv] = useState(emptyAdvanced());

  useEffect(() => {  // pre-select models that are ready, once
    if (models.data && chosen.length === 0) {
      setChosen(models.data.filter((m) => m.state === "ready").map((m) => m.id));
    }
  }, [models.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const settings = useMemo(
    () => buildSettings(families, chosen, options.data?.presets[preset], adv),
    [families, chosen, preset, adv, options.data],
  );
  const canNext = step === 0 ? families.length > 0 : step === 1 ? chosen.length > 0 : true;

  return (
    <>
      <PageHeader title="New run"
        lead="Make charts and shape scenes with known answers, ask AI models about them, and see where they fail." />
      <StepIndicator steps={STEPS} current={step} />
      <Card className="mt-6">
        <Async q={options}>{(o) => (<>
          {step === 0 && <StepWhat families={o.families} value={families} onChange={setFamilies} />}
          {step === 1 && <StepModels q={models} value={chosen} onChange={setChosen} />}
          {step === 2 && <StepHow options={o} preset={preset} onPreset={setPreset} adv={adv}
            onAdv={setAdv} families={families} settings={settings} />}
        </>)}</Async>
        {start.isError && <p className="mt-4 text-sm text-bad">{start.error.message}</p>}
        <div className="mt-8 flex justify-between">
          <Button disabled={step === 0} onClick={() => setStep(step - 1)}>Back</Button>
          {step < 2
            ? <Button tone="primary" disabled={!canNext} onClick={() => setStep(step + 1)}>Next</Button>
            : <Button tone="primary" disabled={!settings || start.isPending}
                onClick={() => settings && start.mutate(settings, { onSuccess: (r) => onStarted(r.id) })}>
                {start.isPending ? "Starting..." : "Start run"}
              </Button>}
        </div>
      </Card>
    </>
  );
}