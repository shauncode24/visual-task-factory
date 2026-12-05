export default function Button({ tone = "", className = "", ...p }) {
  return <button type="button" {...p} className={`btn ${tone ? `btn-${tone}` : ""} ${className}`} />;
}