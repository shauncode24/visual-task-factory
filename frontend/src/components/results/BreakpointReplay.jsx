import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import Button from "../ui/Button";
import Segmented from "../ui/Segmented";
import { modelColor } from "../../lib/color";
import { fmt, fraction, note } from "../../lib/breakpoints";
import { exploreLink } from "../../lib/links";
import { useWidth } from "../../lib/useWidth";

const STEP_MS = 1500;
const SPEEDS = [{ id: "1", label: "1×" }, { id: "2", label: "2×" }, { id: "4", label: "4×" }];
const H = 250, PAD = { l: 86, r: 26, t: 16, b: 34 };

/** The staircase so far: level against trial, easy at the top, hard at the bottom. */
function Path({ trials, upto, levels, unit, color, threshold }) {
  const [ref, w] = useWidth();
  const total = Math.max(trials.length, 2);
  const x = (i) => PAD.l + (i / (total - 1)) * (w - PAD.l - PAD.r);
  const y = (pos) => PAD.t + (pos / Math.max(levels.length - 1, 1)) * (H - PAD.t - PAD.b);
  const shown = trials.slice(0, upto);
  const at = (t) => levels.indexOf(t.level);
  return (
    <div ref={ref} className="lchart replay-path">
      {w > 0 && (
        <svg width={w} height={H} role="img" aria-label="The difficulty the search visited, trial by trial">
          {levels.map((l, i) => (
            <g key={l}>
              <line x1={PAD.l} x2={w - PAD.r} y1={y(i)} y2={y(i)} stroke="#e5e3dd" />
              <text className="ytick" x={PAD.l - 10} y={y(i) + 4} textAnchor="end">{fmt(unit, l)}</text>
            </g>
          ))}
          {upto >= trials.length && threshold != null && (
            <line x1={PAD.l} x2={w - PAD.r} y1={y(threshold)} y2={y(threshold)} stroke="#161614" strokeWidth="2" strokeDasharray="6 4" />
          )}
          <polyline fill="none" stroke={color} strokeWidth="2.5" points={shown.map((t, i) => `${x(i)},${y(at(t))}`).join(" ")} />
          {shown.map((t, i) => {
            const cx = x(i), cy = y(at(t));
            return t.correct
              ? <circle key={i} cx={cx} cy={cy} r="5.5" fill={color}><title>Trial {t.trial}: right</title></circle>
              : <g key={i} stroke="#b53a1b" strokeWidth="3"><title>Trial {t.trial}: wrong</title>
                  <line x1={cx - 5.5} y1={cy - 5.5} x2={cx + 5.5} y2={cy + 5.5} /><line x1={cx - 5.5} y1={cy + 5.5} x2={cx + 5.5} y2={cy - 5.5} /></g>;
          })}
          {shown.length > 0 && <circle cx={x(shown.length - 1)} cy={y(at(shown[shown.length - 1]))} r="11" fill="none" stroke="#161614" strokeWidth="2" />}
          <text x={PAD.l} y={H - 8}>Trial 1</text>
          <text x={w - PAD.r} y={H - 8} textAnchor="end">Trial {trials.length}</text>
        </svg>
      )}
    </div>
  );
}

export default function BreakpointReplay({ run, knob, trials, rows, ids, labelOf }) {
  const [model, setModel] = useState(ids[0]);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState("1");
  const mine = useMemo(() => trials.filter((t) => t.model === model).sort((a, b) => a.trial - b.trial), [trials, model]);
  const levels = knob.levels_easy_to_hard;

  useEffect(() => { mine.forEach((t) => { new Image().src = t.image_url; }); }, [mine]);
  useEffect(() => {
    if (!playing) return undefined;
    if (step >= mine.length) { setPlaying(false); return undefined; }
    const id = setTimeout(() => setStep((s) => s + 1), STEP_MS / Number(speed));
    return () => clearTimeout(id);
  }, [playing, step, mine.length, speed]);

  if (!ids.length) return null;
  const pick = (id) => { setModel(id); setStep(0); setPlaying(false); };
  const now = step > 0 ? mine[step - 1] : null;
  const done = step >= mine.length && mine.length > 0;
  const right = mine.slice(0, step).filter((t) => t.correct).length;
  const row = rows.find((r) => r.knob === knob.id && r.model === model);
  const summary = row ? note(row, labelOf(model), knob.unit) : null;
  const threshold = summary?.at != null ? fraction(levels, summary.at) : null;
  const play = () => { if (done) setStep(0); setPlaying(true); if (done || step === 0) setStep(1); };

  return (
    <section className="replay" aria-label="Watch the search for the breakpoint">
      <header className="replay-head">
        <h3>Watch it break</h3>
        {ids.length > 1 && <Segmented options={ids.map((id) => ({ id, label: labelOf(id) }))} value={model} onChange={pick} label="Model" />}
        <div className="replay-controls">
          <Button tone="primary" onClick={playing ? () => setPlaying(false) : play}>{playing ? "Pause" : done ? "Replay" : step ? "Resume" : "Play"}</Button>
          <Button tone="quiet" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>Back</Button>
          <Button tone="quiet" onClick={() => { setPlaying(false); setStep((s) => Math.min(mine.length, s + 1)); }} disabled={done}>Step</Button>
          <Segmented options={SPEEDS} value={speed} onChange={setSpeed} label="Speed" />
        </div>
      </header>
      <div className="replay-body">
        <figure className="replay-shot">
          {now ? <img src={now.image_url} alt={`Trial ${now.trial}: the image the model was shown`} /> : <div className="replay-blank">Press Play. The search starts easy and gets harder after two right answers in a row.</div>}
        </figure>
        <div className="replay-side">
          <p className="replay-status" aria-live="polite">
            {now ? (<>
              <b>Trial {now.trial} of {mine.length}</b> · {fmt(knob.unit, now.level)}<br />
              {labelOf(model)} answered <b>{now.answer ?? "nothing usable"}</b>, which is{" "}
              <span className={now.correct ? "ok" : "bad"}>{now.correct ? "right ✓" : "wrong ✗"}</span>
              {!now.correct && now.expected != null && <> (correct: {String(now.expected)})</>}.
            </>) : <>Level and answer appear here.</>}
          </p>
          <Path trials={mine} upto={step} levels={levels} unit={knob.unit} color={modelColor(model)} threshold={threshold} />
          <p className="replay-foot">
            {step > 0 && <>{right} of {step} right so far. </>}
            {done && summary && <b>{summary.text}. </b>}
            {done && <Link to={exploreLink(run, { model, role: "staircase", knob: knob.id })}>See every image</Link>}
          </p>
        </div>
      </div>
    </section>
  );
}
