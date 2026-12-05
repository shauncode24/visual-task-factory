import Accordion from "../ui/Accordion";
import Segmented from "../ui/Segmented";
import FilterSelect from "./FilterSelect";
import { useParam } from "../../lib/useParam";
import { FAMILY, cap } from "../../lib/labels";

const OUTCOMES = [
  { value: "right", label: "Right" }, { value: "wrong", label: "Wrong" }, { value: "failed_call", label: "Failed call" },
  { value: "not_asked", label: "Not asked" }, { value: "rejected", label: "Rejected image" },
];
const VIEWS = [{ id: "grid", label: "Grid" }, { id: "table", label: "Table" }];
const FAILURES = ["perception", "reasoning", "hallucination", "false_abstain", "adjacent_confusion", "value_misread"];

export default function FilterBar({ facets, label }) {
  const f = (k) => facets?.[k] ?? [];
  const [review, setReview] = useParam("needs_review");
  const [view, setView] = useParam("view", "grid");
  return (
    <div className="card">
      <div className="filter-row">
        <FilterSelect name="model" all="All models" options={f("model").map((m) => ({ value: m, label: label(m) }))} />
        <FilterSelect name="outcome" all="All outcomes" options={OUTCOMES} />
        <FilterSelect name="family" all="All types" options={f("family").map((x) => ({ value: x, label: FAMILY[x] ?? x }))} />
        <FilterSelect name="difficulty" all="All difficulties" options={f("difficulty").map((x) => ({ value: x, label: cap(x) }))} />
        <label className="check">
          <input type="checkbox" checked={review === "true"} onChange={(e) => setReview(e.target.checked ? "true" : "")} />Needs review
        </label>
        <span className="spacer" />
        <Segmented options={VIEWS} value={view} onChange={(v) => setView(v === "grid" ? "" : v)} label="View" />
      </div>
      <div className="filter-more">
        <Accordion title="More filters">
          <div className="filter-more-grid" style={{ paddingTop: 14 }}>
            <FilterSelect name="subtype" all="All scene types" options={f("subtype")} />
            <FilterSelect name="question_type" all="All question types" options={f("question_type")} />
            <FilterSelect name="factor" all="All visual changes" options={[...new Set(["clean", "changed", ...f("factor")])]} />
            <FilterSelect name="role" all="All kinds" options={f("role")} />
            <FilterSelect name="label" all="Any failure reason" options={FAILURES} />
            <FilterSelect name="condition" all="Asked with image" options={["image", "text_twin"]} />
          </div>
        </Accordion>
      </div>
    </div>
  );
}