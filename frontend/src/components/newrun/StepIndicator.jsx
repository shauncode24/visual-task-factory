export default function StepIndicator({ steps, current }) {
  return (
    <ol className="flex gap-4">
      {steps.map((s, i) => (
        <li key={s} className={`flex items-center gap-2 text-sm ${i === current ? "font-semibold text-ink" : "text-muted"}`}>
          <span className={`grid h-6 w-6 place-items-center rounded-full text-xs ${i <= current ? "bg-accent text-accent-ink" : "bg-border"}`}>
            {i + 1}
          </span>
          {s}
        </li>
      ))}
    </ol>
  );
}