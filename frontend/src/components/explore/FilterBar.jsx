import { useSearchParams } from "react-router-dom";
import Details from "../ui/Details";
import FilterSelect from "./FilterSelect";

const OUTCOMES = [
  { value: "right", label: "Right" }, { value: "wrong", label: "Wrong" },
  { value: "failed_call", label: "Failed call" }, { value: "not_asked", label: "Not asked" },
  { value: "rejected", label: "Rejected image" },
];

export default function FilterBar({ facets }) {
  const [sp, setSp] = useSearchParams();
  const f = (k) => facets?.[k] ?? [];
  const toggle = (name, on) => {
    const n = new URLSearchParams(sp);
    if (on) n.set(name, name === "view" ? "table" : "true"); else n.delete(name);
    n.delete("page");
    setSp(n);
  };
  return (
    <div className="space-y-4 rounded-lg border border-border bg-surface p-5">
      <div className="flex flex-wrap items-end gap-4">
        <FilterSelect name="model" label="Model" options={f("model")} />
        <FilterSelect name="outcome" label="Result" options={OUTCOMES} />
        <FilterSelect name="family" label="Type" options={f("family")} />
        <FilterSelect name="difficulty" label="Difficulty" options={f("difficulty")} />
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={sp.get("needs_review") === "true"}
            onChange={(e) => toggle("needs_review", e.target.checked)} />
          Needs review (every model got it wrong)
        </label>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={sp.get("view") === "table"}
            onChange={(e) => toggle("view", e.target.checked)} />
          Table view
        </label>
      </div>
      <Details summary="More filters">
        <div className="flex flex-wrap gap-4">
          <FilterSelect name="subtype" label="Scene type" options={f("subtype")} />
          <FilterSelect name="question_type" label="Question type" options={f("question_type")} />
          <FilterSelect name="factor" label="Visual change" options={[...new Set(["clean", "changed", ...f("factor")])]} />
          <FilterSelect name="role" label="Kind" options={f("role")} />
          <FilterSelect name="label" label="Failure reason"
            options={["perception", "reasoning", "hallucination", "false_abstain", "adjacent_confusion", "value_misread"]} />
          <FilterSelect name="condition" label="Asked with" options={["image", "text_twin"]} />
        </div>
      </Details>
    </div>
  );
}