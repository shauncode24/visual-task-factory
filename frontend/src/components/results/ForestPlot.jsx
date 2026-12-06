import { Link } from "react-router-dom";
import Tag from "../ui/Tag";
import { modelColor } from "../../lib/color";
import { signed } from "../../lib/format";

export default function ForestPlot({ rows }) {
  const lo = Math.min(-40, Math.floor(Math.min(...rows.map((r) => r.lo)) / 10) * 10);
  const hi = Math.max(10, Math.ceil(Math.max(...rows.map((r) => r.hi)) / 10) * 10);
  const pos = (v) => 2 + ((v - lo) / (hi - lo)) * 96;
  const pText = (p) => (p == null ? "p –" : p < 0.001 ? "p < 0.001" : `p = ${Number(p.toPrecision(2))}`);
  const ticks = Array.from({ length: (hi - lo) / 10 + 1 }, (_, i) => lo + i * 10);
  return (
    <div className="forest">
      <div className="forest-head">
        <span>Visual change</span>
        <div className="forest-ticks">{ticks.map((t) => <span key={t} style={{ left: `${pos(t)}%` }}>{t > 0 ? `+${t}` : t < 0 ? `−${-t}` : 0}</span>)}</div>
        <span>Change (95% range)</span><span>Result</span>
      </div>
      {rows.map((r) => (
        <div className="forest-row" key={r.key}>
          <div className="who"><Link to={r.to}><b>{r.title}</b></Link><span className="muted small">{r.sub}</span></div>
          <svg>
            {ticks.map((t) => <line key={t} x1={`${pos(t)}%`} x2={`${pos(t)}%`} y1="0" y2="100%" stroke={t === 0 ? "#161614" : "#e5e3dd"} strokeWidth="1" />)}
            <line x1={`${pos(r.lo)}%`} x2={`${pos(r.hi)}%`} y1="50%" y2="50%" stroke="#161614" strokeWidth="2" />
            {[r.lo, r.hi].map((v, i) => <line key={i} x1={`${pos(v)}%`} x2={`${pos(v)}%`} y1="calc(50% - 7px)" y2="calc(50% + 7px)" stroke="#161614" strokeWidth="2" />)}
            <svg x={`${pos(r.delta)}%`} y="50%" overflow="visible">
              <rect x="-8" y="-8" width="16" height="16" fill={modelColor(r.model)} stroke="#161614" strokeWidth="1.5" />
            </svg>
          </svg>
          <span>{signed(r.delta)} ({signed(r.lo)} to {signed(r.hi)})</span>
          <span className="forest-result"><Tag tone="ink">{r.clear ? "Significant" : "Not significant"}</Tag><span className="muted small">{pText(r.p)} (Holm)</span></span>
        </div>
      ))}
      <p className="forest-cap">Change in accuracy, points</p>
    </div>
  );
}