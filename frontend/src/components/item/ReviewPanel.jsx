import { useState } from "react";
import { useDecide } from "../../api/hooks";
import Segmented from "../ui/Segmented";
import Button from "../ui/Button";
import { cap } from "../../lib/labels";

const DECISIONS = [{ id: "keep", label: "Keep" }, { id: "fix", label: "Fix" }, { id: "remove", label: "Remove" }];

export default function ReviewPanel({ item }) {
  const decide = useDecide();
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  const ready = decision && reason.trim();

  const save = () => {
    let name = localStorage.getItem("vtf-reviewer");
    if (!name) {
      name = window.prompt("Your name, for the review log:")?.trim();
      if (!name) return;
      localStorage.setItem("vtf-reviewer", name);
    }
    decide.mutate({ question_ids: [item.question_id], decision, reason, reviewer: name },
      { onSuccess: () => { setReason(""); setDecision(""); } });
  };

  return (
    <div className="review">
      <Segmented options={DECISIONS} value={decision} onChange={setDecision} label="Decision" />
      <div>
        <label className="muted" style={{ display: "block", marginBottom: 8 }}>Reason</label>
        <div className="review-row">
          <input className="input" placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button disabled={!ready || decide.isPending} onClick={save}>Save</Button>
        </div>
        {decide.isError && <p style={{ color: "var(--bad)", marginTop: 8 }}>{decide.error.message}</p>}
      </div>
      {item.reviews.length > 0 && (
        <div>
          <p className="muted" style={{ marginBottom: 8 }}>Past decisions</p>
          <ul className="past">
            {item.reviews.map((r, i) => (
              <li key={i}><span>{cap(String(r.decision))}</span><span className="muted">{String(r.reason)}</span></li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}