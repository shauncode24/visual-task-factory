import { useAccuracy } from "../../api/hooks";
import Card from "../ui/Card";
import Segmented from "../ui/Segmented";
import { Async, Empty } from "../ui/States";
import BarChart from "./BarChart";
import ModelLegend from "./ModelLegend";
import ResultsFooter from "./ResultsFooter";
import { modelColor } from "../../lib/color";
import { SMALL_SAMPLE, range } from "../../lib/format";
import { exploreLink, scored } from "../../lib/links";
import { useParam } from "../../lib/useParam";
import { DIFFICULTY, FAMILY, SUBTYPE, SUBTYPE_ORDER, cap } from "../../lib/labels";

const VIEWS = [{ id: "overall", label: "Overall" }, { id: "subtype", label: "Scene type" }, { id: "difficulty", label: "Difficulty" }];
const GROUP_BY = { overall: "model,family", subtype: "model,family,subtype", difficulty: "model,family,difficulty" };

function group(rows, models, match, label, run, filters) {
  const mine = models.map((m) => ({ m, r: rows.find((r) => r.model === m.model && match(r)) })).filter((x) => x.r && x.r.n > 0);
  if (!mine.length) return null;
  return {
    label,
    small: mine.some((x) => x.r.n < SMALL_SAMPLE),
    chance: mine.reduce((s, x) => s + x.r.chance, 0) / mine.length,
    bars: mine.map(({ m, r }) => ({
      color: modelColor(m.model), value: r.accuracy, lo: r.ci_low, hi: r.ci_high,
      text: `${r.k}/${r.n}`, ci: `(${range(r.ci_low, r.ci_high)})`,
      to: exploreLink(run, scored({ model: m.model, ...filters })),
    })),
  };
}

function panels(view, rows, models, run) {
  const families = [...new Set(rows.map((r) => r.family))];
  const one = (match, label, filters) => group(rows, models, match, label, run, filters);
  if (view === "overall") {
    return [{ groups: families.map((f) => one((r) => r.family === f, FAMILY[f], { family: f })).filter(Boolean) }];
  }
  if (view === "subtype") {
    return [{ groups: SUBTYPE_ORDER.map((s) => one((r) => r.subtype === s, SUBTYPE[s], { subtype: s })).filter(Boolean) }];
  }
  return families.map((f) => ({
    title: FAMILY[f],
    groups: DIFFICULTY.map((d) => one((r) => r.family === f && r.difficulty === d, cap(d), { family: f, difficulty: d })).filter(Boolean),
  }));
}

export default function ScoresTab({ run, models, overview, unreviewed }) {
  const [picked, setView] = useParam("breakdown", "overall");
  const view = GROUP_BY[picked] ? picked : "overall";
  const q = useAccuracy(run, GROUP_BY[view]);
  const shown = models.filter((m) => !m.partial);
  return (
    <Card flush>
      <header className="card-head" style={{ padding: "12px 18px" }}>
        <Segmented options={VIEWS} value={view} onChange={(v) => setView(v === "overall" ? "" : v)} label="View" />
        <ModelLegend models={models} />
      </header>
      <Async q={q}>{(d) => {
        const list = panels(view, d.rows, shown, run);
        if (!list.some((p) => p.groups.length)) return <Empty title="No scores yet" text="This run has no answers from images." />;
        return (
          <div className="chart-pad">
            <div className="panels" style={{ gridTemplateColumns: `repeat(${list.length}, 1fr)` }}>
              {list.map((p, i) => <BarChart key={i} title={p.title} groups={p.groups} />)}
            </div>
          </div>
        );
      }}</Async>
      <ResultsFooter overview={overview} unreviewed={unreviewed} />
    </Card>
  );
}
