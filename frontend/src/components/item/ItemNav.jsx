import { useNavigate } from "react-router-dom";

export default function ItemNav({ nav, run }) {
  const go = useNavigate();
  if (!nav?.ids) return null;
  const step = (d) => {
    let i = nav.index + d;
    while (i >= 0 && i < nav.ids.length && !nav.ids[i]) i += d;
    return i >= 0 && i < nav.ids.length ? i : null;
  };
  const jump = (i) => go({ pathname: `/item/${nav.ids[i]}`, search: `?run=${run}` }, { state: { ...nav, index: i } });
  const prev = step(-1), next = step(1);
  return (
    <div className="item-nav">
      <span>{nav.offset + nav.index + 1} of {nav.total}</span>
      <div className="btn-group">
        <button disabled={prev == null} onClick={() => jump(prev)}>Previous</button>
        <button disabled={next == null} onClick={() => jump(next)}>Next</button>
      </div>
    </div>
  );
}