import { Link } from "react-router-dom";
import Tag from "../ui/Tag";
import AnswerMarks from "./AnswerMarks";
import { cap } from "../../lib/labels";

export default function ImageCard({ card, run, models, nav }) {
  const title = `${card.subtype_label} · ${cap(card.difficulty)}${card.factor !== "clean" ? ` · ${card.factor_label}` : ""}`;
  const body = (
    <>
      <div className="icard-img">{card.image_url && <img src={card.image_url} alt={title} loading="lazy" />}</div>
      <div className="icard-foot">
        <div className="icard-title">
          <span>{title}</span>
          {card.needs_review && <Tag tone="ink">Needs review</Tag>}
        </div>
        {!card.rejected && <AnswerMarks answers={card.answers} models={models} />}
      </div>
      {card.rejected && <p className="reject">{card.reject_reason}</p>}
    </>
  );
  return card.question_id
    ? <Link className="icard" to={{ pathname: `/item/${card.question_id}`, search: `?run=${run}` }} state={nav}>{body}</Link>
    : <div className="icard">{body}</div>;
}