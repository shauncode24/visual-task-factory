import { useSearchParams } from "react-router-dom";
import { useExplore } from "../api/hooks";
import { Async, Empty } from "../components/ui/States";
import PageHeader from "../components/ui/PageHeader";
import RunSelector from "../components/layout/RunSelector";
import FilterBar from "../components/explore/FilterBar";
import ImageGrid from "../components/explore/ImageGrid";
import ExploreTable from "../components/explore/ExploreTable";
import Pager from "../components/explore/Pager";
import { useRunParam } from "../lib/useRunParam";

const PAGE_SIZE = 48;

export default function ExplorePage() {
  const [sp] = useSearchParams();
  const [run] = useRunParam();
  const { view, ...filters } = Object.fromEntries(sp);
  const q = useExplore({ ...filters, run, page_size: PAGE_SIZE });
  return (
    <>
      <PageHeader title="Explore" lead="Every image of the run. Open one to see exactly how it was made." right={<RunSelector />} />
      <FilterBar facets={q.data?.facets} />
      <div className="mt-6">
        <Async q={q}>{(page) => (<>
          <p className="mb-4 text-sm text-muted">{page.total} images</p>
          {page.items.length === 0 ? <Empty text="Nothing matches these filters." />
            : view === "table" ? <ExploreTable items={page.items} run={run} />
            : <ImageGrid items={page.items} run={run} />}
          <Pager page={page.page} total={page.total} size={PAGE_SIZE} />
        </>)}</Async>
      </div>
    </>
  );
}