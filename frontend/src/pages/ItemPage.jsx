import { Link, useLocation, useParams } from "react-router-dom";
import { useItem } from "../api/hooks";
import { useRunParam } from "../lib/useRunParam";
import { Async } from "../components/ui/States";
import Accordion from "../components/ui/Accordion";
import ItemNav from "../components/item/ItemNav";
import ImagePanel from "../components/item/ImagePanel";
import ModelsPanel from "../components/item/ModelsPanel";
import VersionsPanel from "../components/item/VersionsPanel";
import ProducedPanel from "../components/item/ProducedPanel";
import ReviewPanel from "../components/item/ReviewPanel";

export default function ItemPage() {
  const { id = "" } = useParams();
  const [run] = useRunParam();
  const { state } = useLocation();
  const q = useItem(id, run);
  const back = `/explore?${sessionStorage.getItem("vtf-explore") || `run=${run}`}`;
  return (
    <>
      <div className="page-head">
        <div className="lead-row"><Link className="btn" to={back}>Back to Explore</Link><h1>Item</h1></div>
        <ItemNav nav={state} run={run} />
      </div>
      <Async q={q}>{(item) => (
        <div className="stack">
          <div className="item-grid"><ImagePanel item={item} /><ModelsPanel item={item} /></div>
          <div className="card acc-card">
            <Accordion title="Changed versions"><VersionsPanel siblings={item.siblings} run={run} /></Accordion>
            <Accordion title="How was this produced?"><ProducedPanel item={item} /></Accordion>
            <Accordion title="Review"><ReviewPanel item={item} /></Accordion>
          </div>
        </div>
      )}</Async>
    </>
  );
}