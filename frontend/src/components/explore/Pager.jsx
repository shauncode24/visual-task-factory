import { useSearchParams } from "react-router-dom";
import Button from "../ui/Button";

export default function Pager({ page, total, size }) {
  const [sp, setSp] = useSearchParams();
  const last = Math.max(1, Math.ceil(total / size));
  const go = (p) => { const n = new URLSearchParams(sp); n.set("page", String(p)); setSp(n); };
  if (last === 1) return null;
  return (
    <div className="mt-6 flex items-center justify-center gap-4 text-sm">
      <Button disabled={page <= 1} onClick={() => go(page - 1)}>Previous</Button>
      <span className="text-muted">Page {page} of {last}</span>
      <Button disabled={page >= last} onClick={() => go(page + 1)}>Next</Button>
    </div>
  );
}