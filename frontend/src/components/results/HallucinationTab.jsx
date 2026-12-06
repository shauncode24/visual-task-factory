import { useControls } from "../../api/hooks";
import Card from "../ui/Card";
import { Async, Empty } from "../ui/States";
import BarChart from "./BarChart";
import ModelLegend from "./ModelLegend";
import { modelColor } from "../../lib/color";
import { SMALL_SAMPLE, range } from "../../lib/format";
import { wilson } from "../../lib/stats";
import { exploreLink } from "../../lib/links";

function bars(rows, models, metric, families, link) {
  return models.map((m) => {
    const mine = rows.filter((r) => r.model === m.model && r.metric === metric && families.includes(r.family) && r.n > 0);
    const k = mine.reduce((s, r) => s + r.k, 0), n = mine.reduce((s, r) => s + r.n, 0);
    const [lo, hi] = wilson(k, n);
    return n ? { n, color: modelColor(m.model), value: k / n, lo, hi, text: `${k}/${n}`, ci: `(${range(lo, hi)})`, to: link(m.model) } : null;
  }).filter(Boolean);
}

export default function HallucinationTab({ run, models }) {
  const q = useControls(run);
  const shown = models.filter((m) => !m.partial);
  return (
    <Card title="Control and unanswerable questions" right={<ModelLegend models={models} guess={false} />} flush>
      <Async q={q}>{(d) => {
        const control = bars(d.rows, shown, "control_pass_rate", ["charts", "spatial"],
          (model) => exploreLink(run, { model, role: "control" }));
        const invented = bars(d.rows, shown, "hallucination_rate", ["charts"],
          (model) => exploreLink(run, { model, role: "unanswerable", family: "charts", outcome: "wrong" }));
        if (!control.length && !invented.length) return <Empty title="No checks" text="This run asked no control or unanswerable questions." />;
        return (
          <div className="chart-pad">
            <div className="panels" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <BarChart title="Control questions" groups={[{ label: "Passed", bars: control }]} />
              <BarChart title="Unanswerable chart questions"
                groups={[{ label: "Invented", small: invented.some((b) => b.n < SMALL_SAMPLE), bars: invented }]} />
            </div>
            <p className="chart-note">Shape-scene unanswerable questions are ambiguous and not counted.</p>
          </div>
        );
      }}</Async>
    </Card>
  );
}