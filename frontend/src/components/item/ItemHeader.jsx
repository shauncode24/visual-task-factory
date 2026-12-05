import Card from "../ui/Card";
import Badge from "../ui/Badge";

export default function ItemHeader({ item }) {
  return (
    <Card className="grid gap-6 lg:grid-cols-2">
      {item.image_url && <img src={item.image_url} alt={item.subtype_label} className="w-full rounded border border-border" />}
      <div>
        <div className="flex flex-wrap gap-2">
          <Badge>{item.subtype_label}</Badge><Badge>{item.difficulty}</Badge>
          <Badge>{item.question_type}</Badge>
          {item.factor_label !== "Original" && <Badge tone="warn">{item.factor_label}</Badge>}
          <Badge tone={item.audit_status === "unreviewed" ? "neutral" : "good"}>{item.audit_status}</Badge>
        </div>
        <h1 className="mt-4 text-2xl">{item.question}</h1>
        {item.options && <p className="mt-2 text-sm text-muted">Options: {item.options.join(", ")}</p>}
        <p className="mt-5 text-sm text-muted">Correct answer</p>
        <p className="text-2xl font-semibold text-good">{String(item.expected)}</p>
      </div>
    </Card>
  );
}