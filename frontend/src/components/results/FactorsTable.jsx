import { SMALL_SAMPLE, interval, points } from "../../lib/format";
import Badge from "../ui/Badge";

export default function FactorsTable({ rows }) {
  if (!rows.length) return null;
  const anyClear = rows.some((r) => r.clear);
  const list = anyClear ? rows.filter((r) => r.clear)
    : [...rows].sort((a, b) => a.delta - b.delta).slice(0, 6);
  return (
    <div>
      {!anyClear && <p className="mb-3 text-sm text-muted">Largest observed drops below. These are leads for a bigger study, not findings.</p>}
      <table className="w-full text-left text-sm">
        <thead className="text-muted"><tr>
          <th className="py-2">Visual change</th><th>Model</th><th>Change in accuracy</th><th>Pairs</th><th>p (Holm)</th><th />
        </tr></thead>
        <tbody>
          {list.map((r) => (
            <tr key={r.family + r.model + r.factor} className="border-t border-border">
              <td className="py-2">{r.factor_label} <span className="text-muted">({r.family})</span></td>
              <td>{r.model_label}</td>
              <td>{points(r.delta)} <span className="text-muted">({interval(r.ci_low, r.ci_high)})</span></td>
              <td>{r.n_pairs}</td>
              <td>{r.p_holm?.toPrecision(2)}</td>
              <td>{r.clear ? <Badge tone="good">clear effect</Badge> : <Badge>not significant</Badge>}
                {r.n_pairs < SMALL_SAMPLE && <> <Badge tone="warn">small sample</Badge></>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}