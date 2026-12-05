import { useSummary } from "../api/hooks";
import { Async } from "../components/ui/States";
import PageHeader from "../components/ui/PageHeader";
import RunSelector from "../components/layout/RunSelector";
import ResultSection from "../components/results/ResultSection";
import { useRunParam } from "../lib/useRunParam";

export default function ResultsPage() {
  const [run] = useRunParam();
  const q = useSummary(run);
  return (
    <>
      <PageHeader title="Results" lead="Five questions, answered from the stored answers of this run."
        right={<RunSelector />} />
      <Async q={q}>{(s) => (
        <div className="space-y-8">
          {s.sections.map((sec) => <ResultSection key={sec.id} run={run} section={sec} />)}
        </div>
      )}</Async>
    </>
  );
}