import Card from "../ui/Card";
import Tag from "../ui/Tag";
import Swatch from "../ui/Swatch";
import Outcome, { OutcomeLegend } from "../ui/Outcome";
import { modelColor } from "../../lib/color";
import { outcomeOf } from "../../lib/outcome";
import { FAILURE } from "../../lib/labels";

export default function ModelsPanel({ item }) {
  return (
    <Card title="Models" flush>
      <table className="mtable">
        <thead><tr><th>Model</th><th>Answer</th><th>Outcome</th><th>Failure</th></tr></thead>
        <tbody>
          {item.models.map((m) => {
            const latest = m.attempts.filter((a) => a.condition === "image").at(-1);
            const kind = latest ? outcomeOf(latest) : "waiting";
            const failure = kind === "wrong" || kind === "unreadable" ? FAILURE[m.labels[0]] : null;
            return (
              <tr key={m.model}>
                <td><span className="who"><Swatch color={modelColor(m.model)} />{m.model_label}</span></td>
                <td>{latest?.answer != null ? String(latest.answer) : "–"}</td>
                <td><Outcome kind={kind} /></td>
                <td>{failure && <Tag tone="ink">{failure}</Tag>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="mfoot"><OutcomeLegend /></div>
    </Card>
  );
}