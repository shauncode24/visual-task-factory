const TONES = {
  good: "bg-good/10 text-good", bad: "bg-bad/10 text-bad",
  warn: "bg-warn/10 text-warn", neutral: "bg-border text-muted",
};

export default function Badge({ tone = "neutral", children }) {
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}>{children}</span>;
}