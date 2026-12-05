export default function StepWhat({ families, value, onChange }) {
  const toggle = (id) =>
    onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  return (
    <div>
      <h2>What do you want to test?</h2>
      <p className="mt-1 text-muted">Pick one or both. Each uses images with a known correct answer.</p>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        {families.map((f) => (
          <button key={f.id} type="button" onClick={() => toggle(f.id)}
            className={`rounded-lg border p-5 text-left ${value.includes(f.id) ? "border-accent bg-accent/5" : "border-border"}`}>
            <p className="font-medium">{f.label}</p>
            <p className="mt-1 text-sm text-muted">{f.subtypes.map((s) => s.label).join(", ")}</p>
          </button>
        ))}
      </div>
    </div>
  );
}