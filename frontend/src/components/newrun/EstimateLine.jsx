import { useEstimate } from "../../api/hooks";

export default function EstimateLine({ settings }) {
  const q = useEstimate(settings);
  if (!settings) return <p className="text-sm text-muted">Choose at least one model to see the size of the run.</p>;
  if (q.isLoading) return <p className="text-sm text-muted">Estimating...</p>;
  if (q.isError) return <p className="text-sm text-bad">{q.error.message}</p>;
  const e = q.data;
  return (
    <div className="rounded bg-bg p-4 text-sm">
      <p><strong>{e.images}</strong> images, <strong>{e.total_calls}</strong> model calls, about <strong>{e.minutes}</strong> minutes.</p>
      {e.warnings.map((w) => <p key={w} className="mt-2 text-warn">{w}</p>)}
    </div>
  );
}