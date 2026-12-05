import Outcome from "../ui/Outcome";
import { outcomeOf } from "../../lib/outcome";

/** One mark per model, in the same order everywhere. */
export default function AnswerMarks({ answers, models }) {
  const order = models ?? answers.map((a) => a.model);
  return (
    <div className="marks">
      {order.map((m) => <Outcome key={m} kind={outcomeOf(answers.find((a) => a.model === m))} />)}
    </div>
  );
}