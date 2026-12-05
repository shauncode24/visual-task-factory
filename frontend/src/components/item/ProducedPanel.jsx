function sourceSummary(spec) {
  if (!spec) return "Not stored";
  if (spec.series) return `${spec.title}: ${Object.keys(spec.series).length} series, ${spec.categories.length} categories`;
  if (spec.shapes) return `${spec.shapes.length} shapes on a ${spec.canvas_width} × ${spec.canvas_height} canvas`;
  return "Stored";
}

export default function ProducedPanel({ item }) {
  const [settings, source, check, , prompt] = item.steps;
  const wrong = item.models.find((m) => m.verdict === "wrong") ?? item.models[0];
  const reply = wrong?.attempts.filter((a) => a.condition === "image").at(-1);
  const checkText = check.data.accepted ? "Passed" : check.data.reject_reason || "Failed";
  return (
    <div className="produced">
      <div className="kv"><span className="k">Settings and seed</span><span className="v plain">{settings.data.dataset}, seed {settings.data.seed}</span></div>
      <div className="kv"><span className="k">Source data</span><span className="v plain">{sourceSummary(source.data.spec)}</span></div>
      <div className="kv"><span className="k">Image check</span><span className="v plain">{checkText}</span></div>
      <div className="kv"><span className="k">Computed answer</span><span className="v plain">{String(item.expected)}</span></div>
      <div className="kv"><span className="k">Exact prompt</span><pre className="mono">{prompt.data.image_prompt}</pre></div>
      <div className="kv">
        <span className="k">Raw reply{wrong ? ` (${wrong.model_label})` : ""}</span>
        <pre className="mono">{reply?.raw_reply ?? reply?.error ?? "No reply"}</pre>
      </div>
    </div>
  );
}