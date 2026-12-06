import { Link } from "react-router-dom";
import { useDecomposition } from "../../api/hooks";
import Card from "../ui/Card";
import Tag from "../ui/Tag";
import Swatch from "../ui/Swatch";
import { Async, Empty } from "../ui/States";
import BarChart from "./BarChart";
import { modelColor } from "../../lib/color";
import { range } from "../../lib/format";
import { wilson } from "../../lib/stats";
import { exploreLink, scored } from "../../lib/links";

export default function PerceptionTab({ run, models }) {
  const q = useDecomposition(run);
  return (
    <Card title="Image and text" flush right={
      <div className="legend-row">
        <span className="lg"><Swatch color="#161614" hollow />Same data as text</span>
        <span className="lg"><Swatch color="#161614" />Image</span>
      </div>}>
      <Async q={q}>{(d) => {
        const rows = (d.image_vs_text ?? []).filter((r) => r.family === "charts" && models.some((m) => m.model === r.model && !m.partial));
        if (!rows.length) return <Empty title="No comparison" text="This run has no text-only comparison." />;
        const label = (id) => models.find((m) => m.model === id)?.label ?? id;
        const to = (model, extra) => exploreLink(run, scored({ model, family: "charts", ...extra }));
        const groups = rows.map((r) => ({
          label: <><Swatch color={modelColor(r.model)} />{label(r.model)}</>,
          bars: [
            { color: modelColor(r.model), outlined: true, value: r.acc_first, text: `Text ${r.k_first}/${r.n_pairs}`, ci: `(${range(...wilson(r.k_first, r.n_pairs))})`,
              lo: wilson(r.k_first, r.n_pairs)[0], hi: wilson(r.k_first, r.n_pairs)[1], to: to(r.model, { condition: "text_twin" }) },
            { color: modelColor(r.model), value: r.acc_second, text: `Image ${r.k_second}/${r.n_pairs}`, ci: `(${range(...wilson(r.k_second, r.n_pairs))})`,
              lo: wilson(r.k_second, r.n_pairs)[0], hi: wilson(r.k_second, r.n_pairs)[1], to: to(r.model) },
          ],
        }));
        const maxTotal = Math.max(1, ...rows.map((r) => r.image_failures));
        return (
          <div className="perception">
            <BarChart groups={groups} />
            <div>
              <p className="fail-title">Failures from the image</p>
              <div className="legend-row">
                <span className="lg"><Swatch color="#161614" />Seeing: text succeeds</span>
                <span className="lg"><Swatch color="#cbc7bc" />Thinking: text fails too</span>
              </div>
              {rows.map((r) => {
                const p = r.p_holm ?? r.p_mcnemar;
                const clear = p != null && p < 0.05;
                const unit = 88 / maxTotal;
                return (
                  <div className="fail-block" key={r.model}>
                    <div className="fail-name"><Swatch color={modelColor(r.model)} />{label(r.model).split(" ")[0]}</div>
                    {r.image_failures === 0 ? <p className="muted">No mistakes from the image.</p> : (
                      <div className="fail-bar" style={{ width: `${unit * r.image_failures}%` }}>
                        <Link to={to(r.model, { outcome: "wrong", label: "perception" })} className="fail-seg" style={{ flex: r.perception, background: clear ? "#161614" : "#77777a", color: "#fff" }}>{r.perception}</Link>
                        <Link to={to(r.model, { outcome: "wrong", label: "reasoning" })} className="fail-seg" style={{ flex: r.reasoning, background: clear ? "#cbc7bc" : "#dedcd5" }}>{r.reasoning}</Link>
                      </div>
                    )}
                    <Tag tone="ink">{clear ? "Significant" : "Not significant"} · p = {p == null ? "–" : Number(p.toPrecision(2))}</Tag>
                  </div>
                );
              })}
              <p className="chart-note">Charts only. The split does not apply to shape scenes.</p>
            </div>
          </div>
        );
      }}</Async>
    </Card>
  );
}