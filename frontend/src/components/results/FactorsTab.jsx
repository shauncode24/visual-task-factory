import { useFactors } from "../../api/hooks";
import Card from "../ui/Card";
import { Async, Empty } from "../ui/States";
import ForestPlot from "./ForestPlot";
import { FACTOR, FAMILY } from "../../lib/labels";
import { exploreLink } from "../../lib/links";

export default function FactorsTab({ run, models }) {
  const q = useFactors(run);
  return (
    <Async q={q}>{(d) => {
      const rows = d.rows.filter((r) => models.some((m) => m.model === r.model && !m.partial));
      if (!rows.length) return <Card title="Visual changes"><Empty title="No comparison" text="This run did not compare visual changes." /></Card>;
      const clear = rows.filter((r) => r.p_holm != null && r.p_holm < 0.05);
      const list = (clear.length ? clear : [...rows].sort((a, b) => a.delta - b.delta).slice(0, 6)).map((r) => ({
        key: `${r.family}${r.model}${r.factor}`,
        title: FACTOR[r.factor] ?? r.factor,
        sub: `${FAMILY[r.family]} · ${models.find((m) => m.model === r.model)?.label.split(" ")[0] ?? r.model} · ${r.n_pairs} pairs`,
        model: r.model, delta: 100 * r.delta, lo: 100 * r.ci_low, hi: 100 * r.ci_high,
        clear: r.p_holm != null && r.p_holm < 0.05, p: r.p_holm,
        to: exploreLink(run, { model: r.model, family: r.family, role: "main", factor: r.factor }),
      }));
      return (
        <Card title="Visual changes" right={<span className="muted">{clear.length ? "Clear effects shown" : "Largest drops shown"}</span>} flush>
          <ForestPlot rows={list} />
        </Card>
      );
    }}</Async>
  );
}