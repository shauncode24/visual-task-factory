import Card from "../ui/Card";
import Badge from "../ui/Badge";
import Details from "../ui/Details";
import ModelDot from "../ui/ModelDot";

const VERDICT = {
  right: ["good", "Right"], wrong: ["bad", "Wrong"],
  no_answer: ["warn", "Failed call (not counted)"], not_asked: ["neutral", "Not asked"],
};

export default function ModelAnswers({ models }) {
  return (
    <Card>
      <h2 className="mb-4">What each model said</h2>
      <div className="space-y-6">
        {models.map((m) => {
          const [tone, text] = VERDICT[m.verdict];
          const latest = m.attempts.filter((a) => a.condition === "image").at(-1);
          return (
            <div key={m.model}>
              <div className="flex items-center gap-3">
                <ModelDot model={m.model} label={m.model_label} /><Badge tone={tone}>{text}</Badge>
                {latest && <span className="text-sm">Answered: <strong>{String(latest.answer ?? "nothing readable")}</strong></span>}
              </div>
              {m.why && <p className="mt-2 text-sm text-muted">{m.why}</p>}
              <div className="mt-2 space-y-2">
                {m.attempts.map((a) => (
                  <Details key={a.response_id} summary={`Attempt ${a.attempt + 1}, ${a.condition === "image" ? "from the image" : "from text only"} (${a.status})`}>
                    <p className="text-sm text-muted">Graded: {a.graded_by}. {a.latency_ms ?? "?"} ms.</p>
                    <p className="mt-2 text-xs font-medium">Exact prompt{a.image_sent ? " (plus the image)" : ""}</p><pre>{a.prompt}</pre>
                    <p className="mt-2 text-xs font-medium">Raw reply</p><pre>{a.raw_reply ?? a.error ?? "No reply"}</pre>
                  </Details>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}