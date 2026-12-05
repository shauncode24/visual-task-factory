import Badge from "../ui/Badge";
import ModelDot from "../ui/ModelDot";

export default function AnswerMarks({ answers }) {
  return (
    <ul className="space-y-1 text-xs">
      {answers.map((a) => (
        <li key={a.model} className="flex items-center justify-between gap-2">
          <ModelDot model={a.model} label={a.model_label} />
          {a.status === "api_error" ? <Badge tone="warn">Failed call</Badge>
            : <Badge tone={a.correct ? "good" : "bad"}>{a.correct ? "Right" : "Wrong"}</Badge>}
        </li>
      ))}
    </ul>
  );
}