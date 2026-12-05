import Card from "../ui/Card";
import Tag from "../ui/Tag";
import { STAGE } from "../../lib/labels";

const TAG = { done: ["good", "Done"], running: ["ink", "Running"], waiting: ["", "Waiting"], failed: ["bad", "Failed"] };

function right(s) {
  if (s.id === "validate" && s.status === "done") {
    const m = /(\d+)\/(\d+)/.exec(s.detail || "");
    return m ? `${m[1]} passed` : "";
  }
  return s.total != null ? `${s.done ?? 0} of ${s.total}` : "";
}

export default function StagesCard({ stages }) {
  return (
    <Card num={1} title="Stages" flush>
      {stages.map((s, i) => {
        const share = s.status === "done" ? 100 : s.total ? Math.min(100, (100 * (s.done ?? 0)) / s.total) : 0;
        const [tone, text] = TAG[s.status] ?? ["", s.status];
        return (
          <div className="stage-row" key={s.id}>
            <span className="idx">{i + 1}</span>
            <span>{STAGE[s.id] ?? s.label}</span>
            <div className="bar"><i style={{ width: `${share}%` }} /></div>
            <span><Tag tone={tone}>{text}</Tag></span>
            <span className="muted small">{right(s)}</span>
          </div>
        );
      })}
    </Card>
  );
}