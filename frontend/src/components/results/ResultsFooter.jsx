import { short } from "../../lib/format";

export default function ResultsFooter({ overview, unreviewed }) {
  if (!overview) return null;
  const t = overview.totals;
  const failed = overview.models.map((m) => `${short(m.label)} ${m.api_errors} of ${m.stored_calls}`).join(", ");
  return (
    <div className="card-foot">
      {t.images} images checked, {t.accepted} passed · Failed calls: {failed}
      {unreviewed != null && <> · Needing review: {unreviewed}</>}
    </div>
  );
}