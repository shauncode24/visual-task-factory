export const SMALL_SAMPLE = 20;
export const pct = (v) => (v == null ? "–" : `${Math.round(100 * v)}%`);
export const range = (lo, hi) => `${Math.round(100 * lo)}–${Math.round(100 * hi)}`;
export const when = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "–";
export const signed = (n) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(Math.round(n))}`;
export const short = (label) => String(label).split(" ")[0];