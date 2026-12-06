import { useBreakpoints } from "../../api/hooks";
import Card from "../ui/Card";
import Segmented from "../ui/Segmented";
import { Async, Empty } from "../ui/States";
import LineChart from "./LineChart";
import ModelLegend from "./ModelLegend";
import { modelColor } from "../../lib/color";
import { short } from "../../lib/format";
import { KNOB, KNOB_CHANCE } from "../../lib/labels";
import { fmt, fraction, note } from "../../lib/breakpoints";
import BreakpointReplay from "./BreakpointReplay";
import { exploreLink } from "../../lib/links";
import { useParam } from "../../lib/useParam";

export default function BreakpointsTab({ run, models }) {
  const q = useBreakpoints(run);
  const [knob, setKnob] = useParam("knob");
  return (
    <Async q={q}>{(bp) => {
      const cur = bp.knobs.find((k) => k.id === knob) ?? bp.knobs[0];
      if (!cur) return <Card><Empty title="No breakpoints" text="This run did not look for breakpoints." /></Card>;
      const levels = cur.levels_easy_to_hard;
      const trials = bp.trials.filter((t) => t.knob === cur.id);
      const ids = [...new Set(trials.map((t) => t.model))];
      const labelOf = (id) => short(models.find((m) => m.model === id)?.label ?? id);
      const series = ids.map((id, i) => ({
        id, color: modelColor(id), shape: i % 2 ? "square" : "circle", label: labelOf(id),
        to: exploreLink(run, { model: id, role: "staircase", knob: cur.id }),
        points: levels.map((l) => {
          const at = trials.filter((t) => t.model === id && t.level === l);
          return at.length ? { v: at.filter((t) => t.correct).length / at.length, k: at.filter((t) => t.correct).length, n: at.length } : null;
        }),
      }));
      const notes = ids.map((id) => {
        const row = bp.rows.find((r) => r.knob === cur.id && r.model === id);
        if (!row) return null;
        const n = note(row, labelOf(id), cur.unit);
        return { ...n, frac: n.at != null ? fraction(levels, n.at) : null };
      }).filter(Boolean);
      const legend = ids.map((id) => ({ model: id, label: labelOf(id) }));
      return (
        <Card flush>
          <header className="card-head" style={{ padding: "12px 18px" }}>
            <Segmented options={bp.knobs.map((k) => ({ id: k.id, label: KNOB[k.id] ?? k.label }))} value={cur.id} onChange={setKnob} label="Breakpoint" />
            <ModelLegend models={legend} chance guess={false} />
          </header>
          <div className="chart-pad">
            <LineChart series={series} count={levels.length} notes={notes}
              chance={KNOB_CHANCE[cur.id] || null}
              easy={`${fmt(cur.unit, levels[0])} (easy)`} hard={`${fmt(cur.unit, levels[levels.length - 1])} (hard)`}
              title={KNOB[cur.id] ?? cur.label} />
          </div>
          <BreakpointReplay key={cur.id} run={run} knob={cur} trials={trials} rows={bp.rows} ids={ids} labelOf={labelOf} />
        </Card>
      );
    }}</Async>
  );
}