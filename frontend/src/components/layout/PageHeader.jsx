export default function PageHeader({ title, right }) {
  return <div className="page-head"><h1>{title}</h1>{right}</div>;
}