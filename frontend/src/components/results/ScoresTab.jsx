import { useState } from "react";
import { useAccuracy } from "../../api/hooks";
import Card from "../ui/Card";
import Segmented from "../ui/Segmented";
import { Async, Empty } from "../ui/States";
import BarChart from "./BarChart";
import ModelLegend from "./ModelLegend";
import ResultsFooter from "./ResultsFooter";
import { modelColor } from "../../lib/color";
import { SMALL_SAMPLE, range } from "../../lib/format";
import { DIFFICULTY, FAMILY, SUBTYPE, SUBTYPE_ORDER, cap } from "../../lib/labels";

const VIEWS = [{ id: "overall", label: "Overall" }, { id: "subtype", label: "Scene type" }, { id: "difficulty", label: "Difficulty" }];
const GROUP_BY = { overall: "model,family", subtype: "model,family,subtype", difficulty: "model,family,difficulty" };

function group(rows, models, match, label) {
  const mine = models.map((m) => ({ m, r: rows.find((r) => r.model === m.model && match(r)) })).filter((x) => x.r && x.r.n > 0);
  if (!mine.length) return null;
  return {
    label,
    small: mine.some((x) => x.r.n < SMALL_SAMPLE),
    chance: mine.reduce((s, x) => s + x.r.chance, 0) / mine.length,
    bars: mine.map(({ m, r }) => ({
      color: modelColor(m.model), value: r.accuracy, text: `${r.k}/${r.n}`, ci: `(${range(r.ci_low, r.ci_high)})`,
    })),
  };
}

function panels(view, rows, models) {
  const families = [...new Set(rows.map((r) => r.family))];
  if (view === "overall") {
    return [{ groups: families.map((f) => group(rows, models, (r) => r.family === f, FAMILY[f])).filter(Boolean) }];
  }
  if (view === "subtype") {
    return [{ groups: SUBTYPE_ORDER.map((s) => group(rows, models, (r) => r.subtype === s, SUBTYPE[s])).filter(Boolean) }];
  }
  return families.map((f) => ({
    title: FAMILY[f],
    groups: DIFFICULTY.map((d) => group(rows, models, (r) => r.family === f && r.difficulty === d, cap(d))).filter(Boolean),
  }));
}

export default function ScoresTab({ run, models, overview, unreviewed }) {
  const [view, setView] = useState("overall");
  const q = useAccuracy(run, GROUP_BY[view]);
  const shown = models.filter((m) => !m.partial);
  return (
    <Card flush>
      <header className="card-head" style={{ padding: "12px 18px" }}>
        <Segmented options={VIEWS} value={view} onChange={setView} label="View" />
        <ModelLegend models={models} />
      </header>
      <Async q={q}>{(d) => {
        const list = panels(view, d.rows, shown);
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