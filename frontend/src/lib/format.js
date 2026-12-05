export const pct = (v) => (v == null ? "-" : `${Math.round(100 * v)}%`);
export const interval = (lo, hi) => `${pct(lo)} to ${pct(hi)}`;
export const points = (d) => `${d > 0 ? "+" : ""}${Math.round(100 * d)} points`;
export const when = (iso) => (iso ? new Date(iso).toLocaleString() : "-");
export const SMALL_SAMPLE = 20;