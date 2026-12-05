import { useOverview } from "../../api/hooks";
import Swatch from "../ui/Swatch";
import { modelColor } from "../../lib/color";

/** Per-model answers or failed calls of one run. */
export default function ModelCounts({ run, field }) {
  const q = useOverview(run.id);
  if (!q.data) return <span className="muted">{field === "answers" ? run.answers : run.failed_calls}</span>;
  return (
    <div className="counts">
      {q.data.models.map((m) => (
        <span key={m.model}>
          <Swatch color={modelColor(m.model)} />
          {field === "answers" ? m.stored_calls - m.api_errors : m.api_errors}
        </span>
      ))}
    </div>
  );
}