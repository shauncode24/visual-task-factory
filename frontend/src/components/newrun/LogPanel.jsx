import { useState } from "react";
import { useLog } from "../../api/hooks";
import Accordion from "../ui/Accordion";

export default function LogPanel({ id }) {
  const [open, setOpen] = useState(false);
  const q = useLog(id, open);
  return (
    <div className="card acc-card" style={{ border: "1px solid var(--line)" }}>
      <Accordion title="Log" onToggle={setOpen}>
        <pre className="log">{q.data?.lines.join("\n") || (q.isError ? "No log for this run." : "Loading...")}</pre>
      </Accordion>
    </div>
  );
}