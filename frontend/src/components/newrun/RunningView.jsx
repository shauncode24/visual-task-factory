import { useRunAction, useRunDetail } from "../../api/hooks";
import { Async } from "../ui/States";
import StagesCard from "./StagesCard";
import ControlsCard from "./ControlsCard";
import AnswersCard from "./AnswersCard";

export default function RunningView({ id, onNew }) {
  const q = useRunDetail(id);
  const act = useRunAction(id);
  return (
    <Async q={q}>{(d) => (
      <div className="stack">
        <div className="run-top">
          <StagesCard stages={d.stages} />
          <ControlsCard id={id} run={d.run} problems={d.problems} act={act} onNew={onNew} />
        </div>
        <AnswersCard run={d.run} planned={d.planned} images={d.newest_images} />
      </div>
    )}</Async>
  );
}