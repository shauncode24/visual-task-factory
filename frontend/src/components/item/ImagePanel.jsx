import Card from "../ui/Card";

export default function ImagePanel({ item }) {
  return (
    <Card title="Image" flush>
      <div className="imgbox">{item.image_url && <img src={item.image_url} alt={item.subtype_label} />}</div>
      <div className="kv"><span className="k">Question</span><span className="v plain">{item.question}</span></div>
      <div className="kv"><span className="k">Correct answer</span><span className="v">{String(item.expected)}</span></div>
    </Card>
  );
}