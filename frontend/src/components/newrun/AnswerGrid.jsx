import { useModelLabels, useRunGrid } from "../../api/hooks";
import Outcome from "../ui/Outcome";
import Swatch from "../ui/Swatch";
import { modelColor } from "../../lib/color";

export default function AnswerGrid({ id, models, total }) {
  const q = useRunGrid(id);
  const label = useModelLabels();
  const grid = q.data?.models ?? {};
  return (
    <div className="answer-scroll">
      {models.map((m) => {
        const codes = grid[m]?.codes ?? [];
        const size = Math.max(grid[m]?.total ?? total, codes.length);
        return (
          <div className="answer-row" key={m}>
            <div className="who"><Swatch color={modelColor(m)} /><span>{label(m)}</span></div>
            <div className="symbols">
              {codes.map((c, i) => <Outcome key={i} kind={c} />)}
              {Array.from({ length: size - codes.length }, (_, i) => <Outcome key={`w${i}`} kind="waiting" />)}
            </div>
          </div>
        );
      })}
      {q.isError && <p className="muted" style={{ padding: 18 }}>Answer grid unavailable ({q.error.message}).</p>}
    </div>
  );
}