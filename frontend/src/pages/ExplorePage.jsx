import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { useExplore, useModelLabels } from "../api/hooks";
import { useRunParam } from "../lib/useRunParam";
import { Async, Empty } from "../components/ui/States";
import Card from "../components/ui/Card";
import PageHeader from "../components/layout/PageHeader";
import FilterBar from "../components/explore/FilterBar";
import ImageGrid from "../components/explore/ImageGrid";
import ExploreTable from "../components/explore/ExploreTable";
import ExploreFooter from "../components/explore/ExploreFooter";

export default function ExplorePage() {
  const [sp] = useSearchParams();
  const [run] = useRunParam();
  const label = useModelLabels();
  const view = sp.get("view") || "grid";
  const size = view === "table" ? 25 : 8;
  const { view: _v, ...filters } = Object.fromEntries(sp);
  const q = useExplore({ ...filters, run, page: Number(sp.get("page") || 1), page_size: size });
  useEffect(() => { sessionStorage.setItem("vtf-explore", sp.toString()); }, [sp]);
  return (
    <>
      <PageHeader title="Explore" />
      <div className="stack">
        <FilterBar facets={q.data?.facets} label={label} />
        <Card flush>
          <Async q={q}>{(page) => {
            const models = page.facets.model ?? [];
            const offset = (page.page - 1) * page.page_size;
            return (
              <>
                {page.items.length === 0 ? <Empty title="No images" text="Nothing matches these filters." />
                  : view === "table" ? <ExploreTable items={page.items} run={run} models={models} page={page} />
                  : <ImageGrid items={page.items} run={run} models={models} offset={offset} total={page.total} />}
                <ExploreFooter page={page} models={models} label={label} />
              </>
            );
          }}</Async>
        </Card>
      </div>
    </>
  );
}