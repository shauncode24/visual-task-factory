import { Link, useParams } from "react-router-dom";
import { useItem } from "../api/hooks";
import { Async } from "../components/ui/States";
import ItemHeader from "../components/item/ItemHeader";
import ModelAnswers from "../components/item/ModelAnswers";
import ProducedTimeline from "../components/item/ProducedTimeline";
import Siblings from "../components/item/Siblings";
import ReviewForm from "../components/item/ReviewForm";
import { useRunParam } from "../lib/useRunParam";

export default function ItemPage() {
  const { id = "" } = useParams();
  const [run] = useRunParam();
  const q = useItem(id, run);
  return (
    <div className="space-y-8">
      <Link to={`/explore?run=${run}`} className="text-sm text-accent hover:underline">Back to Explore</Link>
      <Async q={q}>{(item) => (<>
        <ItemHeader item={item} />
        <ModelAnswers models={item.models} />
        <Siblings siblings={item.siblings} run={run} />
        <ProducedTimeline steps={item.steps} />
        <ReviewForm questionId={item.question_id} status={item.audit_status} reviews={item.reviews} />
        <p className="text-xs text-muted">{item.promise}</p>
      </>)}</Async>
    </div>
  );
}