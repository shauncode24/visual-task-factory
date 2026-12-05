const FILL = { done: "bg-good", running: "bg-accent", failed: "bg-bad", waiting: "bg-border" };

export default function StageBar({ stages }) {
  return (
    <ol className="grid gap-4" style={{ gridTemplateColumns: `repeat(${Math.max(stages.length, 1)}, minmax(0, 1fr))` }}>
      {stages.map((s) => {
        const share = s.status === "done" ? 100 : s.total ? Math.min(100, (100 * (s.done ?? 0)) / s.total) : s.status === "running" ? 15 : 0;
        return (
          <li key={s.id}>
            <div className="h-2 rounded bg-border">
              <div className={`h-2 rounded ${FILL[s.status]}`} style={{ width: `${share}%` }} />
            </div>
            <p className="mt-2 text-sm font-medium">{s.label}</p>
            <p className="text-xs text-muted">{s.total != null ? `${s.done ?? 0} of ${s.total}` : s.status}</p>
            {s.detail && <p className="mt-1 text-xs text-muted">{s.detail}</p>}
          </li>
        );
      })}
    </ol>
  );
}