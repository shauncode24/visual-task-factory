import { Link } from "react-router-dom";
import Card from "../ui/Card";
import Badge from "../ui/Badge";
import { Empty } from "../ui/States";

export default function LiveFeed({ images, answers }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <h2 className="mb-4">Newest images</h2>
        {images.length === 0 ? <Empty text="No images yet." /> : (
          <div className="grid grid-cols-3 gap-3">
            {images.map((i) => i.image_url && (
              <div key={i.scene_id}>
                <img src={i.image_url} alt={i.subtype} loading="lazy"
                  className={`w-full rounded border ${i.accepted ? "border-border" : "border-bad"}`} />
                <p className="mt-1 text-xs text-muted">{i.accepted ? i.factor : i.reject_reason}</p>
              </div>
            ))}
          </div>
        )}
      </Card>
      <Card>
        <h2 className="mb-4">Newest answers</h2>
        {answers.length === 0 ? <Empty text="No answers yet." /> : (
          <ul className="space-y-3 text-sm">
            {answers.map((a) => (
              <li key={a.response_id} className="flex items-start justify-between gap-3">
                <Link to={`/item/${a.question_id}`} className="hover:underline">
                  <span className="text-muted">{a.model_label}:</span> {a.question}
                  <span className="block text-xs text-muted">answered {String(a.answer ?? "nothing")}, correct is {String(a.expected)}</span>
                </Link>
                {a.status === "api_error" ? <Badge tone="warn">Failed call</Badge>
                  : <Badge tone={a.correct ? "good" : "bad"}>{a.correct ? "Right" : "Wrong"}</Badge>}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}