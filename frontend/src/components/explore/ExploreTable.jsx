import { Link } from "react-router-dom";
import AnswerMarks from "./AnswerMarks";
import { cap } from "../../lib/labels";

export default function ExploreTable({ items, run, models, page }) {
  const offset = (page.page - 1) * page.page_size;
  const ids = items.map((c) => c.question_id);
  return (
    <div className="etable">
      <table>
        <thead><tr><th>Image</th><th>Question</th><th>Correct</th><th>Details</th><th>Answers</th></tr></thead>
        <tbody>
          {items.map((c, i) => (
            <tr key={c.scene_id}>
              <td>{c.image_url && <img src={c.image_url} alt="" loading="lazy" />}</td>
              <td>{c.question_id
                ? <Link to={{ pathname: `/item/${c.question_id}`, search: `?run=${run}` }} state={{ ids, index: i, offset, total: page.total }}>{c.question}</Link>
                : <span style={{ color: "var(--bad)" }}>{c.reject_reason}</span>}</td>
              <td>{String(c.expected ?? "")}</td>
              <td className="muted">{c.subtype_label}, {cap(c.difficulty)}, {c.factor_label}</td>
              <td>{!c.rejected && <AnswerMarks answers={c.answers} models={models} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}