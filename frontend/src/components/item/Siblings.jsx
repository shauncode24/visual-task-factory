import { Link } from "react-router-dom";
import Card from "../ui/Card";
import AnswerMarks from "../explore/AnswerMarks";

export default function Siblings({ siblings, run }) {
  if (siblings.length < 2) return null;
  return (
    <Card>
      <h2>The same data with one thing changed</h2>
      <p className="mb-4 mt-1 text-sm text-muted">Same question and correct answer. Any difference in results comes from the change.</p>
      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {siblings.map((s) => {
          const inner = (
            <div className={`rounded border p-2 ${s.current ? "border-accent" : "border-border"}`}>
              {s.image_url && <img src={s.image_url} alt={s.factor_label} loading="lazy" className="w-full rounded" />}
              <p className="mt-2 text-xs font-medium">{s.factor_label}</p>
              <div className="mt-1"><AnswerMarks answers={s.answers} /></div>
            </div>
          );
          return s.question_id && !s.current
            ? <Link key={s.scene_id} to={`/item/${s.question_id}?run=${run}`}>{inner}</Link>
            : <div key={s.scene_id}>{inner}</div>;
        })}
      </div>
    </Card>
  );
}