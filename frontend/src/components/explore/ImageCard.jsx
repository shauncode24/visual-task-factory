import { Link } from "react-router-dom";
import Badge from "../ui/Badge";
import AnswerMarks from "./AnswerMarks";

export default function ImageCard({ card, run }) {
  const body = (
    <div className="h-full rounded-lg border border-border bg-surface p-3 hover:border-accent">
      {card.image_url && <img src={card.image_url} alt={card.subtype_label} loading="lazy" className="w-full rounded" />}
      <div className="mt-3 flex flex-wrap gap-1">
        <Badge>{card.subtype_label}</Badge>
        <Badge>{card.difficulty}</Badge>
        {card.factor !== "clean" && <Badge tone="warn">{card.factor_label}</Badge>}
        {card.needs_review && <Badge tone="bad">needs review</Badge>}
      </div>
      {card.rejected ? <p className="mt-2 text-xs text-bad">{card.reject_reason}</p> : (<>
        <p className="mt-2 text-sm">{card.question}</p>
        <p className="mt-1 text-xs text-muted">Correct: {String(card.expected)}</p>
        <div className="mt-3"><AnswerMarks answers={card.answers} /></div>
      </>)}
    </div>
  );
  return card.question_id ? <Link to={`/item/${card.question_id}?run=${run}`}>{body}</Link> : body;
}