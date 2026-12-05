const TONES = {
  primary: "bg-accent text-accent-ink hover:opacity-90",
  ghost: "border border-border bg-surface text-ink hover:bg-bg",
  danger: "border border-bad text-bad hover:bg-bad/10",
};

export default function Button({ tone = "ghost", className = "", ...p }) {
  return <button {...p}
    className={`rounded px-4 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-40 ${TONES[tone]} ${className}`} />;
}