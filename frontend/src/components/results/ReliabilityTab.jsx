import { Link } from "react-router-dom";
import { useReliability } from "../../api/hooks";
import Card from "../ui/Card";
import Swatch from "../ui/Swatch";
import Tag from "../ui/Tag";
import HardSetPanel from "./HardSetPanel";
import { Async, Empty } from "../ui/States";
import { modelColor } from "../../lib/color";
import { pct, range } from "../../lib/format";
import { exploreLink, scored } from "../../lib/links";

const pctRange = (lo, hi) => `${range(lo, hi)}%`;

/** Accuracy on a 0-100% track, with its 95% interval and the chance level. */
function Meter({ s }) {
  return (
    <span className="meter" role="img" aria-label={`${pct(s.accuracy)}, 95% range ${pctRange(s.ci_low, s.ci_high)}`}>
      <i className="meter-fill" style={{ width: `${100 * s.accuracy}%` }} />
      <i className="meter-ci" style={{ left: `${100 * s.ci_low}%`, width: `${100 * (s.ci_high - s.ci_low)}%` }} />
      {s.chance > 0 && <i className="meter-chance" style={{ left: `${100 * s.chance}%` }} title={`Chance ${pct(s.chance)}`} />}
    </span>
  );
}

function Skills({ title, tone, items, run, empty }) {
  return (
    <div className="rc-col">
      <h4><Tag tone={tone}>{title}</Tag></h4>
      {items.length === 0 ? <p className="muted rc-none">{empty}</p> : (
        <ul className="rc-list">
          {items.map((s) => (
            <li key={`${s.kind}-${s.area}`}>
              <Link to={exploreLink(run, scored(s.explore))} className="rc-area">{s.area}</Link>
              <Meter s={s} />
              <span className="rc-num">{s.k}/{s.n} · {pctRange(s.ci_low, s.ci_high)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function CardFor({ c, run }) {
  const checks = [
    c.controls && `Very easy control questions: ${c.controls.k}/${c.controls.n} passed (${pctRange(c.controls.ci_low, c.controls.ci_high)})`,
    c.invents_answers && `Unanswerable chart questions: made up an answer to ${c.invents_answers.k}/${c.invents_answers.n} (${pctRange(c.invents_answers.ci_low, c.invents_answers.ci_high)})`,
  ].filter(Boolean);
  return (
    <section className="rcard">
      <header className="rcard-head">
        <h3><Swatch color={modelColor(c.model)} />{c.label}</h3>
        <span className="muted">{c.answers} graded answers · {c.failed_calls} failed calls, never counted as wrong</span>
      </header>
      {c.partial ? (
        <p className="rc-partial">This model answered too few questions to be rated. Its results are not compared.</p>
      ) : (
        <>
          <div className="rc-cols">
            <Skills title="Use it for" tone="good" items={c.use_for} run={run} empty="Nothing is clearly reliable yet." />
            <Skills title="Avoid" tone="bad" items={c.avoid} run={run} empty="Nothing is clearly unreliable." />
            <Skills title="Mixed" items={c.mixed} run={run} empty="None." />
          </div>
          {c.not_rated.length > 0 && (
            <details className="rc-more">
              <summary>Not rated: fewer than the minimum number of questions ({c.not_rated.length})</summary>
              <ul className="rc-plain">{c.not_rated.map((s) => <li key={`${s.kind}-${s.area}`}>{s.text}</li>)}</ul>
            </details>
          )}
        </>
      )}
      <div className="rc-facts">
        {c.seeing && <div><h4>Seeing or thinking</h4><p>{c.seeing.text}</p></div>}
        {c.breakpoints.length > 0 && (
          <div>
            <h4>Where it stops being reliable</h4>
            <ul className="rc-plain">
              {c.breakpoints.map((b) => (
                <li key={b.knob}>{b.text}{b.may_read_numbers && <span className="muted"> Value labels were shown, so it may have read the numbers.</span>}</li>
              ))}
            </ul>
          </div>
        )}
        {checks.length > 0 && <div><h4>Honesty checks</h4><ul className="rc-plain">{checks.map((t) => <li key={t}>{t}</li>)}</ul></div>}
        {c.clear_factors.length > 0 && <div><h4>Clear visual effects</h4><ul className="rc-plain">{c.clear_factors.map((f) => <li key={f.factor + f.family}>{f.text}</li>)}</ul></div>}
      </div>
      {!c.partial && <HardSetPanel run={run} model={c.model} />}
    </section>
  );
}

export default function ReliabilityTab({ run }) {
  const q = useReliability(run);
  return (
    <Card title="Model reliability cards" flush>
      <Async q={q}>{(d) => {
        if (!d.cards.length) return <Empty title="No cards yet" text="This run has no answers to rate." />;
        return (
          <div className="chart-pad">
            <p className="chart-note rc-rules">{d.rules.text} Bars start at zero; the thin range is the 95% interval and the tick is chance.</p>
            <div className="rcards">{d.cards.map((c) => <CardFor key={c.model} c={c} run={run} />)}</div>
            <p className="chart-note">Figures come from {Object.values(d.sources).join(", ")}. Clean main images only.</p>
          </div>
        );
      }}</Async>
    </Card>
  );
}
