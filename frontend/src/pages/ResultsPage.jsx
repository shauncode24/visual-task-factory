import { useAudit, useOverview, useSummary } from "../api/hooks";
import { useParam } from "../lib/useParam";
import { useRunParam } from "../lib/useRunParam";
import { Async } from "../components/ui/States";
import PageHeader from "../components/layout/PageHeader";
import RunSelector from "../components/layout/RunSelector";
import ScoresTab from "../components/results/ScoresTab";
import PerceptionTab from "../components/results/PerceptionTab";
import FactorsTab from "../components/results/FactorsTab";
import BreakpointsTab from "../components/results/BreakpointsTab";
import HallucinationTab from "../components/results/HallucinationTab";
import ReliabilityTab from "../components/results/ReliabilityTab";

const TABS = [
  { id: "scores", label: "Scores" }, { id: "perception", label: "Perception vs reasoning" },
  { id: "factors", label: "Visual factors" }, { id: "breakpoints", label: "Breakpoints" },
  { id: "hallucination", label: "Hallucination" }, { id: "reliability", label: "Reliability cards" },
];

export default function ResultsPage() {
  const [run] = useRunParam();
  const [tab, setTab] = useParam("tab", "scores");
  const summary = useSummary(run);
  const overview = useOverview(run);
  const audit = useAudit(run);
  return (
    <>
      <PageHeader title="Results" right={<RunSelector />} />
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={`tab${tab === t.id ? " on" : ""}`} onClick={() => setTab(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      <Async q={summary}>{(s) => {
        const models = s.models;
        const ctx = { run, models, overview: overview.data, unreviewed: audit.data?.unreviewed };
        return (
          <>
            {tab === "scores" && <ScoresTab {...ctx} />}
            {tab === "perception" && <PerceptionTab {...ctx} />}
            {tab === "factors" && <FactorsTab {...ctx} />}
            {tab === "breakpoints" && <BreakpointsTab {...ctx} />}
            {tab === "hallucination" && <HallucinationTab {...ctx} />}
            {tab === "reliability" && <ReliabilityTab {...ctx} />}
          </>
        );
      }}</Async>
    </>
  );
}