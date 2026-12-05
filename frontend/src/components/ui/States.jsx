import Button from "./Button";

export const Loading = ({ text = "Loading..." }) =>
  <p className="py-10 text-center text-muted">{text}</p>;

export const Empty = ({ text }) =>
  <p className="rounded-lg border border-dashed border-border py-10 text-center text-muted">{text}</p>;

export const ErrorBox = ({ message, onRetry }) => (
  <div className="rounded-lg border border-bad/40 bg-bad/5 p-4 text-sm">
    <p className="text-bad">{message}</p>
    {onRetry && <Button className="mt-3" onClick={onRetry}>Try again</Button>}
  </div>
);

/** Loading and error handling in one place; renders `children` when data is ready. */
export function Async({ q, children }) {
  if (q.isLoading) return <Loading />;
  if (q.isError) return <ErrorBox message={q.error.message} onRetry={() => q.refetch()} />;
  return <>{children(q.data)}</>;
}