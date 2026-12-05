import Card from "../ui/Card";
import Details from "../ui/Details";

export default function ProducedTimeline({ steps }) {
  return (
    <Card>
      <Details summary="How was this produced?">
        <ol className="space-y-5 border-l-2 border-border pl-6">
          {steps.map((s) => (
            <li key={s.title}>
              <p className="font-medium">{s.title}</p>
              <p className="text-sm text-muted">{s.summary}</p>
              <div className="mt-2"><Details summary="Show the data"><pre>{JSON.stringify(s.data, null, 2)}</pre></Details></div>
            </li>
          ))}
        </ol>
      </Details>
    </Card>
  );
}