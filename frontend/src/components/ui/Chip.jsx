export default function Chip({ on, onClick, children }) {
  return (
    <button type="button" onClick={onClick}
      className={`rounded-full border px-3 py-1 text-sm ${on ? "border-accent bg-accent text-accent-ink" : "border-border bg-surface text-ink"}`}>
      {children}
    </button>
  );
}