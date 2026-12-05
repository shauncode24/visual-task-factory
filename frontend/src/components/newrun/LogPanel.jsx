import { useState } from "react";
import { useLog } from "../../api/hooks";
import Details from "../ui/Details";

export default function LogPanel({ id }) {
  const [open, setOpen] = useState(false);
  const q = useLog(id, open);
  return (
    <Details summary="Show log" onToggle={setOpen}>
      <pre className="max-h-80 overflow-auto">{q.data?.lines.join("\n") || (q.isError ? "No log for this run." : "Loading...")}</pre>
    </Details>
  );
}