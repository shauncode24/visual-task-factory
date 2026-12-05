/** Turns a results section's `examples` filter into an Explore link. */
export function exploreLink(run, examples) {
  const p = new URLSearchParams({ run });
  for (const [k, v] of Object.entries(examples)) {
    if (k === "changed") { if (v) p.set("factor", "changed"); continue; }
    p.set(k, String(v));
  }
  return `/explore?${p.toString()}`;
}