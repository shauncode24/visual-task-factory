import { useState } from "react";
import { useDecide } from "../../api/hooks";
import Card from "../ui/Card";
import Button from "../ui/Button";
import Badge from "../ui/Badge";
import { when } from "../../lib/format";

export default function ReviewForm({ questionId, status, reviews }) {
  const decide = useDecide();
  const [decision, setDecision] = useState("keep");
  const [reason, setReason] = useState("");
  const [reviewer, setReviewer] = useState(() => localStorage.getItem("vtf-reviewer") ?? "");
  const ok = reason.trim() && reviewer.trim();

  return (
    <Card>
      <h2>Review this item</h2>
      <p className="mt-1 text-sm text-muted">Current status: {status}. Every decision is logged with its reason; nothing changes silently.</p>
      <div className="mt-4 grid gap-4 sm:grid-cols-[10rem_1fr_12rem_auto] sm:items-end">
        <label className="text-sm">Decision
          <select value={decision} onChange={(e) => setDecision(e.target.value)}
            className="mt-1 block w-full rounded border border-border bg-surface px-3 py-2">
            <option value="keep">Keep</option><option value="fix">Fix</option><option value="remove">Remove</option>
          </select>
        </label>
        <label className="text-sm">Reason
          <input value={reason} onChange={(e) => setReason(e.target.value)}
            className="mt-1 block w-full rounded border border-border bg-surface px-3 py-2" />
        </label>
        <label className="text-sm">Your name
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)}
            className="mt-1 block w-full rounded border border-border bg-surface px-3 py-2" />
        </label>
        <Button tone="primary" disabled={!ok || decide.isPending} onClick={() => {
          localStorage.setItem("vtf-reviewer", reviewer);
          decide.mutate({ question_ids: [questionId], decision, reason, reviewer }, { onSuccess: () => setReason("") });
        }}>Save</Button>
      </div>
      {decide.isError && <p className="mt-3 text-sm text-bad">{decide.error.message}</p>}
      {reviews.length > 0 && (
        <ul className="mt-5 space-y-2 text-sm">
          {reviews.map((r, i) => (
            <li key={i}><Badge>{String(r.decision)}</Badge> {String(r.reason)}{" "}
              <span className="text-muted">by {String(r.reviewer)}, {when(String(r.at))}</span></li>
          ))}
        </ul>
      )}
    </Card>
  );
}