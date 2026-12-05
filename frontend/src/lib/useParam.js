import { useSearchParams } from "react-router-dom";

/** A URL query value with a setter; changing anything but `page` resets the page. */
export function useParam(name, fallback = "") {
  const [sp, setSp] = useSearchParams();
  const set = (v) => {
    const n = new URLSearchParams(sp);
    if (v === "" || v == null || v === false) n.delete(name); else n.set(name, String(v));
    if (name !== "page") n.delete("page");
    setSp(n, { replace: true });
  };
  return [sp.get(name) ?? fallback, set];
}