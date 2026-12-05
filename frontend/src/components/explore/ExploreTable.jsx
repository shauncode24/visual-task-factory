import { Link } from "react-router-dom";
import AnswerMarks from "./AnswerMarks";

export default function ExploreTable({ items, run }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-muted"><tr>
        <th className="py-2">Image</th><th>Question</th><th>Correct</th><th>Details</th><th>Answers</th>
      </tr></thead>
      <tbody>
        {items.map((c) => (
          <tr key={c.scene_id} className="border-t border-border align-top">
            <td className="py-2">{c.image_url && <img src={c.image_url} alt="" loading="lazy" className="w-24 rounded" />}</td>
            <td>{c.question_id ? <Link className="text-accent hover:underline" to={`/item/${c.question_id}?run=${run}`}>{c.question}</Link> : c.reject_reason}</td>
            <td>{String(c.expected ?? "")}</td>
            <td className="text-muted">{c.subtype_label}, {c.difficulty}, {c.factor_label}</td>
            <td className="w-48"><AnswerMarks answers={c.answers} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}