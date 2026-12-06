import { useState } from "react";
import { useHardSet, useStartHardSet } from "../../api/hooks";
import Button from "../ui/Button";

/** Builds a verified hard set aimed at this model's breakpoints and unreliable skills. */
export default function HardSetPanel({ run, model }) {
  const start = useStartHardSet();
  const [id, setId] = useState(null);
  const job = useHardSet(id);
  const state = job.data;
  const running = start.isPending || state?.status === "running";

  const begin = () => start.mutate({ run, model }, { onSuccess: (s) => setId(s.id) });
  return (
    <div className="rc-hard">
      <div className="rc-hard-row">
        <Button tone="primary" onClick={begin} disabled={running}>
          {running ? "Building…" : "Build a hard set from these weak spots"}
        </Button>
        <span className="muted">Verified images just below its breakpoints and on its unreliable skills. No model is called.</span>
      </div>
      {start.isError && <p className="rc-hard-msg bad">{start.error.message}</p>}
      {state?.status === "running" && (
        <ul className="rc-plain rc-hard-log">
          {(state.log.length ? state.log : state.planned).map((l) => <li key={l}>{l}</li>)}
        </ul>
      )}
      {state?.status === "failed" && <p className="rc-hard-msg bad">Could not finish: {state.error}</p>}
      {state?.status === "done" && (
        <p className="rc-hard-msg">
          {state.items} verified items{state.rejected ? `, ${state.rejected} scene attempts rejected (kept with their reasons)` : ""}.{" "}
          <a href={state.download} download>Download the set (zip)</a>
          <span className="muted"> · answer_key.jsonl holds the ground truth: never send it to a model.</span>
        </p>
      )}
    </div>
  );
}
