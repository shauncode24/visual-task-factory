import { modelColor } from "../../lib/color";

export default function ModelDot({ model, label }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className="inline-block h-3 w-3 rounded-full" style={{ background: modelColor(model) }} />
      {label}
    </span>
  );
}