const COLOR = { right: "#0e5f5a", wrong: "#b53a1b", unreadable: "#6b3fa0", failed: "#3b3b38", waiting: "#8d8a82" };
export const OUTCOME_LABEL = {
  right: "Correct", wrong: "Incorrect", unreadable: "Unreadable or refused",
  failed: "Call failed", waiting: "Waiting",
};

export default function Outcome({ kind, size = 18 }) {
  const c = COLOR[kind];
  const shape = {
    right: <circle cx="10" cy="10" r="8" fill={c} />,
    wrong: <path d="M10 1.2 18.8 10 10 18.8 1.2 10Z" fill={c} />,
    unreadable: <path d="M10 2.6 18 17H2Z" fill="none" stroke={c} strokeWidth="2" strokeLinejoin="round" />,
    failed: <g fill="none" stroke={c} strokeWidth="1.8"><rect x="2.5" y="3" width="15" height="14" rx="2" /><path d="M6 8h8" /></g>,
    waiting: <circle cx="10" cy="10" r="7.5" fill="none" stroke={c} strokeWidth="1.6" strokeDasharray="3 2.6" />,
  }[kind];
  return (
    <svg className="outcome" width={size} height={size} viewBox="0 0 20 20" role="img" aria-label={OUTCOME_LABEL[kind]}>
      <title>{OUTCOME_LABEL[kind]}</title>{shape}
    </svg>
  );
}

export function OutcomeLegend() {
  return (
    <ul className="legend-row">
      {Object.keys(OUTCOME_LABEL).map((k) => (
        <li key={k} className="lg"><Outcome kind={k} />{OUTCOME_LABEL[k]}</li>
      ))}
    </ul>
  );
}