import Button from "./Button";

export function Loading({ text = "Loading results" }) {
  return (
    <div className="loading">
      <div className="skeleton">{[56, 34, 78, 22].map((h, i) => <span key={i} style={{ height: `${h}%` }} />)}</div>
      <div className="progress"><i /></div>
      <p className="muted">{text}</p>
    </div>
  );
}

export function Empty({ title, text, action }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      <p className="muted">{text}</p>
      {action}
    </div>
  );
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div className="errorbox">
      <p>{message}</p>
      {onRetry && <Button onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export function Async({ q, children, loading }) {
  if (q.isLoading) return <Loading text={loading} />;
  if (q.isError) return <ErrorBox message={q.error.message} onRetry={() => q.refetch()} />;
  return <>{children(q.data)}</>;
}