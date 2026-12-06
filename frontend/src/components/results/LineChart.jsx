import { useNavigate } from "react-router-dom";
import { useWidth } from "../../lib/useWidth";

const PAD = { l: 62, r: 22, t: 30, b: 62 }, H = 320;

export default function LineChart({ series, count, notes, chance, easy, hard, title }) {
  const [ref, w] = useWidth();
  const go = useNavigate();
  const x = (i) => PAD.l + (i / Math.max(count - 1, 1)) * (w - PAD.l - PAD.r);
  const y = (v) => PAD.t + (1 - v) * H;
  return (
    <div ref={ref} className="lchart">
      {w > 0 && (
        <svg width={w} height={PAD.t + H + PAD.b}>
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <g key={t}>
              <line x1={PAD.l} x2={w - PAD.r} y1={y(t)} y2={y(t)} stroke={t === 0 ? "#2a2a28" : "#e5e3dd"} strokeWidth={t === 0 ? 1.5 : 1} />
              <text className="ytick" x={PAD.l - 14} y={y(t) + 4} textAnchor="end">{t * 100}%</text>
            </g>
          ))}
          {chance != null && (
            <g>
              <line x1={PAD.l} x2={w - PAD.r} y1={y(chance)} y2={y(chance)} stroke="#161614" strokeWidth="1.6" strokeDasharray="5 4" />
              <text x={w - PAD.r} y={y(chance) - 8} textAnchor="end">Chance {Math.round(chance * 100)}%</text>
            </g>
          )}
          {notes.filter((n) => n.frac != null).map((n, i) => (
            <line key={i} x1={x(n.frac)} x2={x(n.frac)} y1={y(1)} y2={y(0)} stroke="#161614" strokeWidth="2" strokeDasharray={n.dotted ? "2 4" : undefined} />
          ))}
          {series.map((s) => {
            const pts = s.points.map((p, i) => (p == null ? null : [x(i), y(p.v), p])).filter(Boolean);
            return (
              <g key={s.id} className={s.to ? "bar-link" : undefined} onClick={s.to ? () => go(s.to) : undefined}>
                <polyline points={pts.map(([px, py]) => `${px},${py}`).join(" ")} fill="none" stroke={s.color} strokeWidth="3" />
                {pts.map(([px, py, p], i) => (
                  <g key={i}>
                    <title>{`${s.label ?? s.id}: ${p.k}/${p.n} correct`}</title>
                    {s.shape === "square"
                      ? <rect x={px - 5.5} y={py - 5.5} width="11" height="11" fill={s.color} />
                      : <circle cx={px} cy={py} r="5.5" fill={s.color} />}
                  </g>
                ))}
              </g>
            );
          })}
          {notes.map((n, i) => (
            <text key={i} className="note" y={y(1) + 22 + i * 20}
              x={n.frac != null ? x(n.frac) - 10 : w / 2.4} textAnchor={n.frac != null ? "end" : "middle"}>{n.text}</text>
          ))}
          <text x={PAD.l} y={PAD.t + H + 34}>{easy}</text>
          <text className="xtitle" x={(PAD.l + w - PAD.r) / 2} y={PAD.t + H + 34} textAnchor="middle">{title}</text>
          <text x={w - PAD.r} y={PAD.t + H + 34} textAnchor="end">{hard}</text>
        </svg>
      )}
    </div>
  );
}