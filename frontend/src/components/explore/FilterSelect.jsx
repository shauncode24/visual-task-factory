import { useSearchParams } from "react-router-dom";

/** One filter: reads and writes its value in the URL and resets the page. */
export default function FilterSelect({ name, label, options }) {
  const [sp, setSp] = useSearchParams();
  const set = (v) => {
    const n = new URLSearchParams(sp);
    if (v) n.set(name, v); else n.delete(name);
    n.delete("page");
    setSp(n);
  };
  return (
    <label className="text-sm text-muted">
      {label}
      <select value={sp.get(name) ?? ""} onChange={(e) => set(e.target.value)}
        className="mt-1 block rounded border border-border bg-surface px-3 py-2 text-ink">
        <option value="">All</option>
        {options.map((o) => {
          const v = typeof o === "string" ? o : o.value;
          return <option key={v} value={v}>{typeof o === "string" ? o : o.label}</option>;
        })}
      </select>
    </label>
  );
}