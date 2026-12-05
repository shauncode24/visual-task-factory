export default function PageHeader({ title, lead, right }) {
  return (
    <div className="mb-8 flex items-end justify-between gap-6">
      <div>
        <h1>{title}</h1>
        {lead && <p className="mt-2 max-w-2xl text-muted">{lead}</p>}
      </div>
      {right}
    </div>
  );
}