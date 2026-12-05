import ImageCard from "./ImageCard";

export default function ImageGrid({ items, run, models, offset, total }) {
  const ids = items.map((c) => c.question_id);
  return (
    <div className="icards">
      {items.map((c, i) => (
        <ImageCard key={c.scene_id} card={c} run={run} models={models} nav={{ ids, index: i, offset, total }} />
      ))}
    </div>
  );
}