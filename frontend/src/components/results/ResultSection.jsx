import { Link } from "react-router-dom";
import Card from "../ui/Card";
import AccuracyChart from "./AccuracyChart";
import SeeingChart from "./SeeingChart";
import FactorsTable from "./FactorsTable";
import BreakpointChart from "./BreakpointChart";
import InventionTable from "./InventionTable";
import { exploreLink } from "../../lib/exploreLink";

const CHARTS = {
  accuracy: AccuracyChart, seeing: SeeingChart, factors: FactorsTable,
  breakpoints: BreakpointChart, invention: InventionTable,
};

export default function ResultSection({ run, section }) {
  const Chart = CHARTS[section.id];
  return (
    <Card>
      <h2>{section.title}</h2>
      {section.answers.map((a) => <p key={a} className="mt-2">{a}</p>)}
      {Chart && <div className="mt-6"><Chart rows={section.rows} run={run} /></div>}
      {section.notes.map((n) => <p key={n} className="mt-3 text-sm italic text-muted">{n}</p>)}
      <Link to={exploreLink(run, section.examples)} className="mt-5 inline-block text-sm font-medium text-accent hover:underline">
        See the examples
      </Link>
    </Card>
  );
}