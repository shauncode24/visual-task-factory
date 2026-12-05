import { useSearchParams } from "react-router-dom";

/** The selected run lives in the URL (?run=), so every view is shareable. */
export function useRunParam() {
  const [sp, setSp] = useSearchParams();
  return [
    sp.get("run") ?? "main",
    (run) => { const n = new URLSearchParams(sp); n.set("run", run); setSp(n); },
  ];
}