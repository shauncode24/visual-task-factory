import { OutcomeLegend } from "../ui/Outcome";
import Swatch from "../ui/Swatch";
import { modelColor } from "../../lib/color";
import { short } from "../../lib/format";
import { useParam } from "../../lib/useParam";

export default function ExploreFooter({ page, models, label }) {
  const [, setPage] = useParam("page");
  const last = Math.max(1, Math.ceil(page.total / page.page_size));
  const from = page.total ? (page.page - 1) * page.page_size + 1 : 0;
  const to = Math.min(page.total, page.page * page.page_size);
  return (
    <div className="explore-foot">
      <div className="legend-row">
        {models.map((m) => <span className="lg" key={m}><Swatch color={modelColor(m)} />{short(label(m))}</span>)}
        <OutcomeLegend />
      </div>
      <div className="right">
        <span>{from}–{to} of {page.total}</span>
        <div className="btn-group">
          <button disabled={page.page <= 1} onClick={() => setPage(page.page - 1)}>Previous</button>
          <button disabled={page.page >= last} onClick={() => setPage(page.page + 1)}>Next</button>
        </div>
      </div>
    </div>
  );
}