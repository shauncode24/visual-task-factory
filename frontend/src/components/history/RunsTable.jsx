import Tag from "../ui/Tag";
import Swatch from "../ui/Swatch";
import ModelCounts from "./ModelCounts";
import { modelColor } from "../../lib/color";
import { when } from "../../lib/format";
import { cap } from "../../lib/labels";

export default function RunsTable({ runs, selected, onSelect }) {
  return (
    <table className="hist">
      <thead><tr><th>Name</th><th>Status</th><th>Date</th><th>Models</th><th>Answers</th><th>Failed calls</th></tr></thead>
      <tbody>
        {runs.map((r) => (
          <tr key={r.id} className={r.id === selected ? "sel" : ""} onClick={() => onSelect(r.id)}>
            <td><span className="name">{r.name}{r.kind === "main" && <Tag>Pinned</Tag>}</span></td>
            <td><Tag tone={r.status === "completed" ? "good" : "ink"}>{r.status === "completed" ? "Complete" : cap(r.status)}</Tag></td>
            <td style={{ maxWidth: 90 }}>{when(r.created_at)}</td>
            <td><div className="counts">{r.models.map((m) => <span key={m}><Swatch color={modelColor(m)} /></span>)}</div></td>
            <td><ModelCounts run={r} field="answers" /></td>
            <td><ModelCounts run={r} field="failed" /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}