export default function Details({ summary, children, onToggle }) {
  return (
    <details onToggle={(e) => onToggle?.(e.target.open)}>
      <summary className="cursor-pointer text-sm font-medium text-muted hover:text-ink">{summary}</summary>
      <div className="mt-3">{children}</div>
    </details>
  );
}