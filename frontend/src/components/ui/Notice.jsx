export default function Notice({ title, children }) {
  return <div className="notice"><strong>{title}</strong>{children}</div>;
}