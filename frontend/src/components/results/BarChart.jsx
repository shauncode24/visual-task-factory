import { Link, useNavigate } from "react-router-dom";
import { useWidth } from "../../lib/useWidth";
import Tag from "../ui/Tag";

const TOP = 30, H = 250, GUTTER = 56;
const label = (v) => `${Math.round(v * 100)}%`;

/**
 * groups: [{ label, small, chance, bars: [{ color, value, lo, hi, outlined, text, ci, to }] }]
 * Hand-drawn SVG so axis, bars and guessing lines match the design exactly.
 * Bars start at zero; `lo`/`hi` draw the 95% range; `to` opens the items behind a bar.
 */
export default function BarChart({ groups, title }) {
  const [ref, w] = useWidth();
  const go = useNavigate();
  const slot = Math.max(w - GUTTER, 0) / Math.max(groups.length, 1);
  const y = (v) => TOP + (1 - v) * H;
  return (
    <div className="bchart" ref={ref}>
      {title && <h3 className="bchart-title">{title}</h3>}
      {w > 0 && (
        <svg width={w} height={TOP + H + 2}>
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <g key={t}>
              <line x1={GUTTER} x2={w} y1={y(t)} y2={y(t)} stroke={t === 0 ? "#2a2a28" : "#e5e3dd"} strokeWidth={t === 0 ? 1.5 : 1} />
              <text className="axis" x={GUTTER - 14} y={y(t) + 4} textAnchor="end">{t * 100}%</text>
            </g>
          ))}
          {groups.map((g, gi) => {
            const n = g.bars.length;
            const bw = Math.min(84, slot / (n + 1.6)), gap = 5;
            const total = n * bw + (n - 1) * gap;
            const x0 = GUTTER + gi * slot + (slot - total) / 2;
            return (
              <g key={gi}>
                {g.bars.map((b, bi) => {
                  const x = x0 + bi * (bw + gap), top = y(b.value), mid = x + bw / 2;
                  const whisker = b.lo != null && b.hi != null;
                  const open = b.to ? {
                    className: "bar-link", role: "link", tabIndex: 0, onClick: () => go(b.to),
                    onKeyDown: (e) => { if (e.key === "Enter") go(b.to); },
                    "aria-label": `${label(b.value)}, ${b.text}: open these items`,
                  } : {};
                  return (
                    <g key={bi} {...open}>
                      <rect x={x} y={top} width={bw} height={y(0) - top} fill={b.outlined ? "#fff" : b.color}
                        stroke={b.color} strokeWidth={b.outlined ? 2 : 0} />
                      {whisker && (
                        <g stroke="#161614" strokeWidth="1.5">
                          <line x1={mid} x2={mid} y1={y(b.hi)} y2={y(b.lo)} />
                          <line x1={mid - 6} x2={mid + 6} y1={y(b.hi)} y2={y(b.hi)} />
                          <line x1={mid - 6} x2={mid + 6} y1={y(b.lo)} y2={y(b.lo)} />
                        </g>
                      )}
                      <text className="bar-value" x={mid} y={(whisker ? Math.min(top, y(b.hi)) : top) - 8} textAnchor="middle">{label(b.value)}</text>
                    </g>
                  );
                })}
                {g.chance != null && (
                  <line x1={x0 - 14} x2={x0 + total + 14} y1={y(g.chance)} y2={y(g.chance)} stroke="#161614" strokeWidth="1.6" strokeDasharray="5 4" />
                )}
              </g>
            );
          })}
        </svg>
      )}
      <div className="bchart-below" style={{ marginLeft: GUTTER, gridTemplateColumns: `repeat(${Math.max(groups.length, 1)}, 1fr)` }}>
        {groups.map((g, i) => (
          <div className="bgroup" key={i}>
            <div className="bgroup-label">{g.label}</div>
            {g.small && <Tag tone="ink">small sample</Tag>}
            <ul>
              {g.bars.map((b, j) => (
                <li key={j}>
                  <i className={`sq${b.outlined ? " hollow" : ""}`} style={{ "--c": b.color }} />
                  {b.to ? <Link className="n" to={b.to}>{b.text}</Link> : <span className="n">{b.text}</span>}
                  <span>{b.ci}</span>
                </li>
              ))}
              {g.chance != null && <li><i className="dash" />Guessing {label(g.chance)}</li>}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
