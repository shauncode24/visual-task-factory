import Card from "../ui/Card";
import { OutcomeLegend } from "../ui/Outcome";
import AnswerGrid from "./AnswerGrid";
import ImageStepper from "./ImageStepper";

export default function AnswersCard({ run, planned, images }) {
  return (
    <Card num={2} title="Answers" flush>
      <div className="answers">
        <AnswerGrid id={run.id} models={run.models} total={planned?.evaluate_calls_per_model ?? 0} />
        <aside className="newest">
          <span className="muted">Images</span>
          <ImageStepper images={images} />
        </aside>
      </div>
      <div className="answers-foot"><OutcomeLegend /></div>
    </Card>
  );
}