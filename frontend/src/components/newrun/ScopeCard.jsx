import Card from "../ui/Card";
import Segmented from "../ui/Segmented";

const OPTIONS = [{ id: "charts", label: "Charts" }, { id: "spatial", label: "Shape scenes" }, { id: "both", label: "Both" }];

export default function ScopeCard({ value, onChange }) {
  return (
    <Card num={1} title="Test scope">
      <Segmented options={OPTIONS} value={value} onChange={onChange} label="Test scope" />
    </Card>
  );
}