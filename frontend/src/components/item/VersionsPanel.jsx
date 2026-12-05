import { Link } from "react-router-dom";
import AnswerMarks from "../explore/AnswerMarks";

export default function VersionsPanel({ siblings, run }) {
  if (siblings.length < 2) return <p className="acc-pad muted">This image has no changed versions.</p>;
  return (
    <div className="versions">
      {siblings.map((s) => {
        const inner = (
          <>
            {s.image_url && <img src={s.image_url} alt={s.factor_label} loading="lazy" />}
            <p>{s.factor_label}</p>
            <AnswerMarks answers={s.answers} />
          </>
        );
        return s.question_id && !s.current
          ? <Link key={s.scene_id} className="version" to={{ pathname: `/item/${s.question_id}`, search: `?run=${run}` }}>{inner}</Link>
          : <div key={s.scene_id} className={`version${s.current ? " cur" : ""}`}>{inner}</div>;
      })}
    </div>
  );
}