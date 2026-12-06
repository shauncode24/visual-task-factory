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

const ABOUT = {
  scores: "Share of questions each model answered correctly from the image. Bars start at zero; whiskers are 95% intervals and n is the number of questions. Failed API calls are never counted as wrong.",
  perception: "The same question asked with the image and with the exact data as text. If a model fails from the image but not from text, it misread the picture (perception); if it fails both ways, it reasoned wrongly.",
  factors: "Each row redraws the same data with one visual change (gridlines, labels, compression...). The dot is the change in accuracy against the clean image; a bar crossing zero means no clear effect.",
  breakpoints: "An adaptive search that makes one thing harder until the model starts failing. The breakpoint is the difficulty where it stops being reliable; \"never failed\" means its limit was not found.",
  hallucination: "Control questions (answerable, should pass) and unanswerable ones (the right answer is to say it cannot be told). Invented answers to unanswerable questions count as hallucination.",
  reliability: "A one-page verdict per model: where it can be trusted, where not, and why. Ratings come from the 95% interval on each skill, so a small sample cannot earn a strong rating.",
};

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
      {ABOUT[tab] && <p className="tab-about muted">{ABOUT[tab]}</p>}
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