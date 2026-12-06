const round1 = (v) => Math.round(v * 10) / 10;
export const fmt = (unit, v) => (unit.startsWith("%") ? `${round1(v)}%` : `${round1(v)} ${unit}`);

/** Fractional position of a value among levels listed from easy to hard (either direction). */
export function fraction(levels, v) {
  for (let i = 0; i < levels.length - 1; i++) {
    const a = levels[i], b = levels[i + 1];
    if ((v - a) * (v - b) <= 0) return i + (v - a) / (b - a);
  }
  return null;
}

function describe(row, label, unit) {
  if (row.status.startsWith("never failed")) return { text: `${label} ${row.correct}/${row.trials}, never failed` };
  if (row.status.startsWith("indistinguishable")) return { text: `${label} near chance, no threshold` };
  if (row.threshold == null) return { text: `${label}: no threshold found` };
  const weak = row.status.startsWith("weak");
  return { text: weak ? `${label} ${fmt(unit, row.threshold)}, weak evidence` : `${label} threshold ${fmt(unit, row.threshold)}`, dotted: weak, at: row.threshold };
}

/** One sentence about a breakpoint search; `at` is the threshold when there is one. */
export function note(row, label, unit) {
  const out = describe(row, label, unit);
  // "never failed" already states its count; the others get the number of trials.
  return row.status.startsWith("never failed") ? out : { ...out, text: `${out.text} (${row.trials} trials)` };
}
