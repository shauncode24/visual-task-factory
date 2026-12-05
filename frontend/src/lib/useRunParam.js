import { useSearchParams } from "react-router-dom";

export function useRunParam() {
  const [sp, setSp] = useSearchParams();
  return [
    sp.get("run") ?? "main",
    (run) => { const n = new URLSearchParams(sp); n.set("run", run); setSp(n); },
  ];
}