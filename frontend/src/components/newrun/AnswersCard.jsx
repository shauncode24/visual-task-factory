import Card from "../ui/Card";
import { OutcomeLegend } from "../ui/Outcome";
import AnswerGrid from "./AnswerGrid";
import { SUBTYPE, FACTOR } from "../../lib/labels";

export default function AnswersCard({ run, planned, images }) {
  const newest = images[0];
  return (
    <Card num={2} title="Answers" flush>
      <div className="answers">
        <AnswerGrid id={run.id} models={run.models} total={planned?.evaluate_calls_per_model ?? 0} />
        <aside className="newest">
          <span className="muted">Newest image</span>
          {newest?.image_url ? (
            <>
              <div className="frame"><img src={newest.image_url} alt="" /></div>
              <p className="cap muted">{SUBTYPE[newest.subtype] ?? newest.subtype} · {FACTOR[newest.factor] ?? newest.factor}</p>
            </>
          ) : <p className="cap muted">No images yet.</p>}
        </aside>
      </div>
      <div className="answers-foot"><OutcomeLegend /></div>
    </Card>
  );
}